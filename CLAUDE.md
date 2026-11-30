# CLAUDE.md

> **2026-11-09 起为「物控计划平台」2.0。** `kaohe-tool/` 已从单页升级为多页面：
> 日考核算法一行未改，新增 月计划回填 / 前车间欠料分析 / 采购欠料回复 三个独立页面
> （每日欠回复因与采购欠料回复重复，2026-11-09 下线）；
> 三套原本跑在 WorkBuddy 里的脚本已 vendor 到 `kaohe-tool/app/engines/`，只加结果契约、不改业务逻辑。
> 页面与接口已完成；2026-11-09 已用真实样本做首轮回归（142 项测试；各模块的数字见
> `docs/superpowers/plans/2026-11-09-2.0.1回归记录.md`）。
> **2026-11-09 口径**：日考核周末列按「双休=周六周日不计、单休=周日不计」整行留空，
> 涂装/印刷/SP/BC/LP 照常写入；见 `kaohe-tool/README.md`「周末列口径」。
>
> **2026-11-13 2.0.3**：并入目标机 2026-11-10 的 2.0.2 接列热修——自动接列改为
> 「最后一个累计日 → 下一个 ERP 导入日」，跨周块按日期找列，修掉周末列整屏 0；
> 同时做前端视觉分层（每页唯一主动作、结果动作固定位置、侧栏选中与模块识别色）。
> 11 行业务计算与接口契约未变；回归见 `docs/superpowers/specs/2026-11-13-2.0.3正式化-方案.md`。
>
> **2026-11-26 2.1.0**：并入 D 盘三份最新来源——日考核引擎对齐 `日考核-1.3.0` 的
> **2026-11-25 口径**（M 列月累计产出 / S 列 MES 入库汇总 / Z 列配套套数 / `--refresh`），
> 同时**保留 2026-11-10 接列热修**（直接换 1.3.0 原文件会退回周末列整屏 0）；采购回复对齐
> `采购每日回复更新` 2026-11-25 口径（MES 扣减、涂印 AY/AZ/BA、不欠料衔接、待检标注、
> 已完成投料剔除）；新增「**日欠料看板**」页（`#/kanban`，内嵌单文件看板 + Node 离线同步，
> `GET /kanban/board` 单独放宽 CSP）。测试 161 → 168；交付包见
> `D:\U盘恢复数据_20261106\广东赛肯户外\KAOHE\物控计划平台-2.1.0`。
>
> **2026-11-30 2.1.1**：并入生产机 2026-11-30 的应急回传（8 个文件，服务层与 11 行算法未动）——
> 日考核日格按「当日值 ≥ D 列每日目标」上黄 `FFFF00`/红 `FF0000`（小计/合计不着色、手工色不覆盖），
> 并在 `wb.save()` 后用纯 Python 求值把「日考核」公式缓存写回 xlsx（公式保留；只回填日考核，
> 「订单明细」BC/BD 仍靠 Excel 重算）。测试 168 → 173；并入记录见
> `docs/superpowers/plans/2026-11-30-物控计划平台2.1.1并入记录.md`。
> ⚠ 回传包里的 `docs/使用说明.txt`、`docs/架构说明.md` 是 1.3.0 旧版，**按 diff 合并，不要整目录覆盖**。
>
> **2026-11-30 2.1.2**：并入生产机同日第二次回传（15 个文件，11 行算法未动）——
> · **上传审计**：每次成功上传往 `data/uploads.jsonl` 追一条元数据（时间/文件名/大小/sha256/目录/客户端），
> 保留 1000 条；新增 `GET /api/uploads?limit=`，上传响应带 `sha256`。不追溯 2.1.2 之前的历史。
> · **日期追平**：页面「生成参数」新增「追平断档」（默认勾选）。底稿落后时 `runner._catchup_days()`
> 从底稿次日逐日补到「昨天」，每天用前一天的产物当底稿、产物名 = 该列日期 + 1；
> 引擎在源表最大日期 > 考核日时输出「源表已到 X，但本次只写到 Y」告警（不勾追平也能看到）。
> 测试 173 → 182（`tests/test_catchup_212.py`、`tests/test_uploads_212.py`）；并入记录见
> `docs/superpowers/plans/2026-11-30-物控计划平台2.1.2并入记录.md`。
> ⚠ 回传包里的 `README.md`、`docs/使用说明.txt`、`docs/架构说明.md`、`docs/部署说明-Docker.md`
> 仍停在 2.1.0/2.1.1 时代，**只并入代码 diff，文档以本仓库为准**。
>
> **2026-11-06 工具已切换。** `kaohe-tool/` 现在是 E 盘「每日产能更新 HLH」1.3.0
> （标准库 HTTP + `app/server` + `app/web` + Docker 8082，数据在 `kaohe-tool/data/`）。
> 本文以下（Run 方式、架构、目录路径、验证脚本等）均为 8/31 旧版的历史说明，
> 不再代表当前代码；FastAPI、`server/`、`verify_818.py`、PyInstaller 只在历史语境里成立。
> 最新结构以 `kaohe-tool/README.md` 与 `kaohe-tool/docs/架构说明.md` 为准。

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this directory is

