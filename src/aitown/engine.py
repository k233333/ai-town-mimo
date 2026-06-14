"""模拟引擎：Tick 调度主循环。

每个 Tick：对每个 agent 执行 感知→检索→决策(LLM)→执行，产生事件、更新记忆与关系，
落库。LLM 调用通过线程池并发，避免阻塞 + 提升吞吐。
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from .llm import LLMProvider, extract_json
from .memory import MemoryStream
from .models import Event, Memory
from .prompts import build_decision_prompt
from .social import register_interaction, sentiment_of
from .store import Store
from .world import World

log = logging.getLogger("aitown.engine")

REFLECTION_EVERY = 12  # 每隔多少 tick 触发一次反思


@dataclass
class Decision:
    action: str
    target: str | None = None
    utterance: str = ""
    reason: str = ""


class Engine:
    def __init__(
        self,
        world: World,
        provider: LLMProvider,
        store: Store,
        memstream: MemoryStream | None = None,
    ) -> None:
        self.world = world
        self.provider = provider
        self.store = store
        self.memory = memstream or MemoryStream()
        self.pending_events: list[Event] = []
        # provider 可声明并发上限（如 Mimo 常驻服务）；None 表示不限。
        limit = getattr(provider, "max_concurrency", None)
        self._sem = asyncio.Semaphore(limit) if limit else None

    # ---------- 单个 agent 决策（在线程里跑，因为 provider 可能是阻塞子进程）----------
    def _decide(self, agent_id: str) -> Decision:
        w = self.world
        agent = w.agents[agent_id]
        loc = w.locations[agent.location_id]
        nearby = w.agents_at(agent.location_id, exclude=agent.id)
        query = f"{agent.goal} {loc.name} " + " ".join(o.name for o in nearby)
        mems = self.memory.retrieve(agent.id, query, w.tick, k=5)
        prompt = build_decision_prompt(
            agent, loc, w.clock, w.day, w.tick, nearby, w.location_ids(), mems,
            locations=list(w.locations.values()),
        )
        try:
            raw = self.provider.complete(prompt)
            data = extract_json(raw)
            return Decision(
                action=str(data.get("action", "wait")).lower().strip(),
                target=(str(data["target"]).strip() if data.get("target") else None),
                utterance=str(data.get("utterance", "")).strip(),
                reason=str(data.get("reason", "")).strip(),
            )
        except Exception as e:  # 回退到安全动作，保证长跑不中断
            log.warning("decision failed for %s: %s", agent_id, e)
            return Decision(action="wait", reason="一时拿不定主意")

    # ---------- 执行一个决策，产生事件/记忆/关系更新 ----------
    def _apply(self, agent_id: str, d: Decision) -> None:
        w = self.world
        agent = w.agents[agent_id]
        loc_id = agent.location_id

        if d.action == "move" and d.target in w.locations and d.target != loc_id:
            dest = w.locations[d.target]
            agent.location_id = dest.id
            text = f"{agent.name} 去了{dest.name}。"
            self._emit(Event(w.tick, "move", agent.id, dest.id, text=text))
            self._remember(agent.id, "observation", f"我去了{dest.name}。", 1.0)

        elif d.action == "talk":
            target = self._find_agent_here(agent, d.target)
            if target is not None:
                utter = d.utterance or f"{agent.name}向{target.name}打了个招呼。"
                text = f"{agent.name} → {target.name}：{utter}"
                self._emit(Event(w.tick, "talk", agent.id, loc_id, target_id=target.id, text=text))
                delta = sentiment_of(utter)
                register_interaction(agent, target, sentiment_delta=delta)
                imp = 3.0 + abs(delta) * 10
                self._remember(agent.id, "dialogue", f'我对{target.name}说：“{utter}”', imp)
                self._remember(target.id, "dialogue", f'{agent.name}对我说：“{utter}”', imp)
            else:
                self._emit(Event(w.tick, "wait", agent.id, loc_id, text=f"{agent.name}环顾四周。"))

        else:  # wait / 非法动作
            note = d.reason or "歇一会儿"
            self._emit(Event(w.tick, "wait", agent.id, loc_id, text=f"{agent.name}{note}。"))

    def _find_agent_here(self, agent, target_name):
        if not target_name:
            return None
        tl = target_name.lower()
        for o in self.world.agents_at(agent.location_id, exclude=agent.id):
            if o.name.lower() == tl or o.id == tl:
                return o
        return None

    # ---------- 反思：把近期记忆总结成高层见解 ----------
    def _reflect(self, agent_id: str) -> None:
        agent = self.world.agents[agent_id]
        friends = [r.other_id for r in agent.relationships.values() if r.tag == "friend"]
        rivals = [r.other_id for r in agent.relationships.values() if r.tag == "rival"]
        bits = []
        if friends:
            bits.append("和" + "、".join(self._names(friends)) + "越来越亲近")
        if rivals:
            bits.append("和" + "、".join(self._names(rivals)) + "有些紧张")
        if bits:
            text = f"最近：{'；'.join(bits)}。"
            self._remember(agent_id, "reflection", text, 6.0)
            self._emit(
                Event(self.world.tick, "reflect", agent_id, agent.location_id, text=f"{agent.name}心想：{text}")
            )

    def _names(self, ids: list[str]) -> list[str]:
        return [self.world.agents[i].name for i in ids if i in self.world.agents]

    # ---------- helpers ----------
    def _emit(self, ev: Event) -> None:
        ev.id = self.store.add_event(ev)
        self.pending_events.append(ev)
        # 同地点的其他人也"看到"这件事 → 进入他们的记忆（信息传播的基础）
        if ev.type in ("move", "talk"):
            for witness in self.world.agents_at(ev.location_id, exclude=ev.actor_id):
                if witness.id != ev.target_id:
                    self._remember(witness.id, "observation", f"我看到：{ev.text}", 1.0)

    def _remember(self, agent_id: str, kind: str, text: str, importance: float) -> None:
        mem = Memory(agent_id, kind, text, self.world.tick, importance, self.world.tick)
        mem.id = self.store.add_memory(mem)
        self.memory.add(mem)

    # ---------- 主步进 ----------
    async def step(self) -> list[Event]:
        self.pending_events = []
        w = self.world
        ids = list(w.agents.keys())

        # 并发收集所有决策（基于本 tick 开始时的世界快照），受 provider 并发上限约束
        async def _decide_async(aid: str) -> Decision:
            if self._sem is None:
                return await asyncio.to_thread(self._decide, aid)
            async with self._sem:
                return await asyncio.to_thread(self._decide, aid)

        decisions = await asyncio.gather(*(_decide_async(aid) for aid in ids))

        # 顺序应用，保证状态变更一致
        for aid, d in zip(ids, decisions, strict=True):
            self._apply(aid, d)

        if w.tick > 0 and w.tick % REFLECTION_EVERY == 0:
            for aid in ids:
                self._reflect(aid)

        w.advance_time()
        self.store.save_world_meta(w)
        self.store.save_agents(w)
        self.store.commit()
        return self.pending_events
