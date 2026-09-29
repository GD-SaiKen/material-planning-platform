# dsh-work 双智能体全流程运作报告

> **主题**：欠料协同智能体 × 排产协同智能体——整个欠料→齐料→排产→反写流程现已在 dsh-work 工作台上由这两个智能体跑完
> **版本**：V1.0（2026-09-24）
> **事实基线**：`dsh-work1`（HEAD `3015d24` + 工作区未提交改动）、`missing-materials-for-full-set/t2/`（2026-09-18 状态）、`t2/data/*` 落盘产物
> **口径声明**：本文以**代码与落盘产物**为准。凡标注【确证】者有文件/字段级证据；凡标注【推断】者为读码推理，未见运行证据。
> **边界声明**：本文只写"在 dsh-work 上由两个智能体完成的全流程"。平台自身的目录智能体、智能体包（AgentPackage）交付形态不属于本报告范围。

---

## 一、一页结论

| 维度 | 转变前（软件先行） | 转变后（当前：dsh-work 双智能体） |
|------|-------------------|--------------------------------|
| 操作界面 | T2 确认台（`:8790`）+ 本地 Excel + 终端命令 | **dsh-work 工作台**（`:4174`）团队空间，全程网页点击 |
| 流程主角 | 人工台账 + T1/T2 脚本 | **两个智能体各跑一次 Run**，产出直接落工作台共享文件 |
| 采购员入口 | 填 `02-欠料回复` 总表 | 侧栏「欠料催办」**会话内行级回复**（可贴微信原文） |
| 人的动作 | 录单、复制粘贴、跑命令 | **只剩 3 类**：发车、回一行、跨周签字 |
| 确定性计算 | 与业务同层 | 全部退到 T1/T2（智能体只有 `read`，**无计算权**） |

**两个智能体的身份**【确证，`t2/src/config.ts:152-158`】：

| 角色 | 智能体 id | 名称 | 技能 | 工具 |
|------|-----------|------|------|------|
| 料（采购/物控） | `shortage-collaborator` | 欠料协同智能体 | `欠料协同执行` | `read@1.0.0` |
| 产（计划/物控） | `scheduling-collaborator` | 排产协同智能体 | `排产协同执行` | `read@1.0.0` |

**三条最容易被误述的事实（务必先读）**：

1. **催办卡片不由模型生成**。代开的「欠料催办」会话、以及在会话内提交行回复时返回的确认话术，都是 dsh-work 服务端**直接构造**的 `runs(status='succeeded')` + `messages` 记录，**不经过 DSH Worker、不调用模型**。【确证，`shortage-outreach-service.ts:121-163`、`shortage-row-reply-service.ts:107-146`】
2. **真正跑模型的是两个业务 Run**：T2 用 `agentId=shortage-collaborator` / `scheduling-collaborator` 建会话、传基线包/齐料分析单、启动 Run，DSH Worker 执行后把 **assistant 正文**回给 T2。【确证，`t2/src/pipeline-agents.ts:90-216`、`dsh-workbench-client.ts:229-269`】
3. **工作台会话接口返回的 `agentVersion` 前缀恒为 `dsh-work-assistant@`**（Postgres 会话仓储的显示层硬编码），与本次实际执行的智能体无关。因此 `t2/data/red-tickets.json` 中那条 `dsh-work-assistant@0.3.0` **不能**作为"哪个智能体执行的"证据。【确证，`postgres-conversation-repository.ts:492`】

**当前落盘状态快照**【确证，取自 `t2/data/`】：

| 项 | 值 |
|----|----|
| 最后一次流程 | 快照日 `2026-09-17`，指纹 `612dc8b0c3d37673` |
| 门控 | `gate = red`（原因 `run.failed`，2026-09-18T01:01:41Z，`last-failed.json`） |
| 齐套摘要 | 总工单 15 / 已齐套 2 / 可排 12 / 待料 1 / 待回复-格式异常 0 |
| 两个草稿 | `shortage-collaborator` → `run-6f331f0f-…`；`scheduling-collaborator` → `run-995c11f9-…`（均 `adopted`） |
| 反写回执 | 计划行数 15，`writeStatus = pending_mes_api` |
| 六步留痕 | `00-流程索引` + `01`–`06` 齐全（`2026-09-17`） |
| soak 对账 | `production-soak.json` → `records: []`（**0/5 天，尚未进入生产对账**） |
| 红灯单累计 | 8 条（含演示人为触发 1 条、上传 500 一条、404/401 各若干） |

---

## 二、系统分工与边界

| 项目 | 端口 | 在流程中的角色 | 关键约束 |
|------|------|---------------|---------|
| **dsh-work1**（Node 模块化单体 + PostgreSQL + DSH Worker） | 4190（API）、4174（员工端）、4180（管理端） | 智能体大脑、会话、团队空间、共享文件、权限、审计、SSE | DSH 是**唯一**执行内核；无 cron；无业务签字 API；无 Agent 互调 |
| **missing-materials `t2/`**（Docker 待命） | 8790 | 确定性计算（齐套/11 行）、编排、门控、签字、写回桩、六步留痕 | 智能体与外部系统之间**唯一**的 I/O 与编排边界 |
| **kaohe-tool** | 8760 | 四源汇集、11 行日考核实算、基线包来源 | 生产模式下缺源即红灯，**禁止回落 demo** |
| 外部系统 | — | 云通 ERP/QLBG、SRM、涂印、轻 MES API | MES 写回默认关闭 |

**设计铁律**【确证，`设计方案_双智能体欠料与排产协同系统.md` §11.1】：允许犯错（语义、话术、归因、档位），**不许静默犯错**（金额、跨周跨线、MES 四要素、11 行、齐套公式只能由固化工具算）。两个智能体**互不调用**，全部跨对象交换经 T2 中转（`kit-analysis.md` 就是那个中转物）。

---

## 三、两个智能体的定义

### 3.1 发布口径（管理端 JSON 发布，无代码包上传）

`npm run publish-agents` → `DshAdminClient.publishFromRepo()`【确证，`t2/src/clients/dsh-admin-client.ts:342-404`】：

1. `ensureWorkspaceTools()`：从 `/api/admin/v1/tools/catalog` 取工具，把 `read@1.0.0` 登记并授权给 Skill/Agent（未就绪则报错，不静默继续）。
2. 读仓库内四份文本：`skills/shortage-ops/SKILL.md`、`skills/scheduling-ops/SKILL.md`、`agents/shortage/SYSTEM.md`、`agents/scheduling/SYSTEM.md`。
3. 每个 Skill：`POST/PATCH /api/admin/v1/skills` → **必须** `POST /skills/test` 试运行通过 → `PATCH /skills/status {published}`。顺序是 upsert → test → publish，**测试不通过不允许发布**。
4. 每个 Agent：`POST/PATCH /api/admin/v1/agents` → `POST /agents/test` → `PATCH /agents/status {published}`，技能用锁版本引用 `skillId@version`。

