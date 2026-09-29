# Production Soak 验收（5 个工作日）

本项为**现场运维验收**，代码侧已提供登记与状态查询；无法在开发环境代跑真实车间数据。

## 前置

- `T2_SOURCE=production`、`T2_MOCK=0`
- 四源与 kaohe inbox 当日齐全；缺源应红灯，不得改 demo
- 按 [parity-daily-runbook.md](./parity-daily-runbook.md) 完成双轨对账

## 每日

1. `npm run daily-production`（或任务计划程序调 `scripts/daily-production.ps1`）
2. 与旧轨三张表对账
3. 通过：`npm run record-soak-day -- --pass`
4. 未通过：`npm run record-soak-day -- --fail "简述原因"`

## 完成标准

```powershell
npm run production-soak-status
# satisfied: yes 且 current streak >= 5
```

`t2/data/production-soak.json` 保留审计记录；满 5 日连续 PASS 后进入阶段 C（外部定时 + 可选 MES 写回）。
