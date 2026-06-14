"""MimoProvider — 用 Mimo 免费匿名通道 (MiMo Auto) 驱动决策，cost: 0。

调用 `mimo run "<prompt>" --format json --agent townsim`，解析 JSONL 事件流，
拼接所有 text 片段得到完整回复。

吞吐优化：若设置了 `attach_url`（指向常驻的 `mimo serve`），则用 `--attach` 复用，
避免每次 ~8s 的进程启动开销。
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

# .mimocode/ 配置（townsim 无工具 agent）所在目录，决定 mimo 用哪个 agent 人格
_PROJECT_ROOT = Path(__file__).resolve().parents[3]


class MimoError(RuntimeError):
    pass


class MimoProvider:
    name = "mimo"

    def __init__(
        self,
        agent: str = "townsim",
        binary: str = "mimo",
        attach_url: str | None = None,
        cwd: str | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.agent = agent
        self.binary = binary
        self.attach_url = attach_url
        self.cwd = cwd or str(_PROJECT_ROOT)
        self.timeout = timeout

    def _build_cmd(self, prompt: str) -> list[str]:
        cmd = [self.binary, "run", prompt, "--format", "json", "--agent", self.agent]
        if self.attach_url:
            cmd += ["--attach", self.attach_url]
        return cmd

    def complete(self, prompt: str, *, temperature: float = 0.8) -> str:
        cmd = self._build_cmd(prompt)
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.cwd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as e:  # noqa: B904
            raise MimoError(f"mimo run timed out after {self.timeout}s") from e

        if proc.returncode != 0:
            raise MimoError(
                f"mimo run failed (code {proc.returncode}): {proc.stderr[:500]}"
            )

        return self._parse_text(proc.stdout)

    @staticmethod
    def _parse_text(stdout: str) -> str:
        parts: list[str] = []
        for line in stdout.splitlines():
            line = line.strip()
            if not line or not line.startswith("{"):
                continue
            try:
                evt = json.loads(line)
            except json.JSONDecodeError:
                continue
            if evt.get("type") == "text":
                txt = evt.get("part", {}).get("text")
                if txt:
                    parts.append(txt)
        return "".join(parts).strip()
