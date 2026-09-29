# 欠料全集 · missing-materials-for-full-set

中宇 / 赛肯户外 **前制程齐套 → 欠料协同 → 排产写回 MES** 全流程仓库。

> 本仓库原名 `Front-end-process-planning-workflow`。该名字只覆盖流程的**第一步（日考核）**，而**欠料协同在范围与流程上包含日考核工具**，故按「欠料全集」重新命名，两套内容**同仓并置**存放（2026-09-29 合并）。

## 1. 一眼看懂

```
欠料协同与排产（本仓主线）                    日考核工具（本仓子项目，已先交付）
  t2/        编排引擎 T2 · 8790        ──依赖──▶  kaohe-tool/ · Docker 8082
  agents/    shortage / scheduling 智能体
  skills/    欠料协同执行 / 排产协同执行
  demo/      全链原型 v2–v5            ──依赖──▶  dsh-work1（独立仓库）· 4190
```

- **确定性计算只留在固化工具里**：齐套率、日考核 11 行、工单分区由 `kaohe-tool/` 与 `t2/` 计算；智能体只读不写、只引用不重算。
- **两个智能体之间没有直接调用**：欠料智能体产出齐料分析单 → T2 调度引擎 → 排产智能体，T2 是唯一横向串联点。

## 2. 目录导航

| 目录 | 子系统 | 说明 | 形态 / 端口 |
|---|---|---|---|
| `kaohe-tool/` | 日考核工具（已交付） | 四源（总表 / MES / 齐套涂印 / QLBG）→ 日考核 11 行 → 写回总表**副本**；FastAPI + 无框架前端 + PyInstaller exe | Docker **8082**（容器内 8760）；开发 8760 |
| `t2/` | 欠料编排引擎 T2 | T1 取数 → 基线包 → 欠料智能体 Run → 人采纳/改稿 → 排产智能体 Run → MES 交接文件 | Node/TS，**8790** |
| `agents/` `skills/` | 双智能体 | `shortage` / `scheduling` 的 SYSTEM 提示词与 SKILL 定义，发布到 dsh-work 管理端 | 管理端 JSON 发布 |
| `demo/` | 原型 | 全链单文件原型 v2–v5：数据汇总 → 欠料回复 → 齐套判定 → 排产写回 | 静态 HTML |
| `online-reports/` | 报告 | 智能体上岗全景、软件先行 vs 智能体先行 对比 | 静态 HTML |
| `docs/` | 文档 | 见 §6 文档索引 | — |
| `evals/` | 评测 | 竖切评测用例 `cases.json` | — |
| `output/` | 运行产物 | MES 交接文件 / 排产计划（**不入库**） | — |
| `prototype/` | 历史 | 第一版原型 | 静态 HTML |
| `_旧系统归档/` | 历史 | 旧齐套跟踪系统源码归档（qianzhicheng） | Python |
| 根目录 `设计方案_*` `纪要_*` `报告_*` | 方案与会议 | 双智能体系统设计方案 V1.1、09-03 四份纪要、双智能体全流程报告（md + html） | — |

## 3. 两套内容如何兼容存放（本次合并做了什么）

1. **`kaohe-tool/` 原位不动** —— 服务器交付清单里的 `cd <仓库>\kaohe-tool` → `docker compose build` / `up -d` 逐条照旧。本次只做**并置新增**，未移动任何既有文件。
2. **跨项目路径改为同仓相对路径**：`t2/src/config.ts` 的 kaohe inbox 默认值由仓库同级目录 `../Front-end-process-planning-workflow/kaohe-tool/inbox` 改为同仓 `kaohe-tool/inbox`。仍可用环境变量覆盖：
   - 开发（`启动.bat`，8760）：用默认值即可；
   - Docker 交付态：`KAOHE_INBOX_DIR=<仓库>/kaohe-tool/data/inbox`。
3. **文档合并**：原根 `README.md`（前制程业务与日考核工具说明）移动到 `docs/前制程项目说明.md`，内容未改；根 `README.md` 改为本总索引。`CLAUDE.md` 顶部只加了一段仓库范围说明，其余内容未改。
4. **`.gitignore` 合并**：沿用原「业务原稿与大二进制不入库」策略，并补入欠料的运行产物与密钥规则。
5. **分支同步**：`main` 与 `feat/zero-touch-kaohe-loop` 指向同一提交，两条分支都可交付。

