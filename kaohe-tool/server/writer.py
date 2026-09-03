# -*- coding: utf-8 -*-
"""生成总表副本(写 11 行实算 + 6 前工序当日列 + 日列上色,绝不碰公式,绝不改原表)。

安全红线:
  1) shutil.copy 原总表到 output/,原文件零改动。
  2) 以 data_only=False 打开副本(保留公式)。
  3) 只写目标格: 产出块 SP/BC/LP 日列、齐料块 涂装/印刷 日列(+ 累计列公式)、
     齐料块 注塑/注塑涂/注塑组/五金/精机/外采 累计列 + 当日列(= 累计差)。
  4) 主写前检查:目标格当前值若含 '=' 一律跳过(防误伤公式);
    6 前工序当日列例外(原为公式,覆盖成数值,不再联动)。
  5) 上色:日列(含 6 前工序)按 值≥目标→黄、否则→红;累计列不上色。
     6 前工序当日值 = S(本日累计) − 前日累计(本周 R:X 倒找,否则上一周)。
     涂装/印刷累计列(若空)补 =前一日累计+当日,与历史周链式公式一致。
  6) 零手工闭环:折入 QLBG → 必要时开新周 → 写 D 列目标 → 写 11 行 → 提升 inbox 主表。
"""
import os
import shutil
from datetime import timedelta

import openpyxl
from openpyxl.styles import PatternFill

from . import config
from .extractors.orders import read_qlbg_full
from .kaohe import locate_blocks
from .week import ensure_week_block, resolve_prev_cum

# 11 行实算的写回目标:(行名 → 块类型, 用哪一列, 是否补写当日列)
# 日列 = daily_col(当日 E:K), 累计列 = cum_col(当日 R:X)
# write_daily=True 的 6 前工序行: 额外把「累计差」写进当日列(原为公式,覆盖成数值)。
实算写回 = {
    "SP组装": {"block": "zuzhuang", "col": "daily"},
    "BC组装": {"block": "zuzhuang", "col": "daily"},
    "LP组装": {"block": "zuzhuang", "col": "daily"},
    "涂装": {"block": "qianzhi", "col": "daily"},
    "印刷": {"block": "qianzhi", "col": "daily"},
    "注塑": {"block": "qianzhi", "col": "cum", "write_daily": True},
    "注塑（涂装）": {"block": "qianzhi", "col": "cum", "write_daily": True},
    "注塑（组装）": {"block": "qianzhi", "col": "cum", "write_daily": True},
    "五金（压铸，冲压）": {"block": "qianzhi", "col": "cum", "write_daily": True},
    "精机": {"block": "qianzhi", "col": "cum", "write_daily": True},
    "外采": {"block": "qianzhi", "col": "cum", "write_daily": True},
}

FILL_OK = PatternFill(start_color=config.FILL_OK, end_color=config.FILL_OK, fill_type="solid")
FILL_BAD = PatternFill(start_color=config.FILL_BAD, end_color=config.FILL_BAD, fill_type="solid")
# 存疑色(蓝):精机当日格——欠料可能未更新到最新,标蓝提醒录入员核对
FILL_DOUBT = PatternFill(start_color=config.FILL_DOUBT, end_color=config.FILL_DOUBT, fill_type="solid")

齐料部门 = ["注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采", "涂装", "印刷"]
产出部门 = ["SP组装", "BC组装", "LP组装"]


def fold_qlbg_into_orders(wb, qlbg_full):
    """命中覆盖 13-45；QLBG 新单追加 1-45。返回 {updated, appended, kept}。"""
    ws = wb["订单明细"]
    index = {}
    last = 2
    for r in range(3, ws.max_row + 1):
        gd = ws.cell(r, 5).value
        if gd is None or not str(gd).strip():
            continue
        index[str(gd).strip()] = r
        last = r
    updated = appended = 0
    hit = set()
    for gd, cols in qlbg_full.items():
        if gd in index:
            r = index[gd]
            for c in range(13, 46):
                ws.cell(r, c).value = cols[c]
            updated += 1
            hit.add(gd)
        else:
            last += 1
            for c in range(1, 46):
                ws.cell(last, c).value = cols[c]
            appended += 1
    kept = len(index) - len(hit)
    return {"updated": updated, "appended": appended, "kept": kept}


