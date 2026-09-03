# -*- coding: utf-8 -*-
"""日考核 block 定位 + 11 行聚合。

日考核 sheet 结构(每 block = 一周):
  - 齐料块 header(col A=='部门', col D='每日目标套数')   → 注塑/注塑涂/注塑组/五金/精机/外采/涂装/印刷 + 小计
  - 产出块 header(col A=='部门', col D='每日产出目标套数') → SP/BC/LP 组装 + 合计
  列: E:K = 每日(一~日)  R:X = 每日累计(仅齐料块)  日列↔累计列 偏移 +13
"""
from datetime import date, datetime, timedelta

import openpyxl

from . import config
from .extractors.mes import extract_output, sp_weekend_tail
from .extractors.tuyin import extract_tuyin
from .extractors.orders import extract_ready, read_qlbg_overlay

已知部门 = {
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
    "涂装", "印刷", "小计",
    "SP组装", "BC组装", "LP组装", "合计",
}

# 填的是 R:X 累计列的行,其值不可与「每日目标」比较
累计行 = {"注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采"}


def locate_blocks(kaohe_ws, target_date):
    """遍历 col A=='部门' 找覆盖 target_date 的一周 block。

    返回 {
      'qianzhi':  {'header_row', 'monday', 'rows':{部门:行}, 'daily_col', 'cum_col'} | None,
      'zuzhuang': 同上,
    }
    daily_col  = 该日在 E:K 的列号; cum_col = 该日在 R:X 的列号(= daily_col+13)。
    """
    monday = target_date - timedelta(days=target_date.weekday())
    qianzhi = None
    zuzhuang = None

    for r in range(1, kaohe_ws.max_row + 1):
        if kaohe_ws.cell(r, 1).value != "部门":
            continue
        block_monday = _to_date(kaohe_ws.cell(r, 5).value)
        if block_monday != monday:
            continue
        d_label = str(kaohe_ws.cell(r, 4).value or "")
        btype = "zuzhuang" if "产出" in d_label else "qianzhi"

        rows = {}
        for rr in range(r + 1, kaohe_ws.max_row + 1):
            a = kaohe_ws.cell(rr, 1).value
            if a == "部门":
                break
            if isinstance(a, (date, datetime)):
                break  # 进入尾部未来齐料预排表
            dept = _normalize_dept(str(a) if a else "")
            if dept in 已知部门:
                rows[dept] = rr

        daily_col = 0
        for c in range(5, 12):  # E..K
            if _to_date(kaohe_ws.cell(r, c).value) == target_date:
                daily_col = c
                break
        cum_col = daily_col + 13 if daily_col else 0  # R..X

        block = {
            "header_row": r,
            "monday": block_monday,
            "rows": rows,
            "daily_col": daily_col,
            "cum_col": cum_col,
        }
        if btype == "zuzhuang":
            zuzhuang = block
        else:
            qianzhi = block

    return {"qianzhi": qianzhi, "zuzhuang": zuzhuang}


def assemble_rows(target_date, sources=None):
    """聚合 11 行日考核结果。返回 list[dict]:
    {name, value, source, cert(exact|estimate), target, gap, kind(output|ready), note}
    无数据时 value=None(不写回)。sources 缺省时从 inbox 自动解析。
    note 仅 SP组装行可能填充(周末休息班转班提示)。
    """
    sources = sources or config.require_sources()
    master = sources["master"]
    mes_path = sources["mes"]
    tuyin_path = sources["tuyin"]
    qlbg_path = sources.get("qlbg")

    wb = openpyxl.load_workbook(master, data_only=True)
    try:
        kaohe_ws = wb["日考核"]
        locate = locate_blocks(kaohe_ws, target_date)
    finally:
        wb.close()

    # QLBG A/B 覆盖(开关默认开):有 QLBG 时按其欠料覆盖订单明细;否则按订单明细原样
    overlay = None
    if config.USE_QLBG_OVERLAY and qlbg_path:
        overlay = read_qlbg_overlay(qlbg_path)

    mes = extract_output(mes_path, target_date)
    tuyin = extract_tuyin(tuyin_path, target_date)
    ready = extract_ready(master, target_date, overlay)

    # SP 周末休息班转班提示(工具精确归日,周末补投未并入)
    sp_tail = sp_weekend_tail(mes_path, target_date)
    sp_note = None
    if sp_tail > 0:
        prev = target_date - timedelta(days=1)
        sp_note = f"±{sp_tail}：{prev.month}/{prev.day} 周末休息班转班，工具未并入"

    qianzhi = locate.get("qianzhi") or {"rows": {}}
    zuzhuang = locate.get("zuzhuang") or {"rows": {}}

    results = []
    for spec in config.ROWS:
        value = None
        prev_value = None
        if spec["source"] == "mes":
            value = mes.get(spec.get("line"))
            source = "MES实算"
        elif spec["source"] == "tuyin":
            value = tuyin.get(spec["name"])
            source = "V2实算"
        elif spec["source"] == "orders":
            value = ready.get(spec["name"])
            prev_value = ready.get(spec["name"] + "_prev")
            source = "订单实算"
        else:
            source = ""

        daily_target = None
        if spec["kind"] == "output":
            daily_target = _read_target(kaohe_ws, zuzhuang["rows"].get(spec["name"]))
        else:
            daily_target = _read_target(kaohe_ws, qianzhi["rows"].get(spec["name"]))

        # 累计行的值不可与「每日目标」比较,不挂目标/缺口
        is_cumulative = spec["name"] in 累计行
        target = None if is_cumulative else daily_target

        gap = None
        if value is not None and target is not None and spec["cert"] == "exact":
            gap = value - target

        results.append({
            "name": spec["name"],
            "kind": spec["kind"],
            "value": value,
            "prev_value": prev_value,
            "source": source,
            "cert": spec["cert"],
            "target": target,
            "daily_target": daily_target,
            "gap": gap,
            "note": sp_note if spec["name"] == "SP组装" else None,
        })

    return results


def _read_target(kaohe_ws, row):
    if not row:
        return None
    v = kaohe_ws.cell(row, 4).value  # D 列 = 每日目标
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return int(v)
    return None


def _to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return None


def _normalize_dept(s):
    s = s.replace("　", "").replace(" ", "").strip()
    for d in 已知部门:
        dn = d.replace("（", "(").replace("）", ")")
        if s == dn:
            return d
    return s
