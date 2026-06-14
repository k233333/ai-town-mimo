"""LLM Provider 工厂：通过配置选择 mimo / mock / openai。"""

from __future__ import annotations

import os

from .base import LLMProvider, extract_json
from .mimo import MimoProvider
from .mock import MockProvider

__all__ = ["LLMProvider", "extract_json", "get_provider", "MimoProvider", "MockProvider"]


def get_provider(name: str | None = None, *, seed: int = 0) -> LLMProvider:
    """根据名称/环境变量返回一个 Provider 实例。

    优先级：显式参数 > 环境变量 LLM_PROVIDER > 默认 mimo。
    """
    name = (name or os.environ.get("LLM_PROVIDER") or "mimo").lower()

    if name == "mock":
        return MockProvider(seed=seed)

    if name == "mimo":
        return MimoProvider(
            agent=os.environ.get("MIMO_AGENT", "townsim"),
            attach_url=os.environ.get("MIMO_ATTACH_URL") or None,
        )

    if name in ("openai", "anthropic"):
        from .openai_compat import OpenAICompatibleProvider

        base = os.environ.get("LLM_BASE_URL", "")
        key = os.environ.get("LLM_API_KEY", "")
        model = os.environ.get("LLM_MODEL", "")
        if not (base and key and model):
            raise ValueError(
                "openai/anthropic provider 需要环境变量 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL"
            )
        return OpenAICompatibleProvider(base_url=base, api_key=key, model=model)

    raise ValueError(f"unknown provider: {name}")