## 4. 快速开始

### 4.1 日考核工具（已交付，8082）

```bash
cd kaohe-tool
pip install -r requirements.txt
启动.bat                      # 开发：http://127.0.0.1:8760；源文件放 kaohe-tool/inbox/
```

Docker 交付（内网 8082）：

```bash
cd kaohe-tool
docker compose build          # 外网窗口
docker compose up -d          # 内网
# 源文件放 kaohe-tool/data/inbox/（容器内 /app/inbox），导出在 kaohe-tool/data/output/
# 验收：http://<内网IP>:8082/api/health → {"ok":true}
```

> 服务器按序清单与待回填项见 `docs/superpowers/plans/2026-09-02-docker内网上线-记录.md`。

### 4.2 欠料编排引擎 T2（8790）

```bash
cd t2
npm install
cp .env.example .env          # 填 DSH_* / MES_* 等；.env 不入库
npm start                     # 确认台 http://127.0.0.1:8790
npm run pipeline -- --mock    # 端到端竖切（mock）
npm test
```

常用校验：`npm run verify-runtime`（工作台会话 + 模型路由 + kaohe）、`npm run verify-kaohe`（确认 kaohe 实算 11 行）、`npm run publish-agents`（发布 Skill / Agent 到 dsh-work 管理端）。

### 4.3 外部依赖 dsh-work1（不在本仓）

智能体工作台与 Run / SSE 由 `dsh-work1` 提供（`DSH_WORK_BASE_URL`，默认 `http://127.0.0.1:4190`，PostgreSQL + DSH）。本仓只通过其 HTTP API 对接，不复制其代码。

## 5. 分支与远端

| 项 | 值 |
|---|---|
| 远端 | `git@github.com:GD-SaiKen/missing-materials-for-full-set.git`（HTTPS 同名；旧 `Front-end-process-planning-workflow` 地址 GitHub 仍会重定向） |
| `main` | 主线：欠料全集（含日考核工具） |
| `feat/zero-touch-kaohe-loop` | 服务器交付分支；当前与 `main` 为同一提交 |

## 6. 文档索引

| 文档 | 内容 |
|---|---|
| `docs/前制程项目说明.md` | 前制程业务、数据来源与流转、日考核规则、系统方案（原根 README） |
| `docs/工作流程说明.md` | 前制程计划工作流逐步说明 |
| `docs/使用说明.md` | 日考核工具部署与使用（8082 / 8760） |
| `kaohe-tool/使用说明.txt` | 给录入员的零安装版说明 |
| `docs/落地计划_一周竖切.md` | 欠料 T2 一周竖切 7 条验收、dsh-work / kaohe API 对照、环境变量 |
| `docs/superpowers/plans/2026-09-02-docker内网上线-记录.md` | Docker 8082 上线步骤 0→3、服务器按序清单、改名与合并补记 |
| `docs/superpowers/specs/2026-08-20-qlbg折入订单明细-design.md` | QLBG 欠料折入订单明细的口径设计 |
| `docs/反馈问题清单.md`、`docs/weekly-report-0817-0821.html` | 反馈问题与周报 |
| `t2/docs/parity-daily-runbook.md` | 新旧双轨并行比对（连续 5 个工作日）运行手册 |
| `t2/docs/production-soak-checklist.md`、`t2/docs/lightmes-it-checklist.md`、`t2/docs/dsh-workbench-demo.md` | 生产演练 / IT 对接 / 工作台演示 |
| 根目录 `设计方案_双智能体欠料与排产协同系统.md`、`设计方案_基于角色的智能数据协同与排产管理系统.html`、`方案对比_软件先行与智能体先行.html` | 系统方案与路线选型 |
| 根目录 `纪要_09-03 *.md`（4 份）、`报告_dsh-work双智能体全流程运作.md`、`智能体上岗全景_全流程工作报告.html` | 会议纪要与全流程报告 |

## 7. 入库策略（重要）

**不入库**：`*.xlsx` / `*.docx`（在用的业务原稿，二进制不可 diff）、`*.exe` / `*.zip`（交付产物）、`t2/.env`（含 DSH cookie 与集成 key）、`t2/data/`、`output/`、`kaohe-tool/data/`、`kaohe-tool/output/`、`.workbuddy/`（`memory/` 除外）。

=> 换机器 / 换人接手时，**业务原稿与密钥需线下传递**；仓库里只有代码、文档与原型。
