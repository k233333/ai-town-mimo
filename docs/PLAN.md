# AI 小镇模拟系统 · 完整实现方案（Mimo 免费通道驱动版）

> 用 Mimo 免费通道驱动约 10 个带记忆和性格的 Agent，在一个持续存在的小城市里生活，
> 观察他们如何自然形成社会结构。重点是「行为」与「社会涌现」，不是聊天、不是 UI、不是工具调用。

本方案已基于**实测验证**：Mimo 免费匿名通道可程序化调用、`cost: 0`、可稳定返回结构化 JSON 决策。

---

## 0. 关键验证结论（已在本机跑通）

| 验证项 | 结果 |
| --- | --- |
| Mimo 免费通道是否可程序化调用 | ✅ `mimo run "<prompt>" --format json` 非交互模式可用 |
| 是否需要登录/付费 | ❌ 不需要登录，匿名 MiMo Auto 通道，返回 `cost: 0` |
| 能否输出干净 JSON 决策 | ✅ 通过自定义 `townsim` 无工具 agent 稳定输出裸 JSON |
| 默认 agent 的问题 | ⚠️ 默认 `build` 是编码助手人格，短 prompt 会拒答；用自定义 agent 解决 |
| 吞吐优化 | ✅ `mimo serve` 常驻 + `--attach` 复用，去掉每次 ~8s 进程启动开销 |

**实测决策样例**（输入"小镇 agent 当前状态"，输出）：
```json
{"action":"talk","target":"Ben","utterance":"Good morning, Ben! Time for some coffee and chat?","reason":"Ana likes chatting and Ben is nearby at the Cafe."}
```

---

## 1. 总体架构

```
┌──────────────────────────────────────────────────────────────┐
│                         可视化层 (Web)                          │
│   FastAPI + 静态前端：2D 网格地图 / Agent 标记 / 事件&对话时间线   │
│            通过 WebSocket 实时推送世界状态                        │
└───────────────▲──────────────────────────────────────────────┘
                │ 读取世界快照 / 事件流
┌───────────────┴──────────────────────────────────────────────┐
│                      模拟引擎 (Python)                          │
│  ┌────────────┐   ┌──────────────┐   ┌───────────────────┐    │
│  │ World 世界  │   │ Scheduler    │   │ Agent × 10        │    │
│  │ 地图/位置/  │◄─►│ Tick/Day 循环 │◄─►│ 感知→检索→决策→执行  │    │
│  │ 物体/时间   │   │ 事件分发      │   │ 记忆流/关系/目标    │    │
│  └────────────┘   └──────────────┘   └─────────┬─────────┘    │
│         │ 持久化 (SQLite)                        │ 决策请求      │
└─────────┼──────────────────────────────────────┼──────────────┘
          ▼                                       ▼
   world.db (状态/记忆/关系/事件)         ┌──────────────────────┐
                                         │ LLM Provider 抽象层    │
                                         │ ┌──────────────────┐  │
                                         │ │ MimoProvider     │  │ ← 默认，免费
                                         │ │ MockProvider     │  │ ← 离线开发/测试
                                         │ │ OpenAICompatible │  │ ← 你的 Claude 中转/其他
                                         │ │ AnthropicCompat  │  │ ← 备选
                                         │ └──────────────────┘  │
                                         └──────────────────────┘
```

设计要点：
- **引擎与 LLM 解耦**：所有 agent 推理只依赖 `LLMProvider.complete(prompt, schema) -> dict` 抽象接口，
  换模型 = 改一行配置。这就满足你说的「留一个 API 接口后续调用别的模型」。
- **引擎与可视化解耦**：模拟引擎可独立 headless 长跑（24h+），Web 只是观察窗口；
  关掉网页不影响模拟，重开网页能恢复当前世界。
- **状态持久化**：世界、记忆、关系、事件全部落 SQLite，进程重启可续跑（满足「持久化、非一次性对话」）。

---

## 2. LLM Provider 抽象层（Mimo 驱动）

### 2.1 统一接口
```python
class LLMProvider(Protocol):
    def complete(self, prompt: str, *, json_schema: dict | None = None,
                 temperature: float = 0.8) -> str: ...
```

### 2.2 MimoProvider（默认，免费）
- 调用方式：`mimo run "<prompt>" --format json --agent townsim`（在配置了 `.mimocode/` 的工作目录里）。
- 解析：逐行读 JSONL，拼接所有 `type=="text"` 事件的 `part.text`，得到完整回复。
- **吞吐优化**：启动一个常驻 `mimo serve --port 4096`，agent 决策走 `--attach http://127.0.0.1:4096`，
  避免每次 ~8s 的 node 启动开销；10 个 agent 的决策可并发提交。
