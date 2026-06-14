"""社会关系：根据互动更新好感/熟悉度，并打标签。"""

from __future__ import annotations

from .models import Agent


def _retag(sentiment: float, familiarity: float) -> str:
    if familiarity < 0.15:
        return "stranger"
    if sentiment <= -0.4:
        return "rival"
    if sentiment >= 0.4:
        return "friend"
    return "acquaintance"


def register_interaction(
    a: Agent,
    b: Agent,
    *,
    sentiment_delta: float,
    familiarity_delta: float = 0.08,
) -> None:
    """登记 a→b 的一次互动，对称更新双方关系。"""
    for src, dst in ((a, b), (b, a)):
        rel = src.rel(dst.id)
        rel.sentiment = max(-1.0, min(1.0, rel.sentiment + sentiment_delta))
        rel.familiarity = max(0.0, min(1.0, rel.familiarity + familiarity_delta))
        rel.tag = _retag(rel.sentiment, rel.familiarity)


# 极简情感判断（Phase 1）：基于措辞的正负倾向。Phase 2 可交给 LLM 打分。
# 英文按单词匹配；中文无空格，按子串匹配。
_POSITIVE = {"thanks", "great", "love", "friend", "happy", "good", "nice", "glad", "yes", "together"}
_NEGATIVE = {"no", "hate", "stupid", "angry", "wrong", "stop", "annoying", "liar", "never"}
_POSITIVE_CN = ("谢谢", "太好了", "喜欢", "朋友", "开心", "很好", "不错", "真好", "高兴", "一起", "欢迎", "乐意", "感谢", "愿意")
_NEGATIVE_CN = ("讨厌", "愚蠢", "生气", "走开", "烦", "骗", "闭嘴", "滚", "别来", "敌人", "吵", "无聊")


def sentiment_of(utterance: str) -> float:
    words = {w.strip(".,!?'\"").lower() for w in utterance.split()}
    pos = len(words & _POSITIVE) + sum(s in utterance for s in _POSITIVE_CN)
    neg = len(words & _NEGATIVE) + sum(s in utterance for s in _NEGATIVE_CN)
    if pos == neg:
        return 0.05  # 普通寒暄也会略微增进关系
    return 0.12 if pos > neg else -0.15
