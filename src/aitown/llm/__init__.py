"""LLM Provider 工厂：通过配置选择 mimo / mock / openai。"""

from __future__ import annotations

import logging
import os
import shutil

from .base import LLMProvider, extract_json
from .mimo import MimoProvider
from .mock import MockProvider

__all__ = ["LLMProvider", "extract_json", "get_provider", "MimoProvider", "MockProvider"]

log = logging.getLogger("aitown.llm")


def get_provider(name: str | None = None, *, seed: int = 0) -> LLMProvider:
    """根据名称/环境变量返回一个 Provider 实例。

    优先级：显式参数 > 环境变量 LLM_PROVIDER > 默认 mimo。
    若选了 mimo 但本机没装 MiMo Code CLI，则自动回退到 mock，保证 clone 下来就能跑。
    """
    name = (name or os.environ.get("LLM_PROVIDER") or "mimo").lower()

    if name == "mock":
        return MockProvider(seed=seed)

    if name == "mimo":
        binary = os.environ.get("MIMO_BINARY", "mimo")
        if shutil.which(binary) is None:
            log.warning(
                "未找到 mimo 命令（%s），自动回退到 mock 离线模式。"
                "要用真实免费通道请先安装：npm install -g @mimo-ai/cli",
                binary,
            )
            return MockProvider(seed=seed)
        return MimoProvider(
            agent=os.environ.get("MIMO_AGENT", "townsim"),
            binary=binary,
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
