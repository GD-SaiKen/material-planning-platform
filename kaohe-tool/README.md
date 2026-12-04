# kaohe-tool-excel · 物控计划平台 2.1

把「四份源表 → 次日中宇产能表」做成一个**网页版小工具**，并在 2.x 扩展为多页面的物控计划平台：
每日产能更新、月计划回填、前车间欠料分析、采购欠料回复、日欠料看板。

不打包 exe，不联网，数据全部留在本机/内网。

> 当前版本 **2.1.2**：模块注册表 + 五个独立页面 + 五套引擎子进程接入 + 运行锁/运行记录；
> 2.1.1 加日考核日格黄/红底纹与公式缓存回填，2.1.2 加上传审计与「追平断档」。
>
> **2026-11-30 2.1.2（生产机同日第二次回传并入）**：
> - **上传审计**：每次成功上传往 `data/uploads.jsonl` 追一条元数据
>   （时间/文件名/大小/sha256/目录/客户端），保留最近 1000 条；`GET /api/uploads?limit=` 可查，
>   上传响带 `sha256`。只记元数据、不记工作簿内容；审计写失败不阻断上传。
>   **不追溯** 2.1.2 之前的历史上传。
> - **追平断档**（页面「生成参数」，默认勾选）：`runner._catchup_days()` 按「底稿文件名日期 − 1」
>   推出最后写入日，从次日逐日补到「昨天」；每天用前一天的产物当底稿、`--day` 指定列日期、
>   产物名 = 该列日期 + 1，所以 11-27/28/29 三列依次产出 `20261128/29/30`。
>   每天强制重写；累计超时只返回已完成的天数，提示再点一次。
> - **源表超前告警**：引擎比较源表最大日期与本次考核日，源表更新时告警
>   「源表已到 X，但本次只写到 Y；底稿可能落后，请先补底稿或勾选“追平断档”」。
> - 服务层改动只在 `server/{api,http,modules,runner,runs,config}.py`；11 行算法一行未动。
>   测试 173 → 182（`tests/test_catchup_212.py` 8 项、`tests/test_uploads_212.py` 2 项）。
>
> **2026-11-30 2.1.1（生产机应急回传并入）**：
> - 日考核日格按「当日值 ≥ D 列每日目标套数」上黄 `FFFF00` / 红 `FF0000`；
>   保存前只补「有数值且无实心底色」的格（小计/合计不着色，手工调过的颜色不覆盖）。
> - `wb.save()` 之后用纯 Python 求值把「日考核」公式缓存写回 xlsx
>   （`_FormulaParser` / `_FormulaEvaluator` / `inject_formula_caches`），公式本身保留；
>   不重算的查看器（手机预览、WPS、第三方导入）不再看到历史列整片空白。
>   **只回填「日考核」**，「订单明细」BC/BD 拼接列仍由 Excel 打开时重算。
> - 求值器只支持 `单元格引用 / + - * / & / 括号 / SUM(区域)`；出现其它函数时该格静默不写缓存
>   （失败只告警，不影响出数）。测试 168 → 173（`tests/test_daily_211.py`）。
>
> **2026-11-26 口径对齐（本次）**：
> - 日考核引擎升级到 D 盘 **1.3.0（2026-11-25 口径）**——M 列直写月累计产出、
>   S 列直写 MES「入库汇总」当月累计、Z 列配套套数按 `累计 − M合计`（注塑涂再减涂装套数）
>   重写；`parse_blocks` 记录合计/小计行号；MES 脏日期过滤。**保留 2026-11-10 接列热修**
>   （最后一个累计日 → 下一个 ERP 导入日、跨周块按日期找列），没有退回周末列整屏 0 的旧逻辑。
> - 采购欠料回复引擎升级到 D 盘 **2026-11-25 口径**：预计产量扣 MES 累计投产、涂装/印刷回复
>   写 AY/AZ + BA 明细（齐套=是 一律 OK）、不欠料工单附表扣减后衔接、外购件待检格内标注、
>   已完成投料单剔除。新增 4 个可选输入槽位，缺文件时保持底稿原值。
> - 新增「**日欠料看板**」页：内嵌单文件看板 + 一键同步。同步引擎现场抽取看板自带的
>   `parseWorkbook`，在 Node 里离线跑出与浏览器导入完全相同的 D/S，再注回 HTML；
>   容器镜像已带 `nodejs`，Windows 本机需装 Node（或用看板页自带的「导入」按钮）。
>
> 三个新模块已用 2026-11-09 的真实样本跑过一轮回归（输入、命令与关键数字见
> [`../docs/superpowers/plans/2026-11-09-2.0.1回归记录.md`](../docs/superpowers/plans/2026-11-09-2.0.1回归记录.md)）；首次上线仍建议按交付包里的
> 《人工核验清单》逐页复核，发现差异回传「输入文件 + 产物 + 差异格子」。
>
> 「每日欠回复」页面已于 2026-11-09 下线：它与「采购欠料回复」共用同一份采购台账、由同一个人
> 在同一步操作，现场反馈重复；下线前的回归值仍保留在 2.0.1 回归记录第 4 节。