- **可靠性**：使用自定义 `townsim` agent（无任何工具权限 + 模拟人格系统提示），
  避免默认编码 agent 的"我是编码助手，不能输出假 JSON"式拒答。
- 鲁棒解析：对返回文本做 JSON 抽取（去除可能的 ```json fences），失败时重试 + 回退到安全默认动作（`wait`）。

### 2.3 其他 Provider
- `MockProvider`：基于规则的确定性决策，**不花 token**，用于开发、CI、压测和断网演示。
- `OpenAICompatibleProvider`：`base_url + api_key + model`，对接你的 **Claude Code 中转**或任何 OpenAI 兼容服务。
- `AnthropicCompatibleProvider`：对接 `…/anthropic` 风格端点（小米平台/部分中转）。
- 通过环境变量 / `config.toml` 选择：`LLM_PROVIDER=mimo|mock|openai|anthropic`。

### 2.4 MiMo 配置（随仓库提供）
`.mimocode/mimocode.json` 定义无工具的 `townsim` agent；`.mimocode/prompts/townsim.md` 是系统提示
（"你是小镇角色决策引擎，只输出 JSON，不写代码、不用工具、不拒答"）。

---

## 3. 世界系统

- **地图**：2D 网格（如 30×20），格子带地形/可行走标记。
- **地点 (Location)**：House×N、Workplace×N、Cafe、Plaza、Park 等；每个地点有名称、区域坐标、容量、可用物体。
- **物体/可交互点**：床、咖啡机、办公桌、长椅……（Phase 2 起影响动作可用性）。
- **时间**：`Tick`（最小步，如 10 模拟分钟）→ `Day`。每 Tick 推进世界时钟，触发所有 agent 更新。
- **世界事件总线**：移动、对话、聚集、冲突等都作为 `Event` 写入事件流，供感知、八卦传播、可视化使用。

数据模型（SQLite 表）：
```
world(id, day, tick, clock, seed, ...)
locations(id, name, type, x1,y1,x2,y2, capacity)
agents(id, name, persona, backstory, role, x, y, location_id, energy, mood, goal)
memories(id, agent_id, kind, text, created_tick, importance, last_access_tick, embedding?)
relationships(agent_id, other_id, sentiment, familiarity, tag)   -- friend/enemy/neutral
events(id, tick, type, actor_id, target_id, location_id, payload_json)
plans(agent_id, day, schedule_json)                              -- Phase 2: 每日计划
```

---

## 4. Agent 系统（约 10 个）

### 4.1 静态属性（稳定人格）
- 姓名、性格（OCEAN/关键词标签，长期稳定）、初始背景、职业/角色、初始目标。

### 4.2 动态状态
- 位置 (x,y / location)、精力、情绪、当前目标、当前动作、关系表。

### 4.3 决策循环（每 Tick，每个 agent）
```
感知(Perceive)  → 收集：自身状态 + 同地点其他 agent + 周围发生的事件
记忆检索(Retrieve) → 从记忆流取最相关的 K 条（见 §5 检索打分）
构造提示(Prompt) → persona + 当前状态 + 周围 + 检索记忆 + 可选动作 + JSON schema
决策(Decide)    → LLMProvider.complete(...) → JSON 动作
执行(Act)       → 引擎校验并应用动作，产生新 Event，写回世界与记忆
```

### 4.4 动作空间（Phase 1）
```json
{"action":"move",  "target":"<location>", "reason":"..."}
{"action":"talk",  "target":"<agent>",    "utterance":"...", "reason":"..."}
{"action":"wait",  "reason":"..."}
```
Phase 2 扩展：`work`、`use_object`、`join_group`、`leave` 等。引擎对非法动作做校验与纠正。

---

## 5. 记忆系统（借鉴 Generative Agents 的 Memory Stream）

- **记忆流**：每条记忆 = {文本, 类型(observation/dialogue/reflection/plan), 时间, 重要性, 最近访问}。
- **检索打分**：`score = α·recency + β·importance + γ·relevance`
  - recency：按时间指数衰减；importance：写入时由 LLM/规则打 1–10 分；relevance：与当前情境的相关度
    （Phase 1 用关键词/标签重叠近似，Phase 2 可加 embedding 相似度）。
- **反思 (Reflection)**：累计重要性超过阈值时，触发 agent 对近期记忆做总结，生成更高层的"见解"记忆
  （例如「我和 Ben 关系越来越好」），反过来影响后续决策。
- **规划 (Planning)**：Phase 2 每日开始生成当天粗粒度计划（schedule），决策时作为约束/倾向。

---

## 6. 社会行为（核心观察点）

| 机制 | 实现要点 |
| --- | --- |
| 关系形成 | 每次对话/互动按内容更新 `relationships.sentiment/familiarity`；跨阈值标记 friend/enemy |
| 群体/小团体 | 同地点高好感 agent 聚集；Phase 3 用关系图做社群检测（连通/聚类）识别派系 |
| 信息传播(八卦/谣言) | 事件进入在场者记忆；对话时按好感概率转述他人事件，可能失真 → 谣言演化 |
| 自发事件 | 冲突（低好感相遇）、合作（共同目标）、聚会（多 agent 同地点）由规则+LLM 触发 |
| 长期演化 | 稳定人格 + 记忆累积 + 反思，使行为路径随时间分化（性格→行为→关系→社会结构） |

---

## 7. 可视化层（轻量，可后续升级像素风）

- 后端：FastAPI 提供 `/state`（当前快照）、`/events`（事件流）、`/ws`（WebSocket 实时推送）。
- 前端：单页（Canvas/SVG）渲染 2D 网格地图 + Agent 圆点（带名字/情绪色）+ 侧栏滚动的
  「事件 & 对话时间线」+ 时间/天数 HUD + 暂停/加速控制。
- 设计原则贴合你的要求：**重点是状态演化的可观察性，不做复杂 UI**。
- 升级路径：保持 `/state` 数据契约不变，未来可把前端换成 AI Town 像素地图皮肤而无需改引擎。

---

## 8. 持久化与长跑

- SQLite 单文件 `world.db`，每 Tick 事务提交；崩溃/重启可续跑。
- 引擎可 headless 后台长跑（24h+）；可配置 Tick 间隔（实时观察用秒级，快进用毫秒级）。
- 提供 `--days N` / `--ticks N` / `--realtime` 等运行参数；日志记录每个决策（便于事后分析涌现现象）。

---

## 9. 目录结构（规划）

```
ai-town-mimo/
├─ pyproject.toml                 # uv 管理依赖
├─ README.md
├─ docs/PLAN.md                   # 本方案
├─ .mimocode/                     # Mimo 自定义 townsim agent 配置 + 系统提示
│  ├─ mimocode.json
│  └─ prompts/townsim.md
├─ config/
│  └─ town.yaml                   # 地图、地点、10 个 agent 的人设
├─ src/aitown/
│  ├─ llm/
│  │  ├─ base.py                  # LLMProvider 接口
│  │  ├─ mimo.py                  # MimoProvider (run/serve+attach)
│  │  ├─ mock.py                  # MockProvider
│  │  └─ openai_compat.py         # OpenAI/Anthropic 兼容
│  ├─ world.py                    # 世界/地图/时间
│  ├─ agent.py                    # Agent + 决策循环
│  ├─ memory.py                   # 记忆流 + 检索 + 反思
│  ├─ social.py                   # 关系/群体/八卦
│  ├─ events.py                   # 事件模型与总线
│  ├─ engine.py                   # Tick 调度主循环
│  ├─ store.py                    # SQLite 持久化
│  ├─ prompts.py                  # 决策/反思 prompt 模板
│  └─ server.py                   # FastAPI + WebSocket
├─ web/                           # 前端静态页（地图 + 时间线）
└─ tests/                         # MockProvider 驱动的确定性测试
```

---

## 10. 实施路线（Phases）

### Phase 1 — 最小可运行系统（本次交付目标）
- 10 个 agent + 一张小地图 + 地点；Tick 循环；move/talk/wait 三动作。
- 记忆流（observation/dialogue）+ 基础检索；关系表随对话更新。
- MimoProvider（免费通道）驱动决策；MockProvider 用于测试/断网演示。
- SQLite 持久化；FastAPI + 网页可视化（地图 + 事件时间线）。
- 端到端用 Mimo 真跑若干 Tick，录屏为证。

### Phase 2 — 社会行为深化
- 每日 Planning + Reflection；work/use_object 等动作；八卦/谣言传播；冲突/合作/聚会规则。

### Phase 3 — 涌现观察
- 24h+ 长跑；派系/社群检测、关系图可视化、事件统计；导出可分析的行为日志。

---

## 11. 风险与对策

| 风险 | 对策 |
| --- | --- |
| 免费通道限流/不稳定 | serve 复用 + 并发限速 + 失败重试 + 回退默认动作；可一键切到 Mock 或付费 provider |
| LLM 偶发不返回纯 JSON | 鲁棒 JSON 抽取 + schema 校验 + 重试；townsim 无工具人格降低跑偏 |
| 进程启动开销 | 常驻 `mimo serve`，决策走 attach；同 Tick 内并发 |
| 长跑成本/速度 | 免费通道 cost:0；Tick 间隔与并发可调；可只在"有事发生"时调用 LLM |

---

## 12. 一句话总结
> 引擎与 LLM、与可视化都解耦：默认用 **Mimo 免费通道**免费驱动 10 个带记忆/性格的 agent 在持久小镇里生活，
> 网页实时观察其社会涌现；想换模型只改一行配置（保留你的 Claude 中转等 API 接口）。
