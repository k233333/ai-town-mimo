@echo off
rem 一键启动（Windows）：把仓库 clone 到 D 盘（如 D:\ai-town-mimo），双击本文件即可。
rem - 自动同步依赖
rem - 装了 mimo 就用免费通道驱动；没装就自动用离线 mock（对话为内置中文模板）
rem - 所有数据写入仓库内的 .\data 目录（仓库在 D 盘，数据就只在 D 盘）
setlocal
cd /d "%~dp0"

where uv >nul 2>nul
if errorlevel 1 (
  echo [启动] 未找到 uv，请先安装：https://docs.astral.sh/uv/
  exit /b 1
)

echo [启动] 同步依赖 ...
uv sync

where mimo >nul 2>nul
if errorlevel 1 (
  set PROVIDER=mock
  echo [启动] 未检测到 mimo，使用离线 mock（功能可跑，对话为内置中文模板）
  echo [启动] 想用真实免费通道请安装：npm install -g @mimo-ai/cli
) else (
  set PROVIDER=mimo
  echo [启动] 检测到 mimo，使用免费通道驱动（cost: 0）
)

echo [启动] 打开浏览器访问 http://127.0.0.1:8000
uv run aitown --provider %PROVIDER% serve %*