---

## 它做什么

输入四份 Excel：

| 源文件 | 用途 |
|---|---|
| `中宇产能表YYYYMMDD.xlsx` | 底稿，新一天接在最后一个**累计日**之后的下一个 ERP 导入日 |
| `QLBG按人员RENA - 欠料.xlsx` | 欠料，按工单号覆盖订单明细的 32 个欠料列 |
| `齐套涂印V2 - 邮件.xlsx` | 涂装 / 印刷齐套数（按转料日期） |
| `MES.xlsx` | 投产明细，按 生产日期 × 车间 汇总当班完工（按表头识别，文件名随意） |

输出：`中宇产能表(次日).xlsx`，含新一天的齐料列、涂印、SP/BC/LP 产出、达成率与落后数。

核心逻辑（`app/build_capacity.py`）做的 8 件事：

1. 定位底稿里最后一个有**累计值**的齐料日，再按排班取下一个 ERP 导入日（双休跳周六周日、单休跳周日）
2. 欠料**双向同步**：匹配到的工单逐格覆盖，欠料表里没有的工单必须清空（否则残留欠料永远算不成齐套）
3. 订单明细同步：客户交期/上线日期/预计产量更新、新单追加（只加上线日期 ≥ 考核日的真新单）、组装投产标记、涂装/印刷入库日期回填
4. 齐料：窗口 = 新列日期 + 1 天（考核日）+ 提前期（精机 5 天，其余 10 天），欠料列全空才计
5. 涂印：按转料日期汇总
6. 产出：MES 生产日期 × 工作中心（SP/BC/LP）汇总当班完工
7. 写回：新增一列，累计列同步右移，重写订单完成率 / 配套套数
8. 调 Excel COM `CalculateFullRebuild()` 重算（openpyxl 保存会丢公式缓存值）

### 月累计 / 入库汇总 / 配套套数（2026-11-25 口径）

- **M 列（月累计产出）**：组装三车间 SP / BC / LP 直写 MES「投产」当月「当班完工」累计；
  涂装 / 印刷直写 齐套涂印V2 当月累计；不再依赖旧的 `=+L+上一块M` 公式链。
- **S 列（入库汇总）**：组装三车间 = MES「入库汇总」透视表当月累计；透视表滞后时在结果里提示
  「透视最后日期」，不硬凑。
- **Z 列（配套套数）**：一般 7 行 `Z = 最新累计 − $M$合计行`；
  注塑（涂装）特殊：`Z = 最新累计 − $M$合计行 − $Z$涂装行`（显式两步扣减）。
- 另有 `--refresh` 刷新模式：不新增日期列，只按上述口径修正各块 Z 公式、直写最后一块 M / S，
  默认输出 `<底稿>-刷新.xlsx`。平台页面暂未暴露该开关，可用
  `python app/main.py --cli --refresh --inbox <目录>` 单独跑。

### 周末列口径（2026-11-09 定稿）