### 3.2 智能体配置（两个智能体共用同一套治理字段）【确证，`dsh-admin-client.ts:299-392`】

| 字段 | 值 |
|------|-----|
| owner / 部门 | `T2` / `物控` |
| 可见性 | 全体试点员工 |
| roleIds | `role-employee`、`role-platform-admin` |
| dataScopes | `enterprise:authorized`、`workspace:authorized` |
| tools | `read@1.0.0` |
| maxTokens / timeoutSeconds | `8000` / `600`（600s 是平台允许上限） |
| 变更说明 | 快照竖切：收窄提示与 600s 超时 |

**平台侧红线**【确证，`server/src/modules/runtime`】：工具白名单在 DSH 侧 `tools/pre-execute` 钩子校验（不在 `DSH_ALLOWED_TOOLS_JSON` 即 deny），`bash`/`job_kill` 已 `disabled`，`write/edit` 只能写 `workspace/output/` 下 `.md/.txt/.csv`；策略缺失 → **空 allowlist（fail closed）**。这正是"两个智能体只会 `read`、不可能改数据"的机制保证。

### 3.3 职责与禁区（SYSTEM.md）

**欠料协同智能体**（`agents/shortage/SYSTEM.md`，L2 草稿模式）：

- 用 `read` 读 `baseline-package.md`（及 `short-*.md` 分片）；**只用文件里已有的数字**；禁止 glob/grep/bash。
- 输出四段：催办话术 → 语义解析 → 备料指令草稿 → 齐料引用。
- 台账「回复」为空或未填：**只列「待采购填写」，禁止编造交期**。
- 禁区：不计算齐套率/11 行/三区工单数（只引用齐套摘要）；不代签金额、合同、跨周改期；**不声称已写 MES 或已发企微**。

**排产协同智能体**（`agents/scheduling/SYSTEM.md`）：

- 用 `read` 读 `kit-analysis.md` 与 `kit-*.md`；禁止 glob/grep/bash。
- 输出三档候选（保守/平衡/激进）+ 改期影响 + 签字提示；默认推荐平衡档。
- 用户另附 `writeback-receipt.md` 时增加「反写回执解读」；无则写「反写待 T1」。
- 禁区：不重算齐套、不重算线体负荷；不写 MES、不代签；回执为 `pending_mes_api` 时**不得说"已写入 MES"**。

### 3.4 Run 提示词（T2 每次 Run 注入）

四个常量（`t2/src/agent-prompts.ts:5-28`），按 `config.fullAgentRun` 选择：

- `SHORTAGE_RUN_PROMPT_FULL`：读一次 `baseline-package.md`，覆盖齐套摘要 + **台账全量**，四段输出，回复为空只列待填。
- `SHORTAGE_RUN_PROMPT_SLICE`：只做齐套摘要 + **前 5 条欠料**（竖切验收口径）。
- `SCHEDULING_RUN_PROMPT_FULL` / `_SLICE`：全量齐套矩阵 / **前 3 条工单**，三档候选 + 改期影响，回执只解读不写。

`fullAgentRun` 判定：`T2_FULL_RUN=1/0` 显式覆盖，否则**等于 `isProduction`**——即 **demo 默认走竖切裁剪，生产默认全量**。【确证，`config.ts:83-91`】

### 3.5 文件挂载契约

| Run | 主文件 | 分片（仅在 fullAgentRun 时生成） | 分片规则 |
|-----|--------|-------------------------------|---------|
| 欠料 | `baseline-package.md` | `short-<采购员>.md` | 按欠料台账行的采购员分组，文件名做安全化截断 40 字符；主文件追加「分片索引」段 |
| 排产 | `kit-analysis.md` | `kit-<齐套状态>.md` | 按齐套矩阵行的状态分组；同样追加索引 |

【确证，`t2/src/t1/agent-slices.ts:27-77`】分片的意义：智能体被禁用 glob/grep，只能靠**主文件里的索引 + 按需 read**，避免它去扫目录。

---

## 四、全流程运作（六步闭环）

### 4.0 全景时序

```mermaid
sequenceDiagram
  autonumber
  participant MC as 物控/负责人
  participant WB as dsh-work 工作台
  participant T2 as T2 编排引擎(:8790)
  participant S as 欠料协同智能体
  participant P as 排产协同智能体
  participant MES as MES 写回口

  MC->>WB: 点「发起今日欠料催办」
  WB->>T2: POST /api/shortage/start-day（集成密钥）
  T2->>T2: T1 取源→基线包（指纹/齐套五数/11行/台账/矩阵）
  T2->>WB: 铺 01-数据整理、02-欠料回复、00-索引
  T2->>WB: POST /integrations/shortage-outreach（按采购员代开会话）
  WB-->>MC: 侧栏「欠料催办」出现本人欠料表格卡片
  MC->>WB: 会话内提交行回复（确认交期/延期/贴微信原文）
  WB->>T2: POST /api/outreach/buyer-reply
  T2->>S: Run 1（挂 baseline-package.md + 分片）
  S-->>T2: assistant 正文（催办/语义/备料/齐料引用）
  T2->>WB: 铺 03-欠料协同
  T2->>T2: 生成 kit-analysis.md（齐料分析单）
  T2->>WB: 铺 04-齐料判断
  T2->>P: Run 2（挂 kit-analysis.md + 分片）
  P-->>T2: assistant 正文（三档候选/改期/签字提示）
  T2->>WB: 铺 05-排产计划
  T2->>MES: 写回（默认关闭）→ 回执
  T2->>WB: 铺 06-反写回执 + 更新 00-索引
```

### 4.1 阶段 A：取数与基线包（T1）

**触发**：`runPipeline()`（生产模式先 `ingestDailySources`）。

**生产模式四源拉齐**【确证，`t2/src/t1/ingest.ts:25-77`）：ERP/QLBG 报表 → 涂印监视目录 → MES 班次产出（轻 MES API，按 `MES_LINE_DEPARTMENT_*` 映射）→ 主表（中宇产能表）；全部写入 kaohe inbox。**任一路失败即 `T1IngestError` → 开红灯单 `t1.ingest.failed` 并返回，禁止回落 demo**。

