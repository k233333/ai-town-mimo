"""离线确定性 Provider — 不消耗任何 token。

用于开发、CI 测试、压测和断网演示。它读取 prompt 里嵌入的 `<CTX>…</CTX>`
结构化上下文，做基于规则的确定性决策（同样的 seed/tick/agent → 同样的动作）。
真实 LLM 会把 `<CTX>` 当作普通参考信息，不受影响。
"""

from __future__ import annotations

import hashlib
import json
import re

_CTX_RE = re.compile(r"<CTX>(.*?)</CTX>", re.DOTALL)


def _seeded(*parts: object) -> int:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:8], 16)


class MockProvider:
    name = "mock"

    def __init__(self, seed: int = 0) -> None:
        self.seed = seed

    def complete(self, prompt: str, *, temperature: float = 0.8) -> str:
        m = _CTX_RE.search(prompt)
        if not m:
            return json.dumps({"action": "wait", "reason": "没有上下文"}, ensure_ascii=False)
        try:
            ctx = json.loads(m.group(1))
        except json.JSONDecodeError:
            return json.dumps({"action": "wait", "reason": "上下文解析失败"}, ensure_ascii=False)

        name = ctx.get("self", "?")
        tick = ctx.get("tick", 0)
        nearby = ctx.get("nearby", [])
        locations = ctx.get("locations", [])
        cur_loc = ctx.get("location", "")
        r = _seeded(self.seed, name, tick)

        # 有人在身边 → 大概率聊天（社交涌现的来源）
        if nearby and r % 10 < 6:
            target = nearby[r % len(nearby)]
            openers = [
                f"{target}，今天过得怎么样？",
                f"{target}，你听说刚才那件事了吗？",
                f"很高兴见到你，{target}！",
                f"{target}，要不要一起去喝一杯？",
            ]
            return json.dumps(
                {
                    "action": "talk",
                    "target": target,
                    "utterance": openers[r % len(openers)],
                    "reason": "身边有人，正好聊聊",
                },
                ensure_ascii=False,
            )

        # 否则在城里走动
        others = [loc for loc in locations if loc != cur_loc]
        if others and r % 10 < 9:
            return json.dumps(
                {
                    "action": "move",
                    "target": others[r % len(others)],
                    "reason": "去镇上转转",
                },
                ensure_ascii=False,
            )

        return json.dumps({"action": "wait", "reason": "歇一会儿"}, ensure_ascii=False)