- **涂装 / 印刷 / SP / BC / LP 组装**：周六周日也有报表数据
  （齐套涂印V2 按转料日期、产出按 MES 生产日期），周末列**照常写入**；
- **齐料部门**（注塑 / 五金 / 精机 / 外采等）：双休=周六周日不计、单休=周日不计，
  周末列**整行留空**，累计 / 落后 N 维持上一个导入日的值，
  周一列由累计差覆盖周末的量；
- 实现位置：`app/build_capacity.py` 主循环的 `weekend_blank` 判断 +
  `write_import_stats` 遇空 `cum` 跳过（27–29 列维持上一导入日口径）；
- 周末当天源表可能只有部分车间数据（例如 11-07 只有 SP/BC 没有 LP），缺失的照旧留空，不是错误。

### 产物命名

产物文件名 = **底稿文件名日期 + 1 天**（`app/server/sources.py::guess_out_name`，引擎默认命名一致）。
正常每天出表时它就等于「出表当天」，例如 11-08 的底稿 → `中宇产能表20261109.xlsx`。
写入的数据列 = 底稿里最后一个有**累计值**的齐料日之后的下一个 ERP 导入日
（自动跳过周末列；跨周时在新周块里按日期定位；周一格按排班口径覆盖周末量）。
产物只落 `data/output`，**不回写 `data/inbox`**。

## 目录结构

```
源码/
  app/
    main.py                 入口：--cli 透传给引擎，否则启动网页服务
    build_capacity.py       核心核算逻辑（纯命令行，可单独跑；2026-11-25 口径 + 接列热修）
    engines/                2.x 模块引擎（子进程，统一 --file / --opt / --result-json 契约）
      reply/                采购欠料回复（vendor/update_qlbg_reply.py，2026-11-25）
      kanban/               日欠料看板（template.html + vendor/sync_dashboard.py + parse_offline.js）
      shortage/             前车间欠料分析
      month_plan/           月计划回填
      _lib/                 参数 / 结果 / vendor 胶水
    server/                 服务层（单向依赖，见 docs/架构说明.md）
      config.py             路径 / 版本 / 常量 / config.json
      sources.py            工作目录扫描、源文件识别、产物命名
      modules.py            模块注册表：槽位、参数、引擎、输出目录
      runner.py             子进程调用引擎（编码、超时、路径校验）
      adapters.py           daily 引擎中文 JSON -> 前端视图模型
      module_views/         四个业务模块的统一视图适配
      api.py                接口用例（参数校验、响应组装）
      http.py               HTTP 协议、路由、静态资源、安全头、看板内嵌页
      paths.py              路径越界校验
    web/                    前端（无构建、无框架、ES5）
      index.html
      assets/css/           base.css（结构）+ redesign.css（皮肤）+ app.css（工具）
      assets/js/            core.js / api.js / ui.js / app.js / module-page.js
      assets/js/views/      daily / reply / shortage / month_plan / kanban / sources / runs
  data/                     运行后自动创建：inbox 源表、output 产物、config.json、
                            runs.jsonl 运行记录、uploads.jsonl 上传审计（2.1.2 起）
  requirements.txt          唯一依赖 openpyxl
  启动.bat                  双击启动网页服务
  Dockerfile                网页版镜像（Debian + Python 3 + openpyxl + nodejs）
  compose.yaml              8082 -> 8760，./data 挂载
  compose.offline.yaml      目标机不重新构建、只加载镜像时用
  tests/                    单元测试（182 项，stdlib unittest）
  scripts/                  日常排障与数据修正脚本
  docs/
    架构说明.md              分层、接口、视图模型、设计系统、兼容性
    使用说明.txt
```

`data/`（含 `config.json`、`runs.jsonl`、`uploads.jsonl`）在项目根目录（不再藏在 `app/` 下），已加入 `.gitignore`。

## 运行（网页版）

```bash
python -m pip install -r requirements.txt
python app/main.py
# 浏览器打开 http://127.0.0.1:8760/
```

