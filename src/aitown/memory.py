"""记忆流 + 检索（借鉴 Generative Agents 的 Memory Stream）。

检索打分： score = α·recency + β·importance + γ·relevance
- recency：按时间指数衰减
- importance：写入时给的 1..10 重要性（归一化）
- relevance：与当前查询的关键词重叠（Phase 1 近似，Phase 2 可换 embedding）
"""

from __future__ import annotations

import math
import re

from .models import Memory

_WORD_RE = re.compile(r"[a-zA-Z']+")

RECENCY_DECAY = 0.99  # 每个 tick 的衰减因子
ALPHA = 1.0  # recency 权重
BETA = 1.0  # importance 权重
GAMMA = 1.0  # relevance 权重


def _tokens(text: str) -> set[str]:
    return {w.lower() for w in _WORD_RE.findall(text) if len(w) > 2}


class MemoryStream:
    def __init__(self) -> None:
        self._by_agent: dict[str, list[Memory]] = {}

    def add(self, mem: Memory) -> None:
        self._by_agent.setdefault(mem.agent_id, []).append(mem)

    def all_for(self, agent_id: str) -> list[Memory]:
        return self._by_agent.get(agent_id, [])

    def retrieve(self, agent_id: str, query: str, now_tick: int, k: int = 5) -> list[Memory]:
        mems = self._by_agent.get(agent_id, [])
        if not mems:
            return []
        q_tokens = _tokens(query)
        scored: list[tuple[float, Memory]] = []
        for m in mems:
            age = max(0, now_tick - m.created_tick)
            recency = RECENCY_DECAY**age
            importance = min(m.importance, 10.0) / 10.0
            m_tokens = _tokens(m.text)
            overlap = len(q_tokens & m_tokens)
            relevance = overlap / (math.sqrt(len(m_tokens) + 1)) if m_tokens else 0.0
            score = ALPHA * recency + BETA * importance + GAMMA * relevance
            scored.append((score, m))
        scored.sort(key=lambda t: t[0], reverse=True)
        top = [m for _, m in scored[:k]]
        for m in top:
            m.last_access_tick = now_tick
        return top
