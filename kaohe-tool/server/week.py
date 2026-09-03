# -*- coding: utf-8 -*-
"""日考核周块：跨周前日累计查找 + 必要时克隆新一周。"""
import re
from copy import copy
from datetime import timedelta

from openpyxl.utils import get_column_letter

from . import config
from .kaohe import _normalize_dept, _to_date, locate_blocks

R_COL = 18
X_COL = 24

_READY6 = {
    "注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
}
_TUYIN = {"涂装", "印刷"}
_OUTPUT = {"SP组装", "BC组装", "LP组装"}
_N_TIMES = re.compile(r"=\s*M\d+\s*-\s*\(D\d+\*(\d+)\)\s*$")


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def last_numeric_cum(ws, row, cum_col):
    """从 cum_col-1 向 R 倒找第一个数字。返回 (value, col) 或 (None, None)。"""
    start = (cum_col - 1) if cum_col else X_COL
    if start < R_COL:
        return None, None
    for c in range(start, R_COL - 1, -1):
        v = ws.cell(row, c).value
        if _is_num(v):
            return v, c
    return None, None


def last_cum_ref(ws, row):
    """R:X 从右往左最后一个非空格的单元格地址，如 'V517'。"""
    for c in range(X_COL, R_COL - 1, -1):
        v = ws.cell(row, c).value
        if v is not None and str(v).strip() != "":
            return f"{get_column_letter(c)}{row}"
    return None


def prev_week_last_cum(ws, dept_name, this_monday):
    """上一周同行 R:X 从右往左最后一个数字。"""
    loc = locate_blocks(ws, this_monday - timedelta(days=1))
    q = loc.get("qianzhi") or {}
    r = (q.get("rows") or {}).get(dept_name)
    if not r:
        return None, None
    return last_numeric_cum(ws, r, X_COL + 1)


def resolve_prev_cum(ws, dept_name, row, cum_col, this_monday):
    v, c = last_numeric_cum(ws, row, cum_col)
    if v is not None:
        return v, c
    return prev_week_last_cum(ws, dept_name, this_monday)


def iter_week_headers(ws):
    out = []
    for r in range(1, (ws.max_row or 1) + 1):
        if ws.cell(r, 1).value != "部门":
            continue
        monday = _to_date(ws.cell(r, 5).value)
        if not monday:
            continue
        dlab = str(ws.cell(r, 4).value or "")
        kind = "zuzhuang" if "产出" in dlab else "qianzhi"
        out.append({"row": r, "monday": monday, "kind": kind})
    return out


def last_week_pair(ws):
    hs = iter_week_headers(ws)
    mondays = sorted({h["monday"] for h in hs})
    if not mondays:
        raise RuntimeError("日考核没有任何周块")
    m = mondays[-1]
    try:
        q = next(h for h in hs if h["monday"] == m and h["kind"] == "qianzhi")
        z = next(h for h in hs if h["monday"] == m and h["kind"] == "zuzhuang")
    except StopIteration:
        raise RuntimeError(f"日考核最后一周 {m} 缺少齐料或产出块")
    return {"monday": m, "qianzhi_header": q["row"], "zuzhuang_header": z["row"]}


def _copy_row_style(ws, src, dst, max_col=26):
    ws.row_dimensions[dst].height = ws.row_dimensions[src].height
    for c in range(1, max_col + 1):
        s, d = ws.cell(src, c), ws.cell(dst, c)
        if s.has_style:
            d.font, d.fill, d.border = copy(s.font), copy(s.fill), copy(s.border)
            d.alignment, d.number_format = copy(s.alignment), s.number_format


def _week_index(ws, src_header, new_month):
    lab = str(ws.cell(src_header, 12).value or "")
    n = 1
    m = re.search(r"第(\d+)周", lab)
    if m and not new_month:
        n = int(m.group(1)) + 1
    return n


def _fill_dates(ws, header, monday, week_n, qianzhi=True):
    for i in range(7):
        d = monday + timedelta(days=i)
        ws.cell(header, 5 + i).value = d
        if qianzhi:
            ws.cell(header, 18 + i).value = f"{d.month}/{d.day}前完成套数"
    ws.cell(header, 12).value = f"第{week_n}周累计"


def _copy_header_labels(ws, src, dst, qianzhi, monday, new_month):
    for c in range(1, 5):
        ws.cell(dst, c).value = ws.cell(src, c).value
    if qianzhi:
        for c in (13, 14, 15, 16, 17, 25, 26):
            ws.cell(dst, c).value = ws.cell(src, c).value
    else:
        for c in range(13, 21):
            ws.cell(dst, c).value = ws.cell(src, c).value
    q = ws.cell(dst, 17).value
    if new_month and isinstance(q, str):
        ws.cell(dst, 17).value = re.sub(r"\d+月份", f"{monday.month}月份", q)


def _n_formula(src_val, dst):
    if not isinstance(src_val, str):
        return src_val
    m = _N_TIMES.match(src_val)
    if m:
        n = int(m.group(1)) + 1
        return f"=M{dst}-(D{dst}*{n})"
    return src_val


