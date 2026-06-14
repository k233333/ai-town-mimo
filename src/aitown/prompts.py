"""决策 prompt 构造。

prompt 同时包含：
- 自然语言情境（提升 LLM 角色扮演质量）
- `<CTX>{json}</CTX>` 结构化上下文（供 MockProvider 解析；真实 LLM 当参考）
- 动作 schema + 仅输出 JSON 的指令
"""

from __future__ import annotations

import json

from .models import Agent, Location, Memory

_TAG_CN = {
    "stranger": "陌生人",
    "acquaintance": "熟人",
    "friend": "朋友",
    "rival": "对头",
}

ACTION_SCHEMA = (
    '{"action":"move|talk|wait",'
    '"target":"<move 填地点英文 id；talk 填对方中文名字；wait 不填>",'
    '"utterance":"<如果是 talk，用中文写你说的话；否则留空>",'
    '"reason":"<用中文写一句第一人称的理由>"}'
)


def build_decision_prompt(
    agent: Agent,
    location: Location,
    clock: str,
    day: int,
    tick: int,
    nearby: list[Agent],
    location_ids: list[str],
    memories: list[Memory],
    locations: list[Location] | None = None,
) -> str:
    nearby_lines = (
        "\n".join(
            f"  - {o.name}（{o.role}）；你对TA的看法：{_TAG_CN.get(agent.rel(o.id).tag, agent.rel(o.id).tag)}，"
            f"好感 {agent.rel(o.id).sentiment:+.2f}"
            for o in nearby
        )
        or "  （这里没有其他人）"
    )
    mem_lines = "\n".join(f"  - {m.text}" for m in memories) or "  （暂无值得回忆的事）"

    if locations:
        loc_choices = "、".join(f"{loc.name}({loc.id})" for loc in locations)
    else:
        loc_choices = "、".join(location_ids)

    ctx = {
        "self": agent.name,
        "tick": tick,
        "location": location.id,
        "nearby": [o.name for o in nearby],
        "locations": location_ids,
    }

    return f"""现在是第{day}天 {clock}。你是{agent.name}，小镇上的一名{agent.role}。
性格：{agent.persona}
背景：{agent.backstory}
你的目标：{agent.goal}
当前心情：{agent.mood}；精力：{agent.energy:.2f}

你正在「{location.name}」({location.id})。
这里还有这些人：
{nearby_lines}

你最近的相关记忆：
{mem_lines}

你可以前往的地点（移动时请填括号里的英文 id）：{loc_choices}

请根据你的性格、目标和人际关系，决定接下来的**一个**动作：
- "talk"：和在场的某个人说话（target 填对方的中文名字，utterance 用中文写你要说的话）。
- "move"：去另一个地点（target 填该地点的英文 id）。
- "wait"：留在原地观察。

<CTX>{json.dumps(ctx, ensure_ascii=False)}</CTX>

只输出下面这个 JSON（不要任何解释、不要代码块围栏）：
{ACTION_SCHEMA}"""
