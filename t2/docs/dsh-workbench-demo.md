# 团队工作空间 · 六步闭环演示

演示员只在 **网页工作台** 点选，不打开终端、不跑 npm。

## 演示空间

- **名称**：欠料回复演示
- **空间 ID**：`ws-77f1afb8-d51a-4378-8154-e879e7426000`
- **工作台入口**：`http://localhost:4174/workspaces/ws-77f1afb8-d51a-4378-8154-e879e7426000`（须用 `localhost`，不要用 `127.0.0.1`）
- **采购员（刘小靖）**：登录后侧栏 **欠料催办** 会出现欠料智能体代开的会话，仅含本人两行欠料表格；在会话内粘贴微信原文或上传截图。`02` 表仍可在共享区给物控留痕，**不再作为采购员必填入口**。

## 为何只有采购员要填表

部分供应商未接入 SRM，承诺在微信聊天里。微信无法对接系统，**唯一人工环节**是把原文粘贴到「回复」列。齐套计数、排产、反写由 T1/T2 与两个智能体自动完成。

## 口播路径（全程工作台）

1. 打开工作台，进入团队空间 **欠料回复演示**。
2. **负责人/管理员** 点击页头 **「发起今日欠料催办」**（铺当日 01/索引、按采购员代开侧栏催办会话；T2 在 Docker 里待命，容器启动不会自动代开）。
3. **共享文件** 打开 `01-数据整理-{日期}.xlsx`：说明数据整理（11 行、齐套摘要、欠料台账）。
4. 刘小靖打开侧栏 **欠料催办** 会话，在消息框粘贴两行装饰片的微信原文（或贴截图），发送。
5. 稍候刷新共享文件：出现 `03-欠料协同`、`04-齐料判断`、`05-排产计划`、`06-反写回执`，`00-流程索引` 更新。未回复的料在 03 中仍为待填。
6. 需要时点开空间里的欠料 / 排产智能体会话，对照 03、05 中的 Agent 原文。

不要在演示现场执行 `npm run pipeline` 或 `npm run watch-buyer-replies`。

## 六步留痕文件（同日同名则新版本）

| 序号 | 步骤 | 文件名 | 谁操作 |
|------|------|--------|--------|
| 00 | 索引 | `00-流程索引-{日期}.md` | 自动 |
| 01 | 数据整理 | `01-数据整理-{日期}.xlsx` | 自动（口播打开） |
| 02 | 采购回复 | `02-欠料回复-{日期}.xlsx` | 物控留痕（可选）；**采购员在会话内回复** |
| 03 | 欠料协同 | `03-欠料协同-{日期}.xlsx` | 自动 |
| 04 | 齐料判断 | `04-齐料判断-{日期}.xlsx` | 自动 |
| 05 | 排产计划 | `05-排产计划-{日期}.xlsx` | 自动 |
| 06 | 反写 | `06-反写回执-{日期}.xlsx` | 自动 |

本地副本（运维排障用，演示不打开）：`t2/data/flow-artifacts/{日期}/`。

## 验收（工作台可见）

- 点 **发起今日欠料催办** 后，共享区有 **01、02、00-流程索引**；刘小靖侧栏出现催办会话。
- 刘小靖在催办会话发送回复后，空间出现 03–06（不必填满全员 02）。
- 刷新后出现 **03～06**；未填行保持空，后续采购员再传新版本会再跑一轮。
- 06 的 writeStatus 在未开 MES 写开关时为 `pending_mes_api`；口播不得说已写入 MES。

## 「发起今日欠料催办」在哪、找不到怎么办

- **不在** T2 容器页面（`http://localhost:8790` 只有 API）、**不在** 左侧「欠料催办」会话列表里（那是采购员回复入口，不是发车按钮）。
- **在** 团队空间 **详情页**（`http://localhost:4174/workspaces/ws-…`）两处之一：
  1. 顶部页签行右侧（与「空间信息」并列）
  2. 切到 **「共享文件」** 页签后，标题右侧（与「上传文件」并列）——窄屏或侧栏占满时优先看这里
- **谁能看见**：服务端确认的空间 **负责人 / 管理员**（`member`、只读成员、采购员看不到）。刘小靖若兼负责人，应能看见；同一人可先点发车，再在侧栏催办里回复。
- **改了代码仍没有按钮**：按钮打在 **dsh-work workbench 静态镜像**里，T2 重建不会出现按钮。两套 compose 都要在改代码后 `--build`：

```bash
# 欠料引擎（API 待命，不含按钮 UI）
cd t2
docker compose up -d --build

# 工作台按钮 + 代理发车（必做）
cd ../dsh-work1
docker compose up -d --build workbench server
```

`dsh-work1/.env` 需配置 `T2_INTEGRATION_KEY`（与 `t2/.env` 相同）、`T2_START_DAY_URL=http://host.docker.internal:8790/api/shortage/start-day`（server 跑在容器内时勿用 `127.0.0.1:8790`）。

浏览器强刷（Ctrl+F5）。若仍无，打开开发者工具看 `GET .../workspaces/{id}/members` 里 `currentUserRole` 是否为 `owner` 或 `admin`。

## 演示前准备（运维，不口播）

后台须同时运行 **dsh-work1**（迁移含 `0039`）与 **T2 Docker 待命**：

```bash
cd t2
docker compose up -d --build

cd ../dsh-work1
docker compose up -d --build workbench server
```

`T2_STANDBY=1`（compose 默认）：容器只提供 HTTP，**不**在启动时铺表/代开会话。

`t2/.env` 与 dsh-work `.env` 至少配置：

- `DSH_WORKSPACE_ID`
- `T2_INTEGRATION_KEY`（双方一致）
- `T2_BUYER_OUTREACH=刘小靖:<workbenchUserId>`
- `DSH_SHORTAGE_AGENT_MEMBER_ID`
- dsh-work 侧 `T2_START_DAY_URL`（dsh-work 在 Docker 内时设为 `http://host.docker.internal:8790/api/shortage/start-day`）
- T2 Docker 须加入 `dsh-work_default` 网络，`DSH_WORK_BASE_URL=http://dsh-work-server:4190`（compose 已写死；勿用 `host.docker.internal`，Alpine Node fetch 会 `bad port`）

会话回复仍经 dsh-work 转发触发 03–06；物控侧 02 轮询在 T2 内继续运行。

智能体只需预先发布并加入该团队空间，演示当天不再发布。