Windows 上也可以直接双击 `启动.bat`（等价于 `python app\main.py`）。

把四份源表放进 `data/inbox/`（或在网页上逐个上传），点「扫描」→「开始生成」→「下载产能表」。
产物写到 `data/output/`。

### 常用启动参数

```bash
python app/main.py --no-browser                # 不自动弹浏览器
python app/main.py --port 8082                # 指定端口（默认 8760，占用时自动顺延）
python app/main.py --host 0.0.0.0 --port 8082 --no-browser
                                               # 内网访问：http://<本机IP>:8082/
```

- 默认只监听 `127.0.0.1`，其他电脑访问不到。
- `--host 0.0.0.0` 会暴露到内网，**没有登录**，只适合可信内网；Windows 防火墙需放行对应端口。
- 显式指定 `--port` 时不会再顺延，端口被占用会直接报错。

### 关于 Excel

生成过程会调 Excel COM 做 `CalculateFullRebuild()`，所以**运行服务的那台 Windows 机器**需要安装 Excel。
如果部署在没有 Excel 的内网服务器：在界面上取消勾选「调用 Excel 重算」即可出表，
之后用 Excel 打开会自动重算（openpyxl 保存后公式缓存值为空是已知行为）。

## Docker 部署（内网服务器）

目标机装有 Docker（Linux x86_64）时，推荐这种方式：一次构建，长期运行，IP + 端口访问。

```bash
cd 源码
docker compose up -d --build
docker compose logs -f        # 看到“监听地址：0.0.0.0:8760”即可
```

浏览器访问 `http://<服务器IP>:8082/`。

- 宿主机 `./data` 挂到容器 `/app/data`：源表放 `data/inbox`，产物在 `data/output`，重建容器不丢。
- 端口用环境变量覆盖，不改文件：`KAOHE_PORT=8084 docker compose up -d`（默认 8082）。
- 目标机已有同名栈时用独立项目名，避免再起一个容器抢端口：
  `KAOHE_PORT=8084 docker compose -p kaohe up -d --build`。
- 访问日志每条请求一行（带客户端 IP），`compose.yaml` 已配 `json-file` 轮转
  （`max-size: 50m`、`max-file: 5`），不会无限增长；宿主机自己维护的 compose 也要补同样两行。
- 容器是 Linux，不能调 Excel COM：界面会自动取消「调用 Excel 重算」并隐藏「打开文件夹」，
  出表后公式缓存为空，用 Excel 打开会自动重算。
- 没有登录，只适合可信内网；不要把端口直接暴露到公网。
- 离线镜像、更新、排障见 [`docs/部署说明-Docker.md`](docs/部署说明-Docker.md)。

## 测试

在 `kaohe-tool/` 目录下执行（`tests/` 没有 `__init__.py`，必须在项目根跑）：

```bash
cd kaohe-tool
python -m unittest discover -s tests -v
```

覆盖：启动参数、源文件识别与排序、产物日期推断、引擎 JSON → 视图模型、HTTP 路由与路径越界、
上传/下载限制、访问日志（带客户端 IP、不落查询串）、周末列口径的排班映射与导入日覆盖、
断线重连（健康检查超时 + 退避 + 心跳）、前端无内联脚本/样式（CSP）、设计色板对比度（全部 ≥ 4.5:1）。

## 架构

```
浏览器  →  server/http.py  →  server/api.py  →  server/adapters.py
                                             →  server/runner.py  →  build_capacity.py（子进程）
                                             →  server/sources.py
```

- `http` 只搬字节；`api` 做用例；`adapters` 是唯一字段翻译层；`runner` 负责子进程边界。
- 引擎不依赖服务层，仍可 `python app/build_capacity.py --inbox ...` 单独跑。
- 输入路径限制在 `data/inbox`，下载限制在 `data/output`；静态资源防目录穿越。
- 详见 [`docs/架构说明.md`](docs/架构说明.md)。

## 界面与设计约束

