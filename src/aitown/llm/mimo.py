"""MimoProvider — 用 Mimo 免费匿名通道 (MiMo Auto) 驱动决策，cost: 0。

调用 `mimo run "<prompt>" --format json --agent townsim`，解析 JSONL 事件流，
拼接所有 text 片段得到完整回复。

吞吐优化：若设置了 `attach_url`（指向常驻的 `mimo serve`），则用 `--attach` 复用，
避免每次 ~8s 的进程启动开销。
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

log = logging.getLogger("aitown.llm.mimo")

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
        max_concurrency: int | None = None,
    ) -> None:
        self.agent = agent
        self.binary = binary
        self.attach_url = attach_url
        self.cwd = cwd or str(_PROJECT_ROOT)
        self.timeout = timeout
        # 常驻服务（--attach）在过高并发下会报 "Unexpected error"，需要限流。
        # 默认最多 3 个并发请求（实测常驻服务超过约 3 路并发就会报错）；
        # 可用 MIMO_MAX_CONCURRENCY 调整（0/负数表示不限）。
        if max_concurrency is None:
            max_concurrency = int(os.environ.get("MIMO_MAX_CONCURRENCY", "3"))
        self.max_concurrency = max_concurrency if max_concurrency and max_concurrency > 0 else None

    def _build_cmd(self, prompt: str, *, attach: bool) -> list[str]:
        cmd = [self.binary, "run", prompt, "--format", "json", "--agent", self.agent]
        if attach and self.attach_url:
            cmd += ["--attach", self.attach_url]
        return cmd

    def _run_once(self, prompt: str, *, attach: bool) -> str:
        cmd = self._build_cmd(prompt, attach=attach)
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.cwd,
                stdin=subprocess.DEVNULL,  # mimo 会读 stdin；无 TTY 时(如 nohup/服务)必须给个空 stdin，否则报 EBADF
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired as e:  # noqa: B904
            raise MimoError(f"mimo run timed out after {self.timeout}s") from e

        if proc.returncode != 0:
            raise MimoError(
                f"mimo run failed (code {proc.returncode}): {proc.stderr[:300]}"
            )
        return self._parse_text(proc.stdout)

    def complete(self, prompt: str, *, temperature: float = 0.8) -> str:
        # 先走常驻服务（快）；若失败，自动回退到冷启动单独进程（稳），保证长跑不中断。
        try:
            return self._run_once(prompt, attach=bool(self.attach_url))
        except MimoError as e:
            if not self.attach_url:
                raise
            log.debug("attach 调用失败，回退冷启动重试一次：%s", e)
            return self._run_once(prompt, attach=False)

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
