# 物控计划平台（前制程 · 计划 · 齐套 · 欠料）

> **版本 2.1.3**（2026-12-05）｜GitHub：`GD-SaiKen/material-planning-platform`（私有）
> 仓库 2026-11-30 由 `missing-materials-for-full-set` 更名，更早名为 `Front-end-process-planning-workflow`。
> 本文按 2.1.2 的代码实况重写；2026-07 的业务调研、8 月的 1.x 实现说明只作历史，见 `docs/superpowers/`。
> **2.1.1 是生产机 2026-11-30 的应急回传并入**：只修两件事——日考核日格黄/红底纹、保存后回填公式缓存
> （历史列不再依赖 Excel 重算）。11 行算法、接口契约与页面均未变；证据见
> [`docs/superpowers/plans/2026-11-30-物控计划平台2.1.1并入记录.md`](docs/superpowers/plans/2026-11-30-物控计划平台2.1.1并入记录.md)。
> **2.1.2 是同一天的第二次回传并入**：上传审计（`data/uploads.jsonl` + `GET /api/uploads`）与
> 「追平断档」（底稿落后时逐日补到昨天，产物 `中宇产能表<列日期+1>`）；11 行算法仍未动。
> 证据见 [`docs/superpowers/plans/2026-11-30-物控计划平台2.1.2并入记录.md`](docs/superpowers/plans/2026-11-30-物控计划平台2.1.2并入记录.md)。
> **2.1.3 修复生成期间切换页面后进度与结果丢失**：运行会话跨页面保留，返回页面后恢复生成状态、结果或错误；主平台继续兼容 IE11。

中宇 / 赛肯户外前制程（注塑 / 五金 / 精机 / 涂装 / 印刷 / 外采）的排产与齐套跟踪工作区。
平台把 ERP 欠料、MES 产出、涂印齐套等源表汇总成次日的《中宇产能表》，
并把「月计划回填 / 前车间欠料分析 / 采购欠料回复 / 日欠料看板」拆成独立页面。

交付形态是**内网 Docker 网页工具**：`http://<内网IP>:8082`，无登录、不联网，
源表与产物只落在 `kaohe-tool/data/`。

---

## 1. 五个业务页面

| 页面 | 路由 | 输入 | 产物 |
|---|---|---|---|
| 每日产能更新 | `#/daily` | 中宇产能表 + QLBG 欠料 + 齐套涂印V2 + MES 投产 | `中宇产能表YYYYMMDD.xlsx`（底稿日期 + 1 天；勾「追平断档」时补到当天）→ `data/output/` |
| 月计划回填 | `#/month-plan` | MES + LP 月计划 + BC 月计划 | `LP/BC …_更新.xlsx` → `data/output/month-plan/` |
| 前车间欠料分析 | `#/shortage` | `注塑件欠料跟进YYYYMMDD.xlsx` | `欠料分析_涂装与组装分开_YYYYMMDD.xlsx` → `data/output/shortage/` |
| 采购欠料回复 | `#/reply` | 采购欠料日回复 + QLBG 底稿（另 4 份可选） | `QLBG按人员RENA - 欠料YYYYMMDD.xlsx` → `data/output/reply/` |
| 日欠料看板 | `#/kanban` | 最新 QLBG 欠料表 | `QLBG看板.html` → `data/output/kanban/`，内嵌在 `/kanban/board` |

侧栏另有 **数据源**（`#/sources`，一个 inbox 按模块筛选/上传）与 **运行记录**（`#/runs`，JSONL，保留 500 条）。

- 页面之间只共享文件入口和运行框架，**不共享业务判定**；日考核 11 行算法未被 2.x 改动。
- 「每日欠回复」页已于 2026-11-09 下线，与「采购欠料回复」重复（设计记录见
  `docs/superpowers/specs/2026-11-07-物控计划平台-design.md` §4.5）。

## 2. 快速开始

### 2.1 Docker（交付路径）

