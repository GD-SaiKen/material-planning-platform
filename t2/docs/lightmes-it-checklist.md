# LightMES 开放 API · IT 对接清单

OpenAPI：`https://a.lightmes.cn/lightmesapi/v3/api-docs/开放接口`  
文档壳：`https://a.lightmes.cn/lightmesapi/doc.html`

## 必读（否则 T1 无法读/写）

| 项 | 环境变量 | 说明 |
|----|----------|------|
| 基址 | `MES_API_BASE_URL` | 默认 `https://a.lightmes.cn/lightmesapi` |
| 鉴权 | `MES_AUTH_HEADER_NAME` + `MES_AUTH_HEADER_VALUE` 或 `MES_API_KEY` / `MES_API_TOKEN` | Swagger **未声明** securitySchemes，以 IT 网关文档为准 |
| 团队 | `MES_TID` | 多数 DTO 必填 |
| 读当班完工 | （程序内）`POST .../selectWorkorderTaskActionStatistics` | 按 `workcenterName` + `goodQty` 汇总，规则对齐 `mes.py` |
| 写排产 | `MES_WRITE_ENABLED=1` + `MES_IMPORT_LINE_TASKS_ALLOWED=1` | `POST .../importProductionLineTasks` |
| 线体名 | `MES_LINE_DEPARTMENT_SP` / `BC` / `LP` | 映射科学排产计划 `line` → `departmentName` |

## 验证

```bash
cd t2
npm run check-lightmes-config
```

拿到 API Key 后填入 `t2/.env`，再跑 `npm run ingest-sources`（需 `T2_SOURCE=production`）。

## Agent 边界

DSH Agent **不**调用 LightMES；仅 T1/T2 进程持 Key。工作台 Agent 只 `read` 预置 md 分片。
