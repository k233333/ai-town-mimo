"""LLM Provider 抽象层。

所有 agent 推理只依赖这个接口，换模型 = 改一行配置。
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol, runtime_checkable

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


@runtime_checkable
class LLMProvider(Protocol):
    """统一的文本补全接口。"""

    name: str

    def complete(self, prompt: str, *, temperature: float = 0.8) -> str:
        """输入一段 prompt，返回模型的纯文本回复。"""
        ...


def extract_json(text: str) -> dict[str, Any]:
    """从模型回复里鲁棒地抽取第一个 JSON 对象。

    处理三种常见情况：纯 JSON、被 ```json``` 包裹、夹在散文里。
    抽取失败时抛出 ValueError，由调用方决定回退策略。
    """
    text = (text or "").strip()
    if not text:
        raise ValueError("empty completion")

    # 1) markdown 代码块
    m = _FENCE_RE.search(text)
    if m:
        candidate = m.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            text = candidate

    # 2) 直接解析
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 3) 扫描第一个平衡的大括号块
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    chunk = text[start : i + 1]
                    try:
                        return json.loads(chunk)
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)

    raise ValueError(f"no JSON object found in completion: {text[:200]!r}")
