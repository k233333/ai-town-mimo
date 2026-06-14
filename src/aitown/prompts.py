"""决策 prompt 构造。

prompt 同时包含：
- 自然语言情境（提升 LLM 角色扮演质量）
- `<CTX>{json}</CTX>` 结构化上下文（供 MockProvider 解析；真实 LLM 当参考）
- 动作 schema + 仅输出 JSON 的指令
"""

from __future__ import annotations

import json

from .models import Agent, Location, Memory

ACTION_SCHEMA = (
    '{"action":"move|talk|wait",'
    '"target":"<location id or agent name; omit for wait>",'
    '"utterance":"<what you say if talking, else empty>",'
    '"reason":"<short first-person reason>"}'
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
) -> str:
    nearby_lines = (
        "\n".join(
            f"  - {o.name} ({o.role}); your view: {agent.rel(o.id).tag}, "
            f"sentiment {agent.rel(o.id).sentiment:+.2f}"
            for o in nearby
        )
        or "  (nobody else is here)"
    )
    mem_lines = "\n".join(f"  - {m.text}" for m in memories) or "  (nothing notable)"

    ctx = {
        "self": agent.name,
        "tick": tick,
        "location": location.id,
        "nearby": [o.name for o in nearby],
        "locations": location_ids,
    }

    return f"""Day {day}, {clock}. You are {agent.name}, a {agent.role} in a small town.
Personality: {agent.persona}
Background: {agent.backstory}
Your goal: {agent.goal}
Current mood: {agent.mood}; energy: {agent.energy:.2f}

You are at "{location.name}" ({location.id}).
Other people here:
{nearby_lines}

Relevant memories:
{mem_lines}

Town locations you can move to (use the id): {", ".join(location_ids)}

Decide your next single action, staying true to your personality, goal and relationships.
- "talk" to someone present (set target to their name and write a natural utterance).
- "move" to another location (set target to a location id).
- "wait" to stay and observe.

<CTX>{json.dumps(ctx)}</CTX>

Respond with ONLY this JSON (no prose, no code fences):
{ACTION_SCHEMA}"""
