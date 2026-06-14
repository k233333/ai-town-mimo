#!/usr/bin/env bash
# 一键启动（macOS / Linux）：clone 下来直接跑。
# - 自动同步依赖
# - 装了 mimo 就用免费通道驱动；没装就自动用离线 mock（对话为内置中文模板）
# - 所有数据写入仓库内的 ./data 目录（不写任何其他盘符）
set -e
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  echo "[启动] 未找到 uv，请先安装：https://docs.astral.sh/uv/"
  exit 1
fi

echo "[启动] 同步依赖 ..."
uv sync

if command -v mimo >/dev/null 2>&1; then
  PROVIDER=mimo
  echo "[启动] 检测到 mimo，使用免费通道驱动（cost: 0）"
else
  PROVIDER=mock
  echo "[启动] 未检测到 mimo，使用离线 mock（功能可跑，对话为内置中文模板）"
  echo "[启动] 想用真实免费通道请安装：npm install -g @mimo-ai/cli"
fi

echo "[启动] 打开浏览器访问 http://127.0.0.1:8000"
exec uv run aitown --provider "$PROVIDER" serve "$@"