```bash
cd kaohe-tool
docker compose up -d --build      # 宿主机 8082 -> 容器 8760
docker compose logs -f            # 看到“监听地址：0.0.0.0:8760”即可
```

- 浏览器访问 `http://<服务器IP>:8082/`；换端口用 `KAOHE_PORT=8084 docker compose up -d`。
- `./data` 挂到容器 `/app/data`：`inbox/` 源表、`output/` 产物、`runs.jsonl` 运行记录、`config.json` 上次目录。
- 容器没有 Excel；2.1.1 起由引擎在 `wb.save()` 之后回填「日考核」公式缓存，手机预览 / WPS / 第三方导入
  这类「不重算」的查看器也能看到历史值。**只剩「订单明细」BC/BD 拼接列仍需 Excel 打开时重算**。
- 离线镜像、Nginx、日志轮转、排障见 [`kaohe-tool/docs/部署说明-Docker.md`](kaohe-tool/docs/部署说明-Docker.md)。

### 2.2 本机开发

```bash
cd kaohe-tool
python -m pip install -r requirements.txt
python app/main.py                 # http://127.0.0.1:8760/
```

Windows 也可双击 `启动.bat`；`--host 0.0.0.0 --port 8082 --no-browser` 可临时给内网同事访问。

### 2.3 测试

```bash
cd kaohe-tool
python -m unittest discover -s tests -v      # 190 项
```

覆盖：源文件识别与排序、产物日期推断、周末列口径、引擎 JSON 契约、模块注册与视图、
HTTP 路由 / 路径越界 / 上传下载限制 / 访问日志、CSP 与无内联、色板对比度、Docker 部署约束。

## 3. 目录

```
kaohe-tool/
  app/
    main.py                入口：--cli 透传给引擎，否则起网页服务
    build_capacity.py      日考核核心（纯命令行，可单独跑）
    engines/               month_plan / shortage / reply / kanban（子进程，统一 --result-json 契约）
    server/                http / api / modules / runner / adapters / module_views / sources / paths / config
    web/                   无构建 ES5 前端：index.html + assets/{css,js}
  data/                    inbox / output / state / runs.jsonl / config.json（gitignore）
  docs/                    架构说明、部署说明、使用说明
  tests/                   单元测试（190）
  Dockerfile / compose.yaml / compose.offline.yaml
```

根目录的 `*.xlsx` / `*.docx` 是业务原稿（已 gitignore），不要放进容器；容器只认 `kaohe-tool/data/inbox/`。

## 4. 关键口径（摘要）

- **日考核 11 行**：SP / BC / LP / 涂装 / 印刷写当日；注塑三拆（注塑 / 注塑涂 / 注塑组）与五金 / 精机 / 外采写累计 + 当日差。
- **周末列**（2026-11-09）：涂装 / 印刷 / SP / BC / LP 照常写；齐料部门双休跳周六周日、单休跳周日，整行留空。
- **月累计 / 入库 / 配套套数**（2026-11-25）：M 列直写月累计产出、S 列直写 MES 入库汇总、
  Z 列按 `累计 − M合计`（注塑涂再减涂装）重算；保留 2026-11-10 接列热修。
- **采购回复**（2026-11-25）：预计产量扣 MES 累计投产、涂印回复写 AY/AZ+BA、不欠料工单衔接、
  待检格内标注、已完成投料单剔除。
- **精机当日格可能标蓝**：QLBG 的精机欠料上游滞后时，工具按可用数据算出的日产量偏低，
  蓝色表示「请人工核对」，不要当算法错误修。
- **日格底纹 + 公式缓存**（2026-11-30，2.1.1）：当日值 ≥ D 列每日目标套数 = 黄 `FFFF00`、
  < 目标 = 红 `FF0000`，小计/合计不着色、手工调过的颜色不覆盖；保存后用纯 Python 求值把
  「日考核」公式缓存写回 xlsx（公式保留），只支持 `单元格引用 / + - * / & / 括号 / SUM(区域)`。
