"""OpenAI / Anthropic 兼容 Provider。

用于对接你的 Claude Code 中转订阅，或任何标准 OpenAI 兼容服务。
满足「留一个 API 接口后续调用别的模型」的需求。
"""

from __future__ import annotations

import httpx


class OpenAICompatibleProvider:
    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 120.0,
        system: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.system = system or (
            "You are the decision engine for characters in a simulated town. "
            "Respond with ONLY the requested JSON object, no prose, no code fences."
        )

    def complete(self, prompt: str, *, temperature: float = 0.8) -> str:
        messages = [
            {"role": "system", "content": self.system},
            {"role": "user", "content": prompt},
        ]
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={"model": self.model, "messages": messages, "temperature": temperature},
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