A working set of Excel/Word files for **前制程（前段制程）排产与齐套跟踪** at 中宇/赛肯户外 — tracking whether component materials (涂装/印刷/注塑/五金/精机/外采) are complete (齐套) in time for downstream assembly (SP/BC/LP 组装) lines.

Two kinds of things live here:

1. **Business source files** — the 物控计划录入员's live Excel/Word records (see "The files and how they relate"). `*.xlsx` / `*.docx` are gitignored; the tool's working copies live in `kaohe-tool/data/inbox/`.
2. **`kaohe-tool/`** — the delivered tool (FastAPI backend + no-framework frontend). It aggregates four source files into the 日考核 11 rows and writes a filled copy of the 总表, replacing manual cross-workbook copy-paste. **Delivery is Docker on the internal network (host port 8082); the PyInstaller `.exe` is legacy/local-only.**

There is no build step and no lint config. Tests are stdlib `unittest` (182 cases):
`cd kaohe-tool && python -m unittest discover -s tests`. `prototype/` is a historical HTML prototype, not the delivered UI. `AGENTS.md` mirrors this file for Codex — keep both in sync when changing repository guidance.

Current 2.1.x code is on **`main`** (`1dda511`, the only branch; `a12397f` is the 2.1.0 baseline commit, the 2.1.1 backfill/fill hotfix and the 2.1.2 upload-audit/catchup hotfix sit on top). `1dda511` is a `-s ours` merge that brings `36fbc1d` (the 欠料全集 merge) into history while keeping the platform tree; the old `feat/kaohe-platform-2.1` and `feat/zero-touch-kaohe-loop` branches were removed on 2026-11-30. GitHub's default branch is `main`.

## Run, deploy, verify (`kaohe-tool/`)

**Delivery (Docker, internal network)**
```bash
cd kaohe-tool
docker compose up -d            # normal start; host 8082 -> container 8760
docker compose up -d --build    # only after code/dependency changes
```
- Open `http://<内网IP>:8082`. No login by design (access control is the intranet only).
- Server update sequence: external-network window runs `git pull` on `main` + `docker compose build`; back on the intranet run `docker compose up -d` (no `--build`).
- Firewall must allow TCP 8082. `compose.yaml` maps `8082:8760`; the container listens on 8760.
- **Single worker only** — never add `--workers`; `/api/aggregate` loads the ~24 MB MES file and is memory-heavy.
- Data is mounted: `kaohe-tool/data` → `/app/data`（`inbox/`、`output/`、`runs.jsonl`、`config.json` 都在其下）. `.dockerignore` excludes `data/`, `inbox/`, `output/`, `*.xlsx`.

**Local development (not a delivery path)**
```bash
cd kaohe-tool
pip install -r requirements.txt          # fastapi / uvicorn / openpyxl / python-multipart
启动.bat                                  # = uvicorn on 127.0.0.1:8760
```
Dev mode reads the same `kaohe-tool/data/inbox/`（`config.DEFAULT_WORKDIR`）; the `/app/data` path only exists inside the container.

**Verification** (needs the 8/18 sample sources in `data/inbox/` or `inbox/`)
```bash
cd kaohe-tool
python verify_818.py     # 11 anchors for 8/18: 0 diff
python verify_fold.py    # QLBG fold into 订单明细 in the exported copy
python verify_week.py    # 8/18 reuses week 531; 8/24 clones a new week; target override
```
These scripts temporarily set `USE_PROMOTE_OUTPUT=False`; a normal API export does **not** — it copies the result into `inbox/` as the next day's master.

