# AI 小镇模拟系统（Mimo 免费通道驱动）

用 **Mimo 免费匿名通道**（`cost: 0`，无需登录/付费）驱动约 10 个带**记忆**和**性格**的 Agent，
在一个**持续存在**的小城市里生活，观察他们如何自然形成社会结构。

> 重点是「行为」与「社会涌现」，不是聊天、不是 UI、不是工具调用。

完整设计见 [`docs/PLAN.md`](docs/PLAN.md)。

## 特性（Phase 1）

- **世界**：2D 网格地图 + 咖啡馆/广场/公园/工作地/住宅等地点；Tick/Day 时间系统。
- **10 个 Agent**：稳定人格 + 目标 + 关系；每 Tick 走「感知 → 记忆检索 → LLM 决策 → 执行」。
- **记忆流**：Generative-Agents 式记忆，按 `recency + importance + relevance` 检索；周期性反思。
- **社会系统**：对话更新好感/熟悉度，自动标记 朋友/对手；旁观者"看到"事件 → 信息传播基础。
- **可插拔 LLM 层**：`mimo`（默认，免费）/ `mock`（离线测试）/ `openai`（你的 Claude 中转或其他模型）。
- **持久化**：全部状态落 SQLite，进程重启可续跑。
- **可视化**：FastAPI + 网页，2D 地图 + Agent 标记 + 实时事件/对话时间线（WebSocket）。

> 界面、对话、事件、日志**全程中文**。

## 一键启动（fork 到本地直接能用）

把仓库 clone 下来后：

- **Windows**：双击 `run.bat`（或在终端运行 `run.bat`）
- **macOS / Linux**：`./run.sh`

脚本会自动 `uv sync`、自动选择推理引擎（装了 `mimo` 就用免费通道，没装就用离线 mock），
然后启动网页。打开 **http://127.0.0.1:8000** 即可。

> ⚠️ **关于盘符（重要）**：本项目自己产生的所有数据（SQLite、日志）都写在
> **仓库内的 `./data/` 目录**，用的是相对路径，不写任何固定盘符。
> 所以只要把仓库放在 **D 盘**（例如 `D:\ai-town-mimo`）运行，数据就**只落在 D 盘**。
> 也可以用环境变量 `AITOWN_DATA_DIR` 或 `--db` 显式指定路径，例如 `set AITOWN_DATA_DIR=D:\ai-town-data`。
>
> 注：MiMo Code CLI **工具本身**的缓存/日志默认在用户目录（Windows 一般在 C 盘）。
> 那是 mimo 工具的行为、不是本项目写的。如需也挪到 D 盘，可在启动前设置它的数据目录环境变量
> （例如把 `HOME` / `USERPROFILE` 指向 D 盘下的目录后再运行）。

## 安装（手动方式）

```bash
uv sync
```

LLM 默认用 Mimo 免费通道，需要先装 MiMo Code CLI（仓库自带 `.mimocode/` 里的无工具 `townsim` agent 配置）：

```bash
npm install -g @mimo-ai/cli   # 免费匿名通道，零配置
```

## 运行（手动方式）

```bash
# 1) 离线快速验证逻辑（不花 token，也不需要装 mimo）
uv run aitown --provider mock run --ticks 30

# 2) 用 Mimo 免费通道驱动 + 网页可视化
uv run aitown --provider mimo serve --interval 3
# 打开 http://127.0.0.1:8000

# 3) 用你自己的模型（Claude 中转 / 任意 OpenAI 兼容）
export LLM_PROVIDER=openai LLM_BASE_URL=... LLM_API_KEY=... LLM_MODEL=...
uv run aitown serve

# 数据默认写到 ./data/world.db；想换盘/目录：
#   export AITOWN_DATA_DIR=/path/to/data   （Windows: set AITOWN_DATA_DIR=D:\ai-town-data）
#   或 uv run aitown --db D:\ai-town-data\world.db serve
```

吞吐优化（长跑推荐）：先起一个常驻 Mimo 服务，决策走它复用，去掉每次进程启动开销：

```bash
mimo serve --port 4096 &
export MIMO_ATTACH_URL=http://127.0.0.1:4096
uv run aitown --provider mimo serve
```

## 测试

```bash
uv run pytest -q          # 用 MockProvider，确定性、不花 token
uv run ruff check .
```
