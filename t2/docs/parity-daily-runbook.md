# 双轨对账日运行手册（旧流程 vs T2 新轨）

## 目的

在同一自然日，**旧轨**（kaohe-tool / 物控习惯）与 **新轨**（T1 取数 + T2 `runPipeline`）产出可对比；连续 **5 个工作日**无红灯且关键字段在容差内，视为可投产智能化编排。

## 角色与时间

| 角色 | 旧轨 | 新轨 |
|------|------|------|
| 物控/录入 | 四源进 kaohe inbox，导出当日总表/11 行 | 不替代；仅作真值参考 |
| 系统/T2 | — | `daily-production` 或 `npm run daily-production` |

建议：旧轨先完成当日聚合，再跑新轨（或并行，对账截止 17:00）。

## 新轨每日命令

```powershell
cd t2
# .env: T2_SOURCE=production T2_MOCK=0，DSH_WORKBENCH_COOKIE 有效
npm run daily-production
```

或分步：

```powershell
npm run ingest-sources
npm run pipeline
npm run export-parity-report
```

产出目录：`output/parity/YYYY-MM-DD/`（见下文）。

## 对账三张表

### 1. 日考核 11 行

| 字段 | 旧轨来源 | 新轨来源 | 容差 |
|------|----------|----------|------|
| 每行 name | kaohe 界面/导出副本 | `parity-report.json` → `kaoheRows[].name` | 名称一致 |
| value | 旧轨实算 | `kaoheRows[].value` | **完全相等**（整数） |
| target | 文件名日期列 | `kaoheRows[].target` | 完全相等 |
| 精机 | 可标蓝待核 | `doubt: true` | 仅标记，数值仍比 |

**不通过**：任一部门 value 差 ≥1，或缺行。

### 2. 齐套摘要

| 指标 | 旧轨 | 新轨 | 容差 |
|------|------|------|------|
| 总工单 | 订单明细行数或物控统计 | `kitSummary.total` | 相等 |
| 已齐套 | 物控口径 | `kitSummary.done` | 相等 |
| 可排 | 物控口径 | `kitSummary.can` | 相等 |
| 待料 | 物控口径 | `kitSummary.wait` | 相等 |
| 待回复/格式异常 | 物控口径 | `kitSummary.fmt` | 相等 |

生产模式以 T1 从产能表+QLBG 实算为准；demo 模式为 v2 快照，仅用于联调。

### 3. 排产

| 产出 | 旧轨 | 新轨 | 容差 |
|------|------|------|------|
| 物控方案 | 当日排产表/Excel | `schedulingDraft` 平衡档叙述 | 工单号集合一致；上线日差 ≤1 工作日 |
| 结构化计划 | MES/Excel 导入列 | `mes-plan/plan-*.csv` | 工单号、数量、建议上线日一致；`wait_*` 不得强行有日期 |

**不通过**：新轨 `gate=red`、或 `mes-plan` 行数与可排工单严重不符（修好后 demo 亦应有行）。

## parity 报告文件

`npm run export-parity-report` 写入：

- `parity-report.json` — 指纹、11 行、齐套摘要、plan 路径、gate、红灯摘要
- `kaohe-11-rows.csv` — 便于与旧轨 Excel 粘贴对比
- `kit-summary.txt` — 一行摘要
- `README.txt` — 当日 checklist

## 5 日 soak 登记

```powershell
npm run record-soak-day -- --pass   # 当日对账通过
npm run record-soak-day -- --fail "原因"  # 未通过
npm run production-soak-status      # 查看连续通过天数
```

数据文件：`t2/data/production-soak.json`。满 **5 个连续工作日 pass** 即满足投产 soak 验收（需现场真实 `production` 数据，非 demo）。

## 红灯处理

新轨 `gate=red` 或 `t1.ingest.failed`：**当日对账记 fail**，不拿 demo 顶替。修复取数/源文件后次日重跑。

## 与定时任务关系

本手册不依赖产品内 cron。Windows 任务计划程序可每日调用：

`powershell -File t2/scripts/daily-production.ps1`

时间由现场自定（计划文档建议如 06:00，非强制）。