def apply_targets(ws, locate, overrides=None):
    """overrides: {部门名: int}。D 列空则抄上周；overrides 优先。"""
    overrides = overrides or {}
    q, z = locate["qianzhi"], locate["zuzhuang"]
    monday = q["monday"]
    prev = locate_blocks(ws, monday - timedelta(days=1))
    pq = (prev.get("qianzhi") or {}).get("rows") or {}
    pz = (prev.get("zuzhuang") or {}).get("rows") or {}

    def fill(rows, prev_rows, names):
        for name in names:
            r = rows.get(name)
            if not r:
                continue
            cell = ws.cell(r, 4)
            if name in overrides:
                cell.value = int(overrides[name])
                continue
            if _is_number(cell.value):
                continue
            if not config.USE_TARGET_CARRY:
                continue
            pr = prev_rows.get(name)
            pv = ws.cell(pr, 4).value if pr else None
            if _is_number(pv):
                cell.value = int(pv)

    if config.USE_TARGET_CARRY or overrides:
        fill(q["rows"], pq, 齐料部门)
        fill(z["rows"], pz, 产出部门)
    xj = q["rows"].get("小计")
    if xj:
        a, b = q["rows"].get("注塑"), q["rows"].get("印刷")
        if a and b:
            ws.cell(xj, 4).value = f"=SUM(D{a}:D{b})"
    hj = z["rows"].get("合计")
    if hj:
        a, b = z["rows"].get("SP组装"), z["rows"].get("LP组装")
        if a and b:
            ws.cell(hj, 4).value = f"=SUM(D{a}:D{b})"