**基线包内容**【确证，`t2/src/t1/baseline.ts`】：

| 段 | 内容 |
|----|------|
| 数据整理分析（T1） | 快照日、指纹、源模式 |
| 齐套摘要 | 总工单 / 已齐套 / 可排 / 待料 / 待回复-格式异常（**五个数，智能体只准引用不准重算**） |
| 日考核 11 行 | 注塑、注塑(涂装)、注塑(组装)、五金(压铸/冲压)、精机(标"待核")、外采、涂装、印刷、SP/BC/LP 组装，各含实绩与目标 |
| 欠料台账（全量 N 行） | 料号/采购员/缺口/供应商/工单/回复…（`formatShortRow`） |
| 齐套矩阵（全量 M 行） | 工单/上线日/状态/数量/缺件（`formatKitRow`） |

指纹 = 整份 markdown 的 `sha256` 前 16 位，**同时是 Run 幂等键的输入之一**。

**demo 口径**：`T2_SOURCE=demo` 时读 `demo/.v2data.js` 快照 + 内置 9/1 演示 11 行；`T2_SOURCE=production` + `T2_MOCK=0` 才走实源，缺源开红灯且**不得用 demo 顶替**。

### 4.2 阶段 B：发车与代开催办会话

**人在工作台点一次**【确证，`WorkspaceDetailView.vue` → `shortage-outreach-workspace-routes.ts:66-79`】：

1. `POST /api/workbench/v1/workspaces/:workspaceId/shortage-outreach/start`
2. 服务端校验：员工身份 → 必须是**团队空间** → 当前用户必须是 `owner` 或 `admin`（`requireTeamRole(..., ['owner','admin'], {purpose:'execution'})`），否则 403。
3. 服务端带 `X-T2-Integration-Key` 调 T2 `/api/shortage/start-day`（地址由 `T2_START_DAY_URL` 决定；容器内**不得**用 `127.0.0.1`）。
4. T2 校验 `workspaceId` 与 `DSH_WORKSPACE_ID` 一致（不一致 409）、`ensureWorkspaceDemoReady()` 铺 `01`/`02`/`00-索引`（已有 watch 状态则不覆盖 `02`，避免抹掉采购员已填回复）→ 读 `last-pipeline.json` 基线 → `outreachAllMappedBuyers()`。

**代开会话**【确证，`buyer-outreach.ts:47-119` → `integration-routes.ts:30-72` → `shortage-outreach-service.ts:46-80`】：

- T2 按 `T2_BUYER_OUTREACH=姓名:userId` 逐人回调 `POST /api/workbench/v1/integrations/shortage-outreach`，带**该采购员名下**的欠料行 `rows[]`、`dedupeKey = shortage:<workspaceId>:<userId>:<快照日>`、标题 `欠料催办 · <姓名> · <日期>`。
- dsh-work 侧解析会话绑定的智能体版本，优先级：`agentVersionId` → `workspaceAgentMemberId`（T2 传 `DSH_SHORTAGE_AGENT_MEMBER_ID`，即空间内「欠料协同智能体」成员版本）→ 兜底默认工作台 Agent 版本。（T2 侧实际传 `workspaceAgentMemberId`【确证 `buyer-outreach.ts:56,74`】；该成员在环境里指向哪个智能体属部署配置【推断】）
- 一个事务内写入：`sessions(session_kind='shortage_outreach', outreach_dedupe_key=…)` + `runs(status='succeeded', idempotency_key='outreach-<dedupeKey>')` + `messages(role='assistant', 催办卡片)`，并记 `workspace_activity_events(kind='session_opened')`。
- 去重由唯一约束 `sessions_outreach_dedupe` 保证，**且只约束 `status='active'`**——归档后可再代开同日催办；并发冲突时回读既有会话并只刷新卡片内容。

**催办卡片结构**【确证，`shortage-outreach-card.ts:42-101`）：首条 assistant 正文内嵌一段 ```shortage-reply-table 围栏 JSON：`{version:1, snapshotDate, buyerName, rows[]}`，行字段 `wo, due, onlineDate, productName, mat, name, gap, vendor, heldWorkOrderCount, status(pending|confirmed|deferred), eta, replyContent, replyText`。前端 `ConversationView.vue` 解析该卡片渲染表格，`ShortageReplyTable.vue` 提供行内确认/延期。

### 4.3 阶段 C：采购员回复（两条入口）

**入口 1：会话内行级回复（现行主入口）**【确证，`shortage-row-reply-service.ts:32-171`】

1. 前端 `POST /api/workbench/v1/sessions/:sessionId/shortage-row-reply`，体 `{wo, mat, action:'confirm'|'defer', eta, replyContent?}`。
2. 校验：`eta` 必须 `YYYY-MM-DD`（否则 422）；工单号与料号非空；会话 `session_kind` 必须是 `shortage_outreach`；**提交人必须是会话创建者**（否则 403）。
3. 幂等键：`shortage-row:<sessionId>:<wo>:<mat>:<action>:<eta>:<contentSha256前12位>`；命中既有 Run 直接回既有 `runId`，不再写。
4. 一个事务内：插 `runs(status='succeeded')` + **user 消息**（`formatShortageRowReplyText`）+ **assistant ack 消息**（`formatShortageRowAckText`），并刷新会话 `last_active_at`。
5. 回写卡片 JSON 中该行 `status=confirmed|deferred` + `eta` + `replyText`。
6. **异步**转发 T2：`POST /api/outreach/buyer-reply`（带集成密钥，体 `{sessionId, runId, userId, text}`）；**转发失败只写错误日志，不回滚本地记录**。

**入口 2：物控侧 `02` 表版本轮询（保留通道）**【确证，`buyer-reply-watch.ts`】：按 `DSH_WATCH_INTERVAL_MS`（默认 15000ms）轮询空间内 `02-欠料回复-<日期>.xlsx` 的**当前版本号**，仅当 `versionNo > lastProcessedVersionNo` 才下载解析；解析后合并、推进下游并记 `lastProcessedVersionNo`。**不要求填满**——有多少填多少就往下走。

**T2 侧的回复合流**【确证，`buyer-session-reply.ts:87-139`】：按 userId 反查采购员姓名（未映射则 `ignored`）；解析优先级为 ①`【欠料行回复】`分块（字段 `工单号/欠料信息A/回复确认/回复内容`）②按料号逐行匹配文本 ③单料单行整体作为回复；全部为空则 `ignored`；内存 `processedRuns` 去重（进程内）。合并后**重算基线指纹**，再进入阶段 D。

### 4.4 阶段 D：Run 1 —— 欠料协同智能体

**T2 编排**【确证，`pipeline-agents.ts:39-155`】：

1. 建 staging 目录 `t2/data/staging/<runAt>/`，写入本轮 `baseline-package.md` 与全量模式下的 `short-*.md`。
2. 幂等键 `idempotencyKey = sha256(runAt|agentId|stage|fingerprint)[:32]`。
3. `runAgent()` 四步：`POST /sessions`（agentId、标题 `欠料协同 <日期>`）→ `POST /sessions/{id}/files`（主文件，`application/octet-stream` + `X-File-Name`）→ 逐个上传分片 → `POST /sessions/{id}/runs`（`prompt` = 对应 Run 提示词、`fileIds`、`idempotencyKey`）。
4. 等结果：读 `GET /runs/{id}/events`（SSE 文本解析），累加 `assistant.delta`、以 `assistant.completed` 覆盖、监听 `run.failed`；同时每秒 `GET /runs/{id}` 轮询状态与**权威正文**；终态为 `succeeded|failed|cancelled` 才返回；**超时 30 分钟**抛错。首次失败**自动重试一次**，幂等键加后缀 `-retry`（重试会新建 Run，不覆盖历史）。
5. 产出写草稿：`DraftRecord{stage:'shortage', runId, agentId, aiOutput, status:'pending'}`；`autoAdopt` 默认 true → `adopted`（`humanOutput = aiOutput`）。
6. 以采纳稿铺 `03-欠料协同`。

**失败分支**：Run 抛错 / 返回 `failed` / 演示注入 `simulateRunFailed` → 开红灯单（`reason='run.failed'`，带 `runId` 与 `agentVersion`）→ `gate=red` → **下游排产与 MES 写回整体冻结**，本次流程到此为止。

### 4.5 阶段 E：齐料分析单与 Run 2 —— 排产协同智能体

**齐料分析单**【确证，`baseline.ts:117-125`】：`kit-analysis.md` = 整份基线包 + `## 欠料 Agent 草稿摘要`（Run 1 正文前 2000 字符）。这就是**两个智能体之间唯一的数据通道**（T2 中转，智能体互不调用）。铺 `04-齐料判断`。