def _fill_qianzhi_row(ws, src, dst, src_header, new_month):
    name = _normalize_dept(str(ws.cell(src, 1).value or ""))
    for c in range(1, 5):
        ws.cell(dst, c).value = ws.cell(src, c).value
    if name == "小计":
        d_first, d_last = src_header + 1, src_header + 8
        for col in range(4, 13):
            letter = get_column_letter(col)
            ws.cell(dst, col).value = f"=SUM({letter}{d_first}:{letter}{d_last})"
        if new_month:
            ws.cell(dst, 13).value = f"=L{dst}"
        else:
            ws.cell(dst, 13).value = f"=+L{dst}+M{src}"
        return

    ws.cell(dst, 12).value = f"=SUM(E{dst}:K{dst})"
    if new_month:
        ws.cell(dst, 13).value = f"=L{dst}"
    else:
        ws.cell(dst, 13).value = f"=+L{dst}+M{src}"
    ws.cell(dst, 14).value = ws.cell(src, 14).value
    o = ws.cell(src, 15).value
    if isinstance(o, str) and o.startswith("=") and f"D{src}" in o.replace(" ", ""):
        ws.cell(dst, 15).value = f"=D{dst}*21"
    else:
        ws.cell(dst, 15).value = o
    ws.cell(dst, 16).value = f"=+M{dst}/O{dst}"
    ws.cell(dst, 17).value = ws.cell(src, 17).value

    for c in range(R_COL, X_COL + 1):
        ws.cell(dst, c).value = None

    if name in _READY6:
        prev = last_cum_ref(ws, src) or f"R{src}"
        ws.cell(dst, 5).value = f"=R{dst}-{prev}"
        for i in range(6):
            today_c = 19 + i
            prev_c = 18 + i
            ws.cell(dst, 6 + i).value = (
                f"={get_column_letter(today_c)}{dst}-{get_column_letter(prev_c)}{dst}"
            )
    elif name in _TUYIN:
        prev = last_cum_ref(ws, src)
        if prev:
            ws.cell(dst, R_COL).value = f"={prev}+E{dst}"


def _fill_zuzhuang_row(ws, src, dst, src_header, new_month):
    name = _normalize_dept(str(ws.cell(src, 1).value or ""))
    for c in range(1, 5):
        ws.cell(dst, c).value = ws.cell(src, c).value
    if name == "合计":
        d_first, d_last = src_header + 1, src_header + 3
        for col in range(4, 16):
            letter = get_column_letter(col)
            ws.cell(dst, col).value = f"=SUM({letter}{d_first}:{letter}{d_last})"
        ws.cell(dst, 16).value = f"=M{dst}/O{dst}"
        return

    ws.cell(dst, 12).value = f"=SUM(E{dst}:K{dst})"
    if new_month:
        ws.cell(dst, 13).value = f"=L{dst}"
    else:
        ws.cell(dst, 13).value = f"=+L{dst}+M{src}"
    ws.cell(dst, 14).value = _n_formula(ws.cell(src, 14).value, dst)
    ws.cell(dst, 15).value = ws.cell(src, 15).value
    ws.cell(dst, 16).value = f"=M{dst}/O{dst}"
    if name in _OUTPUT:
        ws.cell(dst, 18).value = ws.cell(src, 18).value
        ws.cell(dst, 19).value = ws.cell(src, 19).value
        ws.cell(dst, 20).value = f"=+M{dst}+R{dst}-S{dst}"


def ensure_week_block(ws, target_date):
    """若本周一已有齐料+产出块则原样返回；否则在最后一周后插入 15 行并按行类型重建。"""
    monday = target_date - timedelta(days=target_date.weekday())
    loc = locate_blocks(ws, target_date)
    if loc.get("qianzhi") and loc.get("zuzhuang"):
        return {
            "created": False,
            "monday": loc["qianzhi"]["monday"],
            "qianzhi_header": loc["qianzhi"]["header_row"],
            "zuzhuang_header": loc["zuzhuang"]["header_row"],
        }

    last = last_week_pair(ws)
    src_q = last["qianzhi_header"]
    src_z = last["zuzhuang_header"]
    new_month = monday.month != last["monday"].month
    week_n = _week_index(ws, src_q, new_month)

    n_insert = config.WEEK_QIANZHI_ROWS + config.WEEK_ZUZHUANG_ROWS
    insert_at = src_z + config.WEEK_ZUZHUANG_ROWS
    ws.insert_rows(insert_at, n_insert)

    dst_q = insert_at
    dst_z = insert_at + config.WEEK_QIANZHI_ROWS

    for i in range(config.WEEK_QIANZHI_ROWS):
        _copy_row_style(ws, src_q + i, dst_q + i)
    for i in range(config.WEEK_ZUZHUANG_ROWS):
        _copy_row_style(ws, src_z + i, dst_z + i)

    _copy_header_labels(ws, src_q, dst_q, True, monday, new_month)
    _fill_dates(ws, dst_q, monday, week_n, qianzhi=True)
    _copy_header_labels(ws, src_z, dst_z, False, monday, new_month)
    _fill_dates(ws, dst_z, monday, week_n, qianzhi=False)

    for i in range(1, config.WEEK_QIANZHI_ROWS):
        _fill_qianzhi_row(ws, src_q + i, dst_q + i, dst_q, new_month)
    for i in range(1, config.WEEK_ZUZHUANG_ROWS):
        _fill_zuzhuang_row(ws, src_z + i, dst_z + i, dst_z, new_month)

    return {
        "created": True,
        "monday": monday,
        "qianzhi_header": dst_q,
        "zuzhuang_header": dst_z,
    }