界面按 **white-blue** 设计语言：白色侧栏 + 中性蓝 `#3B6FE0`、`#F7F8FA` 页面底、白卡片、
4px 圆角、Lucide sprite 图标。色板与对比度实测写在 `docs/架构说明.md` 与 `tests/test_contrast.py`。

前端刻意保持：

- **无运行时构建**：纯 HTML/CSS/ES5 + XHR，由本机服务静态托管；IE11 回退样式由 `scripts/generate_ie11_css.py` 可重复生成
- **无外网**：不加载 Google Fonts / CDN，字体全部系统栈
- **图标统一**：Lucide sprite，全站零 emoji、不引第二套图标库；同时写 `href` / `xlink:href`
- **无内联脚本/样式**：配合 CSP `script-src 'self'`
- **浏览器**：Chrome / Edge / Safari；IE11 支持主平台的扫描、上传、生成、运行记录与下载
- **看板边界**：交互式日欠料看板使用现代 JavaScript 和浏览器端大文件解析，IE11 明确降级并提示改用 Edge / Chrome
- **移动端**：≤760px 侧栏变抽屉、表格横向滚动、按钮触控 ≥44px

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 版本与在线状态 |
| GET | `/api/modules` | 模块清单（槽位、参数、是否已装引擎） |
| GET | `/api/state?module=` | 某模块的数据源状态；缺 `module` 时是 daily 旧结构 |
| GET | `/api/sources` | 工作目录里的文件 + 被哪些模块使用 |
| GET | `/api/scan?dir=` | 扫描（可切换工作目录，记入 config.json） |
| POST | `/api/upload?name=&dir=` | 上传单个 xlsx（同目录覆盖）；响应带 `sha256`，并落 `data/uploads.jsonl` |
| GET | `/api/uploads?limit=` | 最近的上传记录（元数据，默认 100、上限 500） |
| POST | `/api/run` | 运行；body `{module?, files, options}`，缺 module 走 daily |
| POST | `/api/preview` | 试算；当前三个模块都未开放，返回 501 |
| GET | `/api/runs?module=&limit=` | 运行记录（JSONL，保留 500 条） |
| GET | `/api/download?module=&name=` | 下载该模块产物（限制在对应输出目录） |
| GET | `/api/open?module=&name=` | 打开产物目录（仅 Windows） |
| GET | `/api/checkmes?path=` | 按表头判断是否 MES 投产表 |
| GET | `/kanban/board` | 内嵌看板页：发同步后的 `output/kanban/QLBG看板.html`，没有产物时发随程序带的模板（放宽 CSP、允许同源 iframe） |

## 使用注意

- 产物写到 `data/output`，**不要落回 `data/inbox`**，否则第二天「扫描」会把产物当底稿再往后推一天
- 需要运行服务的机器装有 Excel；没有也能出表，但 Excel 打开时才会重算累计公式
- 表头日期必须等于数据日期。11 月曾出现整块晚一天（F=11-03 列装的是 11-02 的数据、累计列也偏一天），
  修正脚本见 `scripts/rebuild_nov_block.py`，它会断言 `累计[n-1] + 当日 = 累计[n]` 连续
- 脚本按「累计列表头日期」定位累计列，表头与日列不一致时会写错列——动表头前先跑一遍校验

## scripts/ 说明

| 脚本 | 用途 |
|---|---|
| `mes_daily.py` | 按 生产日期 × 车间 汇总 MES 投产，核对产出块 |
| `mes_check.py` | 快速查看 MES 投产的日期范围与分布式样 |
| `fill_sheet2.py` | 把组装产出套数填进「入库日期 × SP/BC/LP」矩阵模板 |
| `append_mes_detail.py` | 用 openpyxl 追加明细（**注意**：会丢空串、有破坏透视缓存风险） |
| `inject_mes_rows.py` | 直接改 sheet XML 追加明细，保留透视表/表对象/样式，推荐用这个 |
| `rebuild_nov_block.py` | 修正「表头比数据晚一天」的日列与累计列 |
| `shift_nov_block.py` | 仅平移日列（早期版本，留作对照） |