**Run 2 编排**：同阶段 D 的四步，挂 `kit-analysis.md` + `kit-*.md`，提示词为排产版；Run 出草稿后：

- **跨周签字判定**【确证，`gate/scan.ts:36-38`】：正文匹配 `/跨周|需人工签字|签字提示/i` → 生成 `SignoffRecord{type:'cross_week', required:true}`；演示默认 `autoSign=true`，签字人写为 `mc-demo`。
- `autoAdopt` 默认 true → 采纳。

### 4.6 阶段 F：MES 写回与反写回执

【确证，`pipeline-agents.ts:255-277`、`t1/mes-write-port.ts`、`mes/writeback-receipt.ts`】

1. `buildMesProductionPlan(baseline, schedulingDraft)` → 结构化计划（`status='scheduled'` 且**有建议上线日与数量>0** 的行才可写）。
2. 写口二选一：`MES_WRITE_ENABLED=1` **且** `MES_IMPORT_LINE_TASKS_ALLOWED=1` → `LightMesImportLineTasksPort`（按 `MES_LINE_DEPARTMENT_{SP,BC,LP,DEFAULT}` 分组，POST `/open/xiangbnController/importProductionLineTasks`，体含 `tid/planQty/planStartTime`）；否则 → `PendingMesWritePort`，返回 `writeStatus='pending_mes_api'`。
3. 计划落盘 `output/mes-plan/plan-<日期>-<时间戳>.json|.csv`；写 `writeback-receipt.md`（staging + `data/` 各一份），字段：快照日、基线指纹、计划单路径、计划行数、`writeStatus`、说明；**文末固定注明"本文件由 T2 生成；排产 Agent 仅解读，不执行写回"**。
4. 写 MES 交接桩 `output/mes-handoff/handoff-<时间戳>.json`。
5. 铺 `05-排产计划`、`06-反写回执`，并更新 `00-流程索引`。

**关键护栏**：当写口关闭时回执为 `pending_mes_api`，SYSTEM.md 明文禁止智能体声称"已写入 MES"——**演示口播同样禁止这样说**。

### 4.7 阶段 G：六步留痕

| 序号 | 文件 | 谁产生 | 说明 |
|------|------|--------|------|
| 00 | `00-流程索引-<日期>.md` | 自动 | 六步状态表（done/pending/waiting_buyer），文末注明"T2 自动生成" |
| 01 | `01-数据整理-<日期>.xlsx` | 自动 | T1 基线（11 行 + 齐套摘要 + 欠料台账） |
| 02 | `02-欠料回复-<日期>.xlsx` | 物控留痕（可选） | 采购员主入口已改为会话行回复 |
| 03 | `03-欠料协同-<日期>.xlsx` | 自动 | 欠料智能体采纳稿 |
| 04 | `04-齐料判断-<日期>.xlsx` | 自动 | 齐套 + 三区工单 |
| 05 | `05-排产计划-<日期>.xlsx` | 自动 | 排产智能体采纳稿 + 结构化计划 |
| 06 | `06-反写回执-<日期>.xlsx` | 自动 | `writeStatus` 与逐行结果 |

**版本语义**【确证，`flow-artifacts.ts:334-362`】：同名文件**不覆盖**——先按名查 `logicalFileId`，命中则 `POST .../files/{logicalFileId}/versions` 追加新版本（带 `X-File-Note`），未命中才新建。本地另存副本 `t2/data/flow-artifacts/<日期>/` 供运维排障。

---

## 五、平台侧运行机制

### 5.1 身份、权限与数据范围

- 员工经 AI Hub OIDC 登录，服务端建立身份与 `actor`（**不信任浏览器声明**）；授权判定用 `roles.permissions` + `workspace_members.member_role`。界面上的 `UserRole`（`platform_admin|business_admin|auditor|department_manager|employee`）由会话仓储派生【确证】，其**不参与授权判定**属【推断】。
- 权限码全集：`workbench:use`、`workbench:manage`、`admin:*`、`admin:read`、`admin:write`、`audit:read`；`role-platform-admin` 在 `0010` 被覆写为 `["admin:*","workbench:use"]`。【确证】
- 团队空间角色 `owner|admin|member|viewer`，`viewer` 不能执行任务；**owner 恰 1 名**（deferrable 约束触发器 `team_workspace_single_owner`）。【确证】
- 能力授权：`workspace_capability_grants` + 溯源表 `workspace_grant_sources(source_type='agent_member'|'manual'|'legacy_unresolved')`；每次变更 `bumpTeamAuthRevision`，由 `run-revocation-sweep` 扫描并 `systemCancelRun` —— **收权后正在跑的 Run 会被系统取消**。【确证】
- 空间不存在/已归档在**执行轨**一律 fail-closed 403，不降级为个人空间路径。归档空间**只读保留**（`allowArchived:true` 供读）。【确证】

