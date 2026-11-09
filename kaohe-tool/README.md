# kaohe-tool-excel · 物控计划平台 2.0

把「四份源表 → 次日中宇产能表」做成一个**网页版小工具**，并在 2.0 扩展为多页面的物控计划平台：
每日产能更新、月计划回填、前车间欠料分析、采购欠料回复、每日欠回复。

不打包 exe，不联网，数据全部留在本机/内网。

> 运行环境：Python 3.8+，唯一依赖 `openpyxl`。
> 当前版本 **2.0.0**：模块注册表 + 四个独立页面 + 四套引擎子进程接入 + 运行锁/运行记录。
> 交付形态：**源码 + 浏览器**；也可以构建成 Docker 镜像，部署到内网服务器用 IP + 端口访问。
>
> 2.0 的页面与接口已完成；**四个新模块的业务数字回归尚未做**（缺真实输入表），
> 首次拿到样本时必须先按 `docs/superpowers/plans/2026-11-07-物控计划平台实施计划.md`
> 的阶段 3.6 / 4.3 / 5.3 做逐格对照，再对外说"已上线"。

---

## 它做什么

输入四份 Excel：

| 源文件 | 用途 |
|---|---|
| `中宇产能表YYYYMMDD.xlsx` | 底稿，新一天接在它最后一个数据列右边 |
| `QLBG按人员RENA - 欠料.xlsx` | 欠料，按工单号覆盖订单明细的 32 个欠料列 |
| `齐套涂印V2 - 邮件.xlsx` | 涂装 / 印刷齐套数（按转料日期） |
| `MES.xlsx` | 投产明细，按 生产日期 × 车间 汇总当班完工（按表头识别，文件名随意） |

输出：`中宇产能表(次日).xlsx`，含新一天的齐料列、涂印、SP/BC/LP 产出、达成率与落后数。

核心逻辑（`app/build_capacity.py`）做的 8 件事：

1. 定位底稿里最后一个有数据的日列
2. 欠料**双向同步**：匹配到的工单逐格覆盖，欠料表里没有的工单必须清空（否则残留欠料永远算不成齐套）
3. 订单明细同步：客户交期/上线日期/预计产量更新、新单追加（只加上线日期 ≥ 考核日的真新单）、组装投产标记、涂装/印刷入库日期回填
4. 齐料：窗口 = 新列日期 + 1 天（考核日）+ 提前期（精机 5 天，其余 10 天），欠料列全空才计
5. 涂印：按转料日期汇总
6. 产出：MES 生产日期 × 工作中心（SP/BC/LP）汇总当班完工
7. 写回：新增一列，累计列同步右移，重写订单完成率 / 配套套数
8. 调 Excel COM `CalculateFullRebuild()` 重算（openpyxl 保存会丢公式缓存值）

## 目录结构

```
源码/
  app/
    main.py                 入口：--cli 透传给引擎，否则启动网页服务
    build_capacity.py       核心核算逻辑（纯命令行，可单独跑）
    server/                 服务层（单向依赖，见 docs/架构说明.md）
      config.py             路径 / 版本 / 常量 / config.json
      sources.py            工作目录扫描、源文件识别、产物命名
      runner.py             子进程调用引擎（编码、超时、路径校验）
      adapters.py           引擎中文 JSON -> 前端视图模型（唯一翻译层）
      api.py                接口用例（参数校验、响应组装）
      http.py               HTTP 协议、路由、静态资源、安全头
      paths.py              路径越界校验
    web/                    前端（无构建、无框架、ES5）
      index.html
      assets/css/           base.css（结构）+ redesign.css（皮肤）+ app.css（工具）
      assets/js/            core.js / api.js / ui.js / app.js
  data/                     运行后自动创建：inbox 源表、output 产物、config.json
  requirements.txt          唯一依赖 openpyxl
  启动.bat                  双击启动网页服务
  Dockerfile                网页版镜像（Debian + Python 3 + openpyxl）
  compose.yaml              8082 -> 8760，./data 挂载
  compose.offline.yaml      目标机不重新构建、只加载镜像时用
  tests/                    单元测试（46 项，stdlib unittest）
  scripts/                  日常排障与数据修正脚本
  docs/
    架构说明.md              分层、接口、视图模型、设计系统、兼容性
    使用说明.txt
```

`data/`（含 `config.json`）在项目根目录（不再藏在 `app/` 下），已加入 `.gitignore`。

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
- 端口在 `compose.yaml` 里改：`"8082:8760"` 左边是宿主机端口。
- 容器是 Linux，不能调 Excel COM：界面会自动取消「调用 Excel 重算」并隐藏「打开文件夹」，
  出表后公式缓存为空，用 Excel 打开会自动重算。
- 没有登录，只适合可信内网；不要把 8082 直接暴露到公网。
- 离线镜像、更新、排障见 [`docs/部署说明-Docker.md`](docs/部署说明-Docker.md)。

## 测试

```bash
python -m unittest discover -s tests -v
```

覆盖：启动参数、源文件识别与排序、产物日期推断、引擎 JSON → 视图模型、HTTP 路由与路径越界、
上传/下载限制、前端无内联脚本/样式（CSP）、设计色板对比度（全部 ≥ 4.5:1）。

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

- **无构建**：纯 HTML/CSS/ES5 + XHR，由本机服务静态托管
- **无外网**：不加载 Google Fonts / CDN，字体全部系统栈
- **图标统一**：Lucide sprite，全站零 emoji，不引第二套图标库
- **无内联脚本/样式**：配合 CSP `script-src 'self'`
- **现代浏览器**：Chrome / Edge / Safari；IE11 不再支持（CSS 变量 / grid）
- **移动端**：≤760px 侧栏变抽屉、表格横向滚动、按钮触控 ≥44px

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 版本与在线状态 |
| GET | `/api/modules` | 模块清单（槽位、参数、是否已装引擎） |
| GET | `/api/state?module=` | 某模块的数据源状态；缺 `module` 时是 daily 旧结构 |
| GET | `/api/sources` | 工作目录里的文件 + 被哪些模块使用 |
| GET | `/api/scan?dir=` | 扫描（可切换工作目录，记入 config.json） |
| POST | `/api/upload?name=&dir=` | 上传单个 xlsx（同目录覆盖） |
| POST | `/api/run` | 运行；body `{module?, files, options}`，缺 module 走 daily |
| POST | `/api/preview` | 试算；当前四个模块都未开放，返回 501 |
| GET | `/api/runs?module=&limit=` | 运行记录（JSONL，保留 500 条） |
| GET | `/api/download?module=&name=` | 下载该模块产物（限制在对应输出目录） |
| GET | `/api/open?module=&name=` | 打开产物目录（仅 Windows） |
| GET | `/api/checkmes?path=` | 按表头判断是否 MES 投产表 |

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