def export_copy(target_date, rows, sources=None, targets=None):
    """按 11 行实算写回副本 + 日列上色。返回 {path, written, skipped, success, ...}。

    rows: assemble_rows 的返回值(11 行结果对象)。sources 缺省时从 inbox 解析。
    targets: 可选 {部门名: int},写入对应 D 列。
    """
    sources = sources or config.require_sources()
    master = sources["master"]

    os.makedirs(config.OUT_DIR, exist_ok=True)
    # 副本名 = 次日日期,供录入员直接作为下一轮 inbox 主表(config._latest() 按 8 位日期识别闭环)
    out_date = target_date + timedelta(days=1)
    out_name = f"中宇产能表{out_date:%Y%m%d}.xlsx"
    out_path = os.path.join(config.OUT_DIR, out_name)

    # 1. 复制原件 → 副本(绝不改原表)
    shutil.copy2(master, out_path)

    orders_fold = None
    week_meta = {"created": False}
    try:
        # 2. 打开副本(保留公式)
        wb = openpyxl.load_workbook(out_path, data_only=False)
        try:
            if config.USE_QLBG_FOLD and sources.get("qlbg"):
                orders_fold = fold_qlbg_into_orders(wb, read_qlbg_full(sources["qlbg"]))

            ws = wb["日考核"]
            if config.USE_AUTO_WEEK:
                week_meta = ensure_week_block(ws, target_date)
            locate = locate_blocks(ws, target_date)
            if not locate.get("qianzhi") or not locate.get("zuzhuang"):
                raise RuntimeError(f"日考核未找到 {target_date} 所在周块，自动开周失败")

            apply_targets(ws, locate, targets)

            qianzhi = locate.get("qianzhi") or {"rows": {}, "daily_col": 0, "cum_col": 0}
            zuzhuang = locate.get("zuzhuang") or {"rows": {}, "daily_col": 0, "cum_col": 0}

            row_by_name = {r["name"]: r for r in rows}

            written = []
            skipped = []
            written_rows = set()
            for name, spec in 实算写回.items():
                row = row_by_name.get(name)
                value = row.get("value") if row else None
                if value is None:
                    skipped.append({"name": name, "reason": "无数据", "cell": None})
                    continue
                block = zuzhuang if spec["block"] == "zuzhuang" else qianzhi
                r = block["rows"].get(name)
                col = block["daily_col"] if spec["col"] == "daily" else block["cum_col"]
                if not r or not col:
                    skipped.append({"name": name, "reason": "未定位到格", "cell": None})
                    continue

                # 主写: 累计列(6 前工序) / 日列(SP/BC/LP/涂装/印刷)
                cell = ws.cell(r, col)
                coord = f"{openpyxl.utils.get_column_letter(col)}{r}"
                # 3. 公式防护:目标格若含 '=' 跳过
                cur = cell.value
                if isinstance(cur, str) and cur.startswith("="):
                    skipped.append({"name": name, "reason": "目标格是公式", "cell": coord})
                    continue
                cell.value = value
                # 5. 上色:仅日列(SP/BC/LP/涂装/印刷),累计列(6 前工序)不参与
                if spec["col"] == "daily":
                    target = row.get("target")
                    if target is not None and target > 0:
                        cell.fill = FILL_OK if value >= target else FILL_BAD
                written.append({"name": name, "cell": coord, "value": value})
                written_rows.add(name)

                # 涂装/印刷: 日列写完后,若累计列为空则补链式公式 =前一日累计+当日
                # 源表只预填周一 R(=上周五累计+周一当日);周二起 S~X 要按天补,否则「X/X前完成套数」空白
                # 周一 daily_col=E(5) 不补,避免误写 Q+E;周一 R 已有跨周公式
                if name in ("涂装", "印刷"):
                    daily_col = block["daily_col"]
                    cum_col = block["cum_col"]
                    if daily_col and cum_col and daily_col > 5:
                        ccell = ws.cell(r, cum_col)
                        prev = ws.cell(r, cum_col - 1).value if cum_col > 1 else None
                        if ccell.value is None and prev is not None:
                            formula = (
                                f"={openpyxl.utils.get_column_letter(cum_col - 1)}{r}"
                                f"+{openpyxl.utils.get_column_letter(daily_col)}{r}"
                            )
                            ccell.value = formula
                            ccoord = f"{openpyxl.utils.get_column_letter(cum_col)}{r}"
                            written.append({"name": name + "(累计)", "cell": ccoord, "value": formula})

                # 6 前工序行: 额外写当日列 = 累计差(覆盖原公式,不复用公式防护)
                if spec.get("write_daily"):
                    daily_col = block["daily_col"]
                    cum_col = block["cum_col"]
                    this_monday = (locate.get("qianzhi") or {}).get("monday")
                    prev_value, _ = resolve_prev_cum(ws, name, r, cum_col, this_monday)
                    if daily_col and cum_col and _is_number(prev_value):
                        daily_value = value - prev_value
                        dcell = ws.cell(r, daily_col)
                        dcoord = f"{openpyxl.utils.get_column_letter(daily_col)}{r}"
                        dcell.value = daily_value
                        target = _read_target(ws, r)
                        if target is not None and target > 0:
                            # 精机:欠料可能未更新到最新(8/20 核查: QLBG 里精机欠料滞后,录入员真值 7374 ≠ 工具 4758)
                            # → 标蓝提醒,不按红黄判断
                            if name == "精机":
                                dcell.fill = FILL_DOUBT
                            else:
                                dcell.fill = FILL_OK if daily_value >= target else FILL_BAD
                        written.append({"name": name + "(日)", "cell": dcoord, "value": daily_value})
                    else:
                        skipped.append({"name": name, "reason": "缺前一日累计或日列", "cell": None})

            wb.save(out_path)
        finally:
            wb.close()
    except Exception:
        if os.path.isfile(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        raise

    if config.USE_PROMOTE_OUTPUT:
        os.makedirs(config.SOURCE_DIR, exist_ok=True)
        shutil.copy2(out_path, os.path.join(config.SOURCE_DIR, out_name))

    return {
        "path": out_path,
        "written": written,
        "skipped": skipped,
        "success": len(written_rows) == 11,
        "orders_fold": orders_fold,
        "week": week_meta,
    }


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _read_target(ws, row):
    """读 D 列(每日目标套数),非数值返回 None。"""
    v = ws.cell(row, 4).value
    if _is_number(v):
        return int(v)
    return None