### 5.2 Run / Attempt 生命周期

| 环节 | 机制 |
|------|------|
| 状态机 | `queued → running → succeeded|failed|cancelled`，另有 `cancel_requested`；三个终态无出边 |
| 幂等 | `runs` 唯一约束 `(tenant_id, session_id, requested_by, idempotency_key)`；`createRun` 用 `on conflict do nothing` 后回读既有行 |
| 调度 | 内存 `pendingExecutions` + `pumpScheduler()` → `claimAttempt()`；要求 `runtimes.scheduling_status='accepting'`，否则 500ms 后重排 |
| 超时 | `manifest.limits.timeout_seconds = min(agent.timeoutSeconds, runtimePolicy.timeoutSeconds)`；Runtime 侧 `session/cancel` → 3s 宽限 → `SIGKILL`，错误码 `RUN_TIMEOUT` |
| 重试 | 仅 `failed`/`cancelled` 可重试，**新建不可变 Attempt**，不覆盖历史 |
| 取消 | 用户取消走 `orchestration.cancel`；系统撤权走 `systemCancelRun`（不做 owner 校验） |
| 二次授权 | 执行前再次校验，拒绝则 `AUTHORIZATION_REVOKED` |

【以上均为确证，`run-orchestration-service.ts`、`postgres-run-repository.ts`、`run-state-machine.ts`】

### 5.3 执行路径：从点击到 DSH Worker

1. 前端 `POST /sessions/{id}/runs` → `orchestration.startRun()`：`authorizeRuntime()` → 写 `messages(role='user')` → 取 Agent 运行时快照与 `model_routes('default')` → 组装 **Runtime Manifest** → `compileRuntimeManifest`（canonical JSON + `sha256`）→ `runs.createAttempt()` 落**不可变** manifest。
2. Manifest 关键字段：`manifest_version:'1.0'`、`agent_configuration{system_prompt, skill_instructions[]}`、`tools[]{id,version}`、`data_scopes`、`permission_policy{approval_mode, network_policy:'deny', write_policy:'workspace_only'}`、`input{message, conversation_history?, file_mounts[]}`、`limits{timeout_seconds, max_output_bytes, max_tool_calls}`、`trace_id`。
3. `DshAcpRuntimeAdapter` 建 attempt 目录 → 以 `0400` 物化 `file_mounts` 与 `workspace/skills/<id>/` → 写 `manifest.json` → **每个 Attempt 一个 worker 子进程**（`apps/cli/src/bin.ts --profile acp --patch …`），env 注入 `DSH_AGENT_SYSTEM_PROMPT`、`DSH_ALLOWED_TOOLS_JSON`、`DSH_MAX_TOOL_CALLS`、`DSH_WORKSPACE_ROOT`、`DSH_TOOL_APPROVAL_MODE`、`DSH_PERMISSION_MODE='workspace-write'`。
4. ACP 握手（**换行分隔 JSON-RPC，无 Content-Length 分帧**）：`initialize` → `session/new` → `session/prompt`；worker 以 `session/update`（`assistant.delta`）回流，工具授权请求走 `session/request_permission`——本项目 `permissionDecision` **恒为 `reject_once`**（无人工审批通道，fail closed）。
5. 终稿 `assistant.completed` → `run.completed`（含 token/tool 计数）。
6. 落库：`run_events` → **`assistant.completed.display_message` 追加引用脚注后写入 `messages(role='assistant')`**（message id `message-assistant-<event_id>`）→ `model_usage_events` + `audit_events(run.completed)`。
7. 前端收到终态事件后 `wait(100)` → `GET /runs/{id}` **回读权威正文**（来自 `messages`，不是本地流拼接）→ 关流渲染。

【以上均为确证；关键点：`run.completed` 不写正文，**权威产出只有 `messages` 里的 assistant 正文**——这也正是《落地计划》写明的口径："产出权威来源：`messages` 中 assistant 角色正文，不依赖 artifact.publish"。】

### 5.4 SSE 事件面

`GET /api/workbench/v1/runs/{runId}/events`：250ms 轮询、15s 心跳注释帧、支持 `Last-Event-ID` 断点续传、终态且连续两次空轮询后关闭；**团队空间逐批写出前重新校验读权限，收权即断流（fail-closed 403）**。事件类型全集：`run.queued, run.started, assistant.delta, assistant.completed, approval.required, approval.resolved, run.cancel_requested, run.cancelled, run.failed, run.completed`。前端在 steps 渲染时**显式过滤** `assistant.delta/completed`，正文只从 `messages` 取。【确证】

### 5.5 三层幂等对照

| 层 | 键 | 作用 |
|----|----|------|
| T2 编排 | `sha256(runAt|agentId|stage|fingerprint)[:32]` | 同一快照同一阶段的重复触发不产生第二个业务 Run |
| T2 重试 | 上述键 + `-retry` | 首次失败允许一次重试，且**不覆盖**首次 Attempt |
| 平台 | `runs` 唯一约束 `(tenant, session, requested_by, idempotency_key)` | 传输层去重 |
| 行回复 | `shortage-row:<sessionId>:<wo>:<mat>:<action>:<eta>:<contentSha256前12位>` | 采购员重复点提交不重复落账、不重复触发 T2 |

### 5.6 审计与留痕

- `audit_events(actor_type, actor_id, action, object_type, object_id, result, trace_id, safe_context, occurred_at)`；已实现 action 覆盖 `agent.publish/disable/enable/rollback`、`skill.publish/install/…`、`run.create/retry/cancel.request/completed/failed/recovered-after-restart`、`authorization.workbench/runtime`、`workspace.archive/restore/grant_source.reconcile`、`model_route.create` 等；`safe_context` 经敏感信息脱敏；查询走视图 `operational_events`（`GET /api/admin/v1/audit-events`）。
- 工具调用另有 `tool_audit_logs`（**只记参数与决策，不记返回内容**——已知缺口）。
- 工作台侧另有 `workspace_activity_events`（如 `session_opened`），与会话创建**同事务**写入。
- **已知缺口**：多数管理写操作只写成功路径，失败请求不留审计事实；审计表无 TTL/分区/归档。