**Rebuild the legacy exe** (only if someone still uses it)
```bash
cd kaohe-tool
python -m PyInstaller --onefile --name 日考核工具 --clean run.py
# move dist/日考核工具.exe to kaohe-tool/ root, then delete build/ dist/ *.spec
```

## The four sources (`config.resolve_sources()` → `{master, mes, tuyin, qlbg}`)

- `master` = 中宇产能表`*.xlsx` (订单明细 + 日考核). Its filename 8-digit date **is** the target/write-back date since 8/18.
- `mes` = MES export, identified by its first sheet's row-1 headers containing 生产日期/工作中心/当班完工 (`_MES_HEADERS`), **not** by filename (newer exports have random-hash names).
- `tuyin` = 齐套涂印V2`*.xlsx`.
- `qlbg` = QLBG按人员RENA`*.xlsx` — **optional**. It is the sole authority for 欠料: it overlays fresh A/B for the 6 前工序 rows and is folded into 订单明细 on export. When absent, the tool degrades to 订单明细's own A/B and skips the fold. `require_sources()` enforces master/mes/tuyin only.

## Architecture

Thin layers under `kaohe-tool/`:

- `server/main.py` — FastAPI entry. `GET /api/health`; `GET /api/sources` (inventory + freshness); `GET /api/detect_date` (target date from master filename); `GET /api/aggregate?date=`; `POST /api/export` (body `{date, rows?, targets?}`); `GET /api/export/download?name=` (restricted to `output/*.xlsx`); `POST /api/upload` (multipart `.xlsx` → inbox, overwrite by name). Static `web/` is mounted last so it doesn't shadow `/api/*`.
- `server/config.py` — central config: `BASE_DIR`, `SOURCE_DIR`(=inbox), `OUT_DIR`(=output), lead times (`LEADTIME_JINGJI=5`, `LEADTIME_OTHER=10`), `USE_QLBG_OVERLAY`, the `ROWS` list (all 11 rows `cert="exact"`), source resolution (`_latest` / `_find_mes_by_content` / `resolve_sources` / `require_sources`), `filename_date()` / `latest_snapshot()` (both = master filename date), fill colors, and the four zero-touch flags.
- `server/kaohe.py` — `assemble_rows(date)` produces the 11 rows. `locate_blocks()` finds the 日考核 week block(s) covering the date (前置块 `每日目标套数` / 产出块 `每日产出目标套数`); daily columns E:K, cumulative columns R:X (offset +13, 前工序 only). It reads targets from column D but never writes them.
- `server/writer.py` — `export_copy()` orchestrates the whole zero-touch pipeline on a **copy** of the master (see below). `fold_qlbg_into_orders()` merges QLBG into 订单明细. `apply_targets()` fills column D.
- `server/week.py` — `ensure_week_block()` clones the previous week's 齐料 + 产出 blocks when the target week is missing; `resolve_prev_cum()` finds the prior day's cumulative across the current or previous week.
- `server/extractors/` — `mes.py` (`extract_output` → SP/BC/LP by 工作中心 line-match; `sp_weekend_tail` flags weekend rest-shift output the tool can't fold in), `orders.py` (`extract_ready` → all 6 前工序 rows in one pass; `read_qlbg_overlay` → in-memory A/B override; `read_qlbg_full` → full 1–45 columns for fold-in), `tuyin.py` (`extract_tuyin` → 涂装/印刷 齐套).
- `web/` — no-framework SPA: `index.html` + `css/{base,redesign}.css` + `js/core.js` (state/toast/modal/nav), `js/data.js` (fetch wrappers), `js/ui-kit.js` (icons/empty states), `js/views/kaohe.js` (aggregate, export modal, sources/upload, export log). White-blue design system, Lucide sprite icons.

## Export pipeline (zero-touch, order is fixed)

`writer.py::export_copy()` on the copy of the master:

```
shutil.copy2(master, output/中宇产能表<target_date + 1 day>.xlsx)
  → fold QLBG into 订单明细        (USE_QLBG_FOLD)
      existing 工单号 (col 5): overwrite cols 13–45
      QLBG-only orders: append cols 1–45 (46–56 left blank)
      订单明细-only orders: kept
  → ensure target week block       (USE_AUTO_WEEK)
      present → reuse; missing → insert 15 rows after the last week
      and rebuild formulas by row type (never blind-offset the block)
  → write/fill column-D targets    (USE_TARGET_CARRY)
      existing number kept; empty copied from prior week; UI overrides win;
      小计/合计 rebuilt as =SUM(...)
  → write 11 rows + 6 前工序 daily cells + coloring
  → save
  → copy result into inbox/ as the next day's master   (USE_PROMOTE_OUTPUT)
```

- Output filename is **`target_date + 1 day`**, deliberately, so it becomes the next round's inbox master (closed loop). Never touches the original.
- Each flag can be turned off independently as a rollback: `USE_QLBG_FOLD`, `USE_AUTO_WEEK`, `USE_TARGET_CARRY`, `USE_PROMOTE_OUTPUT` (all default `True`).
- `POST /api/export` returns `{path, written, skipped, success, orders_fold, week, download_url}`; the UI shows fold counts (`更新 N · 追加 M`) and whether a week was cloned.

## The 11 rows and the 6 前工序 口径 (validated, v6+)

All 11 rows are computed and written (`cert="exact"`). SP/BC/LP/涂装/印刷 write the daily cell. The 6 前工序 rows (注塑/注塑涂/注塑组/五金/精机/外采) are built in `extractors/orders.py::extract_ready` from three rules that must all apply together:

1. **Completion rule** — a work order counts as done for a 联络员 when **both** 欠料信息A and 欠料信息B of that person's triplet are blank. The 回复确认 column is irrelevant. Sum col12 预计产量 over such rows (预计产量 = actual completed qty, not a forecast — the factory pre-produces).
2. **联络员 → row mapping** — 罗萍 owns the 注塑 three-way split (A=涂装欠料 col13, B=组装欠料 col14): 注塑 = A blank AND B blank; 注塑（涂装）= A blank; 注塑（组装）= B blank. 五金 = 刘七妹 (16/17). 精机 = 刘七妹(精机M68) (19/20). 外采 = the other 8 联络员 (exclude 罗萍/刘七妹/刘七妹(精机M68)), A/B all blank.
3. **Lead-time date filter** — only count rows whose 上线日期 ≤ `snapshot + lead` (精机 lead=5, everything else lead=10), where `snapshot = target_date = master filename date`.

**8/18 口径 change (supersedes the old +2 filter):** the target date became the filename date directly (no more `filename − 1`), so the reverse-engineered `+2` day fudge collapsed to zero — `snapshot = target_date`, threshold = `target_date + lead`. Verified 0-error reproducing the 8/17 cumulatives; `+1`/`+2` now over-count 精机/五金.

**QLBG overlay vs. fold:** the master's 订单明细 A/B snapshot can lag, so `read_qlbg_overlay` supplies fresh A/B (keyed by 工单号) for the target-day cumulative and a `_prev` cumulative against the master's own older A/B; `writer.py` writes the daily cell as `today − prev`. Separately, `read_qlbg_full` + `fold_qlbg_into_orders` persist the full QLBG columns into the exported 订单明细. Same source, two readers — do not couple them.

Per-工序 overlap across these rows is **by design** (Σ of the 8 齐料 rows ≫ total production, ~4.3×); do not "fix" it by deduping. Regression truth values are embedded in `verify_818.py`.

## Data-date inference (8/18 onward)

The target/write-back date **is** the master's filename date, via `config.filename_date()`. This reverses the pre-8/18 `filename − 1` rule. Never hardcode the current date; derive it from the newest master in inbox. Because export promotes a `<target + 1>` master into inbox, the next day's date is already inferred.

## Non-obvious gotchas

- **Formula protection, with one exception**: `writer.py` skips any target cell that already holds a formula (`=`), except the 6 前工序 daily cells, which are intentionally overwritten with the cumulative difference (and then colored). Adding a generalized "skip formulas" rule will silently break the 6 daily cells.
- **openpyxl saves formulas without cached values**: after export, cumulative/cross-week formula cells may appear blank until the file is opened in Excel (which recalculates). This is expected; it is called out in `docs/使用说明.md`.
- **Promotion mutates inbox**: any real export (API or browser) writes a next-day master into `inbox/`. If you run a manual test export, expect the newest master date to advance. The verify scripts disable promotion to protect the 8/18 anchors.
- **MES is matched by content, not filename**: `config._find_mes_by_content()` scans `inbox/*.xlsx` for a first row containing 生产日期/工作中心/当班完工; `mes.py::_find_output_sheet` locates the sheet whose row 1 has 当班完工 (may be `Sheet0`). Its `dimension` is often bogus (`A1:A1`), so rows are iterated up to `_MAX_ROWS` — never trust `ws.max_row` on MES, and always load it `read_only=True`.
- **~20s aggregate is not a hang**: `/api/aggregate` reads the MES export plus 中宇产能表 and 齐套涂印V2. Measured ~20s; same in source mode. This is why the container runs a single worker.
- **精机 daily may be under-reported (blue cell)**: when the QLBG report's 精机 欠料 lags upstream, the tool's 精机 daily undercounts (8/20: tool 4758 vs. clerk truth 7374). This is upstream staleness, not a tool bug — `writer.py` colors the 精机 daily cell blue (`FILL_DOUBT`) to prompt the clerk to verify rather than red/yellow-judging it. Do not "fix" it by changing the algorithm.
- **Cross-month week clone**: `week.py` resets 周累计 (`第1周累计`) and month cumulative (`=L`) when the new Monday's month differs; Q-column production-plan formulas are carried from the previous month. Do not assume the `M/L/Q` formulas are identical across a month boundary.
- **Path resolution under PyInstaller (legacy exe)**: packaged, `__file__` points at a temp extraction dir. `config._base_dir()` branches on `sys.frozen` to use `sys.executable`'s dir; `main.py` reuses `config.BASE_DIR` for `WEB_DIR`. Keep this when touching path logic, or the exe won't find sibling `web/`/`inbox/`.
- **Uploads need `python-multipart`**: `POST /api/upload` fails at runtime without it; it is in `requirements.txt` (learned during first Docker deploy).

## Tooling

`openpyxl` 3.1.5 and `pandas` 3.0.2 are installed on the system Python.

- Always `load_workbook(..., data_only=True)` for reading — these files are formula-heavy and you almost always want cached values, not formula strings. `writer.py` deliberately uses `data_only=False` on the copy so formulas survive.
- Use `read_only=True` for `MES.xlsx` (~24 MB, 20k+ rows); without it, loads are slow.
- Set stdout to UTF-8 before printing Chinese, or the terminal mangles it:
  `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')`
- `openpyxl` emits `Workbook contains no default style` on most of these files. Harmless; filter it out.
- Real header rows are frequently **not** row 1. Merged title/grouping bands sit above them. Probe the first ~10 rows before assuming a header position.

## The files and how they relate

**中宇产能表`*.xlsx`** — the 总表 (master workbook). Filename carries its snapshot date; newer dated copies supersede older ones. The tool's live copy sits in `kaohe-tool/data/inbox/`.
- `订单明细` — the live order book, one row per work order. Header on **row 2**; row 1 holds merged 联络员 names. Col 5 = 工单号.
- `日考核` — daily output vs. target, by 部门. Header row 1, columns E onward are one column per calendar date, punctuated by `第N周累计` / `月累计` / `月目标` / `月达成` roll-ups. The 部门 block (`注塑` … `小计`, then `SP组装`/`BC组装`/`LP组装`/`合计`) **repeats down the sheet, once per week** — `locate_blocks()` matches on column A == `部门` and the Monday in column E.
- `已完成` — archive of closed orders, same column layout as 订单明细.
- `料件7-30` — dated snapshot of material readiness (`齐料/已投（涂OK，印OK…）`), same layout as 订单明细.

**QLBG按人员RENA`*.xlsx`** — ERP export, per-planner 欠料 view. Single sheet `sheet2`, header on **row 3**, data from row 4. Adds `需求来源` and `计划码` (F10 / F30 — the two plan codes the workflow doc calls out as the pair to export). Upstream feed into 订单明细.

**MES exports (`excel_*.xlsx`)** — MES execution data, the actual-output side.
- `投产` (or `Sheet0`) — per-shift line output: 生产日期 / 班次 / 工作中心 / 工序 / 工单号 / 计划数量 / 当班完工 / 未完工数量 / 状态.
- `入库` — warehouse receipts/issues by 工单号 and 品号.
- `汇总` — pivot of 投产 vs 入库 giving **已投未入** (issued-but-not-received). Caveat: its numeric columns are date-formatted, so values render as bogus dates like `1900-10-26`. Read the underlying numbers, not the display.

**齐套涂印V2 - 邮件.xlsx** — 涂装/印刷 transfer-to-assembly tracking, emailed out. Single sheet, header band spans **rows 5–9**; data starts ~row 10. Holds parallel 涂装 and 印刷 blocks: 转料至仓库日期 + 齐套数, split by 含铝线轮 / 不含铝线轮. It has **no 工单号**, so it feeds 日考核 rows only — never 订单明细 欠料.

**前制程计划-工作流.docx** — the process description that ties the above together. Read it first when the user's request is about *process* rather than a specific number.

**Docs worth reading**: `docs/工作流程说明.md` (business rules, 2026-07 baseline), `docs/使用说明.md` + `kaohe-tool/docs/使用说明.txt` (clerk instructions, 8082/Docker), `docs/反馈问题清单.md` (open questions from the clerk), `docs/项目审计方案.md` (six-dimension audit checklist), and `docs/superpowers/{specs,plans}/` (design and implementation history, including the zero-touch pipeline and Docker rollout).

## Join keys and shared dimensions

- **工单号** (订单明细 col 5) is the primary key linking 订单明细 ↔ QLBG ↔ MES 投产/入库. **销售订单序号** links at the order level.
- **车间**: `SP组装车间`, `BC组装车间`, `LP组装车间`. The column also contains non-workshop stray values (`当天`, `外购`, `精机`, `注塑涂`, `五金，注塑组装`) — filter defensively rather than treating it as a clean enum.
- **类别**: `SP`, `BC`, `AL`, `LP`, `BT`.
- **联络员**: 订单明细 columns 13–45 are a repeating `欠料信息A / 欠料信息B / 回复确认` triplet, one group per person — 罗萍, 刘七妹, 刘七妹(精机M68), 朱金花, 吕昭阳, 刘传秀, 梅伟兵, 李贤丽, 屈志华, 于少霞, 李燕芳. The owner's name is in row 1 of the group's first column, not repeated per column.
- Trailing status columns in 订单明细 (46–56): 涂装, 印刷, 组装投产, 涂装备料, 备注, 涂装入库, 印刷入库, 涂装排产, 印刷排产, 自制欠料, 外购欠料. QLBG fold never writes these.

## The workflow being supported

Per 前制程计划-工作流.docx, the loop is:

1. Export the F10 + F30 双表 from the ERP/赛肯数据中心 web system → the QLBG per-planner file.
2. Fold 欠料 status and reply times into 订单明细 (预计产能) — **now automated by the export pipeline**.
3. Other workshops post their replies to a shared server; multiple 联络员 enter their own columns in the 总表. Replies are decentralized — a blank 回复确认 means "not yet answered", which is the signal the whole workflow exists to surface. Still manual.
4. 涂装/印刷 transfers feed 齐套涂印V2, which is emailed out and reconciled against 2026涂装排期 / 日考核 / 订单明细.
5. MES 当班达成 is aggregated across all workshops and totalled into 日考核 / 总表 actual output — **fully automated** (11 rows, targets, new weeks, next-day master promotion).
6. Lead time for material prep: **精机 = 5 days, everything else = 10 days.**

The remaining manual work is the upstream exports and the催料/reply loop. Do not claim more automation than that.

## Working conventions

- These are the user's live business records. Never write to the originals in place; copy to a temp location and operate on the copy unless the user explicitly asks for an edit to the real file. (`kaohe-tool` writes only to `output/` copies and promotes a copy into `inbox/`.)
- Dated filenames (`...20260730`, `料件7-30`) mean snapshots. Confirm which date the user means before mixing two vintages in one analysis.
- Number formats lie in several places (MES 汇总, 奥兰多 验货日期). Sanity-check magnitudes before reporting a figure.
- Do not add authentication, user tables, or login pages — "no login, intranet-only" is a decided design constraint, not an oversight.
- Do not commit `*.xlsx` / `*.docx` or `kaohe-tool/data/` — they are gitignored on purpose.