- **追平断档 + 上传审计**（2026-11-30，2.1.2）：底稿落后时逐日补写（每天用前一天产物当底稿、
  产物名 = 该列日期 + 1，默认勾选）；源表比考核日新时引擎告警。每次成功上传记一条
  `data/uploads.jsonl`（时间/文件名/大小/sha256/目录/客户端），`GET /api/uploads` 可查。
- **自动开新周块仍未恢复**：跨周前需人工把新周块开好，否则引擎会报「日考核里没有 X 这一列」。

逐条细节见 [`kaohe-tool/README.md`](kaohe-tool/README.md) 与
[`kaohe-tool/docs/架构说明.md`](kaohe-tool/docs/架构说明.md)。

## 5. 文档索引

| 文档 | 用途 |
|---|---|
| [`kaohe-tool/README.md`](kaohe-tool/README.md) | 工具级说明：页面、口径、接口、脚本 |
| [`kaohe-tool/docs/架构说明.md`](kaohe-tool/docs/架构说明.md) | 分层、接口、视图模型、设计系统、测试 |
| [`kaohe-tool/docs/部署说明-Docker.md`](kaohe-tool/docs/部署说明-Docker.md) | 8082 部署、离线镜像、Nginx、排障 |
| [`kaohe-tool/docs/使用说明.txt`](kaohe-tool/docs/使用说明.txt) | 录入员操作说明 |
| [`docs/使用说明.md`](docs/使用说明.md) | 平台使用说明（按页面） |
| [`docs/superpowers/specs/`](docs/superpowers/specs/) | 2.0 / 2.0.3 / 2.1 设计与回归记录 |
| [`docs/superpowers/plans/`](docs/superpowers/plans/) | 实施与交付记录（含 2.1.0 上线计划） |
| [`docs/工作流程说明.md`](docs/工作流程说明.md) | 2026-07 业务调研基线（历史） |

## 6. 仓库与分支

- 远程：`git@github.com:GD-SaiKen/material-planning-platform.git`（SSH；本机在 `~/.ssh/config`
  里用别名 `github.com-missing-materials`，配 `front_end_process_planning_deploy` 部署密钥）。
- 分支现状（2026-11-30 收敛为单分支）：

| 分支（远端 head） | 头提交 | 说明 |
|---|---|---|
| `main`（唯一分支，也是 GitHub 默认分支） | 最新 | 2.1.2 交付线。2026-11-30 的 `1dda511` 是合并提交：一侧是 `36fbc1d`（欠料全集），另一侧是 2.0/2.1.x 平台线；工作树取平台线（`-s ours`），旧项目的 `demo/`、`agents/`、`skills/`、`_旧系统归档/` 等不进交付树，但仍在历史里可查 |
| ~~`feat/kaohe-platform-2.1`~~ | 已并入 `main` | 2.0/2.1.0/2.1.1/2.1.2 的平台线，2026-11-30 删除（本地 + 远端） |
| ~~`feat/zero-touch-kaohe-loop`~~ | 已并入 `main` | 停在 `36fbc1d` 的旧线，同日删除 |

- 本地另有归档 tag `archive/codex-kaohe-release-safety`（8 月「出口安全」改造的 11 个未推送提交，
  `700a1ba`），分支与 worktree 已删，需要时 `git switch -c <临时分支> archive/codex-kaohe-release-safety` 取回。

- 不提交 `*.xlsx` / `*.docx` / `kaohe-tool/data/`（均在 `.gitignore`）。

## 7. 已知边界

- 无登录是既定决策：靠内网 + 端口隔离，不要把 8082 暴露到公网。
- 生成是同步请求（日考核 1–3 分钟），同一时刻只允许一个引擎运行；并发请求返回 409。
- 月计划走 XML 直改，容器内公式缓存为空；页面会提示用 Excel/WPS 打开重算。
- 前车间欠料分析只读 `注塑件欠料跟进`，与日考核的 A/B 口径不同（料号级取最大值，不累加）。