---

## 六、门控、签字与人机分级

### 6.1 门控规则（`t2/src/gate/scan.ts`）【确证】

| 条件 | 结果 |
|------|------|
| 演示 `forceRed` | `red`（"人为触发红灯冻结"） |
| 齐套矩阵为空（`kitSummary.total <= 0`） | `red`（"齐套矩阵为空"） |
| 待回复/格式异常占比 > 35% | `yellow` |
| 11 行中存在 `value < target × 0.5` 的严重未达标项 | `yellow` |
| 其余 | `green` |

**红灯后果**：不做后续任何阶段，开红灯单并落 `data/red-tickets.json`；且 `gate=red` 时**下游整体冻结**（Run 失败同样置红）。

### 6.2 草稿与签字状态机

- 草稿：`pending → adopted | rejected | edited`；`adopted` 即 `humanOutput = aiOutput`（本次流程自动采纳）。`edit` 会写 `corrections.json`：`{draftId, field, aiValue(前500字), humanValue(前500字), operator, at}` —— **AI 原稿与人改稿成对留痕**，这是"允许犯错但不许无痕"的实现。
- 签字：类型 `cross_week | amount_limit | supplier_dispute`；当前仅跨周由正文关键词自动触发。**签字口永不退出**（跨周/跨线、金额超限、供应商争议）。
- 一键回退：任一智能体可从 L5 降回 L4/L3/L2（回到"建议-人定稿"），配置库与考核指标保留。

### 6.3 人机分级

| 级别 | 含义 | 本次流程位置 |
|------|------|-------------|
| L2 | AI 出草稿，人逐条确认 | **当前两个智能体的运行档位**（SYSTEM.md 标题即"L2 草稿模式"） |
| L3 | AI 处理常规项，人处理异常项 | 培养期目标 |
| L4 | AI 全权处理，人抽查 | 培养期目标 |
| L5 | 全权接管，人只按灯行事 | 目标态 |

升级规则：**连续 3 个工作日采纳率 ≥90% 才升一级**；任一刻可一键回退。

---

## 七、产物与状态文件索引

| 类别 | 路径 | 内容 |
|------|------|------|
| 本轮暂存 | `t2/data/staging/<runAt>/` | `baseline-package.md`、`short-*.md`、`kit-analysis.md`、`kit-*.md`、`writeback-receipt.md` |
| 流程留痕 | `t2/data/flow-artifacts/<日期>/` + 工作台共享区 | `00`–`06` |
| 计划与回写 | `output/mes-plan/plan-*.json|.csv`、`output/mes-handoff/handoff-*.json` | 结构化排产计划、交接桩 |
| 流程状态 | `t2/data/last-pipeline.json`、`last-failed.json`、`gate.json` | 最近结果、失败原因、门控色 |
| 人工动作 | `t2/data/drafts.json`、`signoffs.json`、`corrections.json`、`human-clicks.json` | 草稿、签字、修正日志、点击计数 |
| 异常 | `t2/data/red-tickets.json` | 红灯单（含 `runId`/`agentVersion`/原因） |
| 采购回复 | `t2/data/buyer-reply-watch.json` | 空间 ID、02 文件 `logicalFileId`、版本号、表指纹 |
| 对账 | `t2/data/production-soak.json`、`output/parity/<日期>/` | 5 日 soak 登记、双轨对账三张表 |

---

## 八、运行手册

### 8.1 环境变量

**dsh-work 侧（`dsh-work1/.env`）**

| 变量 | 含义 |
|------|------|
| `T2_INTEGRATION_KEY` | 与 T2 侧一致；**未配置则集成接口 503**、发车直接 422 |
| `T2_START_DAY_URL` | T2 发车地址；server 在容器内时用 `http://host.docker.internal:8790/api/shortage/start-day` |
| `T2_LEDGER_URL` / `T2_OUTREACH_REPLY_URL` | 台账、回复转发地址 |
| `DSH_WORK_DATABASE_URL`、`DSH_WORK_SERVER_PORT`(4190)、`DSH_WORK_DATA_ROOT` | 持久化与数据根（**DB 与数据目录必须一起备份**） |
| `DSH_WORK_AUTH_MODE`、`AI_HUB_*` | OIDC 登录与员工目录同步 |
| `DSH_RUNTIME_HOME`、`DSH_EXPECTED_VERSION/COMMIT` | DSH 检出位置与版本钉死 |
| `DSH_WORK_SKILL_SOURCE_HOSTS`、`DSH_WORK_PYTHON_IMAGE/PACKAGES` | Skill 安装来源白名单、Python 沙箱 |

**T2 侧（`t2/.env`，见 `.env.example`）**：`DSH_WORK_BASE_URL`、`DSH_ADMIN_ORIGIN`、`DSH_WORKBENCH_ORIGIN`、`DSH_WORKSPACE_ID`、`T2_INTEGRATION_KEY`、`T2_BUYER_OUTREACH`（采购员显示名:工作台 userId，**姓名须与台账 buyer 列一致**）、`DSH_SHORTAGE_AGENT_MEMBER_ID`（空间内欠料智能体成员 id）、`DSH_WATCH_INTERVAL_MS`（默认 15000）、`T2_DATA_DIR`、`T2_PORT`(8790)、`T2_SOURCE`(demo|production)、`T2_MOCK`、`T2_FULL_RUN`、`T2_SCHEDULING_TIER`、`DSH_ADMIN_COOKIE`、`DSH_WORKBENCH_COOKIE`，以及 `MES_*` / `ERP_*` / `TUYIN_WATCH_DIR` / `MASTER_CAPACITY_PATH` 等取数配置。

> 注：`DSH_WORK_DSH_SESSIONS_ROOT` 被代码读取但**未登记在 `.env.example`**（文档与代码存在差异）。

### 8.2 常用命令

```bash
# 1) 发布两个智能体（Skill + Agent，管理端 JSON，无代码包）
cd t2 && npm run obtain-admin-cookie && npm run publish-agents

# 2) 员工端会话 Cookie（占位说明，见文件内注释）
npm run obtain-workbench-cookie

# 3) 环境自检
npm run verify-runtime          # 工作台会话 + default 模型路由 + kaohe
npm run verify-agent-snapshot   # 窄化基线跑一次欠料智能体
npm run check-agent-runtime-policy

# 4) 端到端
npm run pipeline                # 竖切全流程
npm run pipeline -- --mock
npm run watch-buyer-replies     # 物控侧 02 轮询（演示现场不要执行）
npm test

# 5) 生产日
npm run daily-production        # = ingest-sources → pipeline → export-parity-report
npm run record-soak-day -- --pass | --fail "原因"
npm run production-soak-status

# 6) 容器
cd t2 && docker compose up -d --build
cd ../dsh-work1 && docker compose up -d --build workbench server
```

### 8.3 工作台演示口播路径（六步）

演示员**只在网页点选，不打开终端、不跑 npm**：

1. 打开工作台 → 团队空间「欠料回复演示」（`http://localhost:4174/workspaces/ws-77f1afb8-…`，须用 `localhost`）。
2. 负责人/管理员点页头 **「发起今日欠料催办」**（T2 待命容器不会自动铺表/代开）。
3. 打开共享文件 `01-数据整理-<日期>.xlsx`，讲 11 行、齐套摘要、欠料台账。
4. 采购员打开侧栏 **欠料催办**，粘贴微信原文或填表格行回复并发送。
5. 稍候刷新共享区：出现 `03`、`04`、`05`、`06`，`00-流程索引` 更新；未回复的料在 03 中仍为待填。
6. 需要时点开空间里的欠料/排产智能体会话，对照 03、05 中的 Agent 原文。

**禁止**：现场执行 `npm run pipeline` / `watch-buyer-replies`；`06` 的 `writeStatus` 为 `pending_mes_api` 时**不得口播"已写入 MES"**。

### 8.4 故障处置（对照真实红灯单）

| 现象 | 根因（历史实例） | 处置 |
|------|-----------------|------|
| `dsh workbench /api/workbench/v1/sessions failed 401: 登录会话不存在或已过期` | Workbench Cookie 失效 | 重新 `obtain-workbench-cookie`，更新 `DSH_WORKBENCH_COOKIE` |
| `… /sessions failed 404: Agent 不存在或当前用户不可用` | 智能体未发布或未加入该空间 | `publish-agents` 后确认空间 agent member 与 `DSH_SHORTAGE_AGENT_MEMBER_ID` |
| `upload failed 500: 文件操作未完成` | 文件上传失败 | 检查文件大小/存储，重跑该轮（幂等键会新建 Attempt） |
| `欠料 Agent 返回失败状态` | Run 终态 failed | 查 Run 详情与 `run_events`；修好后重试 |
| 前端提示欠料引擎不可用（502 `shortage_engine_failed`） | T2 容器未启动 | 启 T2 容器；确认加入 `dsh-work_default` 网络（Alpine fetch 不能用 `host.docker.internal`） |
| 「发起今日欠料催办」按钮不出现 | 非 owner/admin，或镜像未重建 | 查 `/workspaces/{id}/members` 的 `currentUserRole`；`docker compose up -d --build workbench server` 后 Ctrl+F5 |

---

## 九、验收与当前状态

### 9.1 一周竖切 7 条验收（`docs/落地计划_一周竖切.md`）

| # | 验收项 | 状态（据代码与产物） |
|---|--------|---------------------|
| 1 | `npm run pipeline` 随时触发，不绑时段 | 具备 |
| 2 | T1/kaohe 给出基线 + 11 行（或 mock 基线） | 具备（生产缺源开红灯） |
| 3 | dsh-work 欠料 Agent Run → assistant 正文回 T2 | 具备（`pipeline-agents.ts`） |
| 4 | 人在 T2 采纳/驳回/改稿；修正日志落盘 | 具备（`signoff-store.ts`） |
| 5 | 非红立刻开排产第二 Run；跨周走签字口 | 具备（`drafts.json` 有三轮真实 Run 对） |
| 6 | 可演示红灯冻结下游 + 值班单 | 具备（`forceRed` + `red-tickets.json`） |
| 7 | MES 只生成交接文件桩 | 具备（`output/mes-handoff/`） |

### 9.2 指标目标

| 对象 | 指标 | 目标 |
|------|------|------|
| 欠料智能体 | 话术草稿采纳率 / 备料指令采纳率 / 归因采纳率 | ≥90% |
| 欠料智能体 | 语义解析准确率 | ≥98%（解析不出转人工不计分母） |
| 欠料智能体 | 异常漏报率 | ≤1% |
| 排产智能体 | 排产方案采纳率 | ≥85% |
| 排产智能体 | 写回成功率（工程目标） | ≥99.9% |
| 业务 | 齐套率 | 50%~80% → ≥90%（分阶段爬坡） |
| 业务 | 欠料回复留痕率 | 0 → 100% |
| 业务 | 人工介入 | ≤3 处/日，且均为判断类 |

### 9.3 如实状态（不要对外扩大）

- **门控当前为红**（最后一次 `run.failed`），且 `production-soak.json` 的 `records` 为空——**双轨对账 5 日 soak 尚未开始**，投产 soak 未达标。
- 采纳动作目前由 `autoAdopt`/`autoSign` 默认自动完成，签字人写死为 `mc-demo`；`human-clicks.json` 的 12 次点击全部发生在 2026-09-10，**是演示确认台的计数，不是当前工作台路径的人工计数**。
- 8 位采购员分区、企微触达、ECN 三类差异、真实 MES API、服务账号，均属"本月不做"或培养期范围。
- 生产模式的真实实源取数（ERP/涂印/MES/主表）需现场环境验证；缺源应红灯，**不得用 demo 顶替**。

---

## 十、风险、边界与待办

| # | 风险 / 边界 | 说明与建议 |
|---|------------|-----------|
| 1 | **排产侧无平台专用模块** | dsh-work 内只有欠料被硬编码为领域流（`session_kind='shortage_outreach'` + T2 集成）；排产完全靠通用机制（发布 Agent → 加入空间为 agent member → 挂 Skill → Run）承载。表述应为"同一平台机制下的两条业务流"，不是两套代码路径 |
| 2 | **催办卡片与行回复不跑模型** | 二者是平台构造的 `succeeded` Run；报告与演示都不能说"欠料卡片由智能体生成" |
| 3 | **显示名硬编码** | 工作台会话 API 的 `agentVersion` 恒为 `dsh-work-assistant@<版本>`（显示层硬编码），红灯单里的 `agentVersion` 不能作为执行主体证据；建议按实际 Agent 名称渲染 |
| 4 | **无人工审批通道** | `permissionDecision` 恒 `reject_once`；若将来给智能体放开非 `never` 审批策略的工具，会被直接拒绝（fail closed） |
| 5 | **智能体只读且判定脆弱** | 跨周签字靠正文正则匹配（`跨周|需人工签字|签字提示`）触发；智能体改写措辞可能漏触发 → 建议改为结构化字段（如 Run 附加 `signoffHints`） |
| 6 | **回复合流依赖姓名映射** | `T2_BUYER_OUTREACH` 的姓名必须与台账 buyer 列一致，否则该采购员回复被 `ignored`（静默丢弃风险） |
| 7 | **内存去重** | `processedRuns` 为进程内集合，重启后失效；平台层幂等键可兜底，但跨系统仍有重复推进窗口 |
| 8 | **MES 写回未开** | 当前恒 `pending_mes_api`；接通前不得宣称写回成功，`MES_TID`/`MES_LINE_DEPARTMENT_*` 必须配置完整 |
| 9 | **T1 取数依赖现场四源** | 生产模式任一源缺失即红灯；建议保留 Excel 兜底通道的可用性演练 |
| 10 | **审计不对称** | 管理写操作失败路径不留审计；`tool_audit_logs` 不记工具返回内容；审计表无归档策略 |
| 11 | **签字人写死** | `autoSign` 签名人为 `mc-demo`，真实签字人/权限落地前不能作为责任凭证 |

---

## 附录 A：关键路由与文件索引

**dsh-work → T2（集成密钥 `X-T2-Integration-Key`）**

| 方法 | 路径（T2） | 用途 |
|------|-----------|------|
| POST | `/api/shortage/start-day` | 工作台发车 → 铺基线/代开会话 |
| POST | `/api/outreach/buyer-reply` | 会话行回复转发 |
| GET | `/api/health`、`/api/state`、`/api/shortage/ledger` | 健康、确认台状态、欠料总表 |
| POST | `/api/pipeline`、`/api/pipeline/retry`、`/api/reset`、`/api/drafts/adopt-all`、`/api/drafts/reject-all` | 手动跑流程、重试、重置、批量采纳/驳回 |

**T2 → dsh-work**

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/workbench/v1/integrations/shortage-outreach` | 代开欠料催办会话 |
| POST | `/api/admin/v1/skills`、`PATCH /skills`、`POST /skills/test`、`PATCH /skills/status` | 技能发布 |
| POST | `/api/admin/v1/agents`、`PATCH /agents/draft`、`POST /agents/test`、`PATCH /agents/status` | 智能体发布 |
| POST | `/api/workbench/v1/sessions`、`/sessions/{id}/files`、`/sessions/{id}/runs` | 建会话/挂文件/起 Run |
| GET | `/api/workbench/v1/runs/{id}`、`/runs/{id}/events`（SSE） | 状态与事件 |
| GET/POST | `/api/workbench/v1/workspaces/{id}/files`、`/files/{logicalFileId}/versions` | 共享文件与版本 |
| POST | `/api/workbench/v1/workspaces/{id}/shortage-outreach/start` | 员工端点（owner/admin） |
| POST | `/api/workbench/v1/sessions/{id}/shortage-row-reply` | 采购员行回复 |
| GET | `/api/workbench/v1/workspaces/{id}/shortage-ledger`、`/sessions/{id}/shortage-ledger` | 欠料总表 |

**核心源码**

- 编排与留痕：`t2/src/pipeline.ts`、`pipeline-agents.ts`、`workspace/flow-artifacts.ts`、`workspace/buyer-session-reply.ts`、`workspace/buyer-reply-watch.ts`
- 发布与客户端：`t2/src/clients/dsh-admin-client.ts`、`clients/dsh-workbench-client.ts`、`workspace/dsh-workspace-client.ts`
- 智能体定义：`agents/shortage/SYSTEM.md`、`agents/scheduling/SYSTEM.md`、`skills/shortage-ops/SKILL.md`、`skills/scheduling-ops/SKILL.md`、`t2/src/agent-prompts.ts`
- 确定性计算：`t2/src/t1/{baseline,ingest,agent-slices,mes-write-port}.ts`、`t2/src/gate/scan.ts`、`t2/src/mes/*`
- 平台侧：`dsh-work1/server/src/modules/run/*`、`modules/runtime/*`、`http/workbench/{integration-routes,shortage-outreach-workspace-routes,conversation-routes}.ts`、`modules/workbench/application/shortage-*.ts`、`migrations/0039*`、`0040*`

## 附录 B：术语表

| 术语 | 含义 |
|------|------|
| T1 | 数据侧拿取管道：四源取数、清洗、指纹、MES 写回口 |
| T2 | 编排侧唯一横向串联点：状态编排、门控、签字、留痕；也是两个智能体之间唯一的数据通道 |
| 基线包 | 当日欠料基线，含齐套摘要五数、11 行日考核、欠料台账、齐套矩阵、指纹 |
| 齐料分析单 | 基线包 + 欠料智能体草稿摘要，作为排产 Run 的输入 |
| 反写回执 | T1 生成的 MES 写回结果（`written`/`pending_mes_api`/`failed`），排产智能体只能解读 |
| 三区工单 | 可排（已齐套）/ 待料（已回复有交期）/ 待回复（交期悬空） |
| 六步留痕 | `00` 索引 + `01`–`06`，同名文件以新版本追加，不覆盖 |

## 附录 C：事实来源与核对方法

1. **代码直读**：`t2/src/**`（编排、工具、门控、留痕）、`dsh-work1/server/src/**`（Run/Runtime/权限/审计/欠料工作台）、`dsh-work1/server/migrations/**`；行号级证据见正文引用。
2. **落盘产物**：`t2/data/last-pipeline.json`、`last-failed.json`、`gate.json`、`drafts.json`、`signoffs.json`、`red-tickets.json`、`human-clicks.json`、`buyer-reply-watch.json`、`production-soak.json`、`writeback-receipt.md`、`data/flow-artifacts/2026-09-17/*`、`data/staging/*`、`output/mes-plan/*`、`output/mes-handoff/*`。
3. **文档**：`README.md`、`CLAUDE.md`、`AGENTS.md`、`docs/development/overview.md`、`docs/落地计划_一周竖切.md`、`设计方案_双智能体欠料与排产协同系统.md`、`t2/docs/dsh-workbench-demo.md`、`t2/docs/parity-daily-runbook.md`、`t2/docs/production-soak-checklist.md`。
4. **未取证项**（本文已标注为【推断】或列入风险）：当前环境 `DSH_SHORTAGE_AGENT_MEMBER_ID` 实际指向哪个智能体成员；真实生产实源取数结果；MES 真实写回；8 采购员分区运行情况。

> 本节存在的意义：报告中的每条结论都应能回溯到上述三类来源之一；凡不能回溯的，已在正文标注为推断或列入第九章"如实状态"。
