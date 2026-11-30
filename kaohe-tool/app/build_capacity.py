#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""每日产能更新HLH：四源文件 -> 次日「中宇产能表」。

用法：
  python build_capacity.py \
      --master 中宇产能表20261021.xlsx \
      --qlbg   "QLBG按人员RENA - 欠料.xlsx" \
      --tuyin  "齐套涂印V2 - 邮件.xlsx" \
      --mes    MES.xlsx \
      --out    中宇产能表20261022.xlsx \
      [--no-recalc] [--keep-history-cols]

不传 --out 时，输出到 master 同目录、文件名日期 +1 的「中宇产能表YYYYMMDD.xlsx」。

脚本自动识别日考核块结构（不写死行号），四个源各自按日期汇总后写入新的一列。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date, datetime, time as dt_time, timedelta
from copy import copy
from xml.sax.saxutils import escape

import warnings

import openpyxl
from openpyxl.utils.datetime import to_excel

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------- 常量配置

# 部门 -> 判定「齐套」需同时为空的欠料列（1-based，订单明细侧）
DEPT_COLS = {
    "注塑": (13, 14),
    "注塑（涂装）": (13,),
    "注塑（组装）": (14,),
    "五金（压铸，冲压）": (16, 17),
    "精机": (19, 20),
    "外采": (22, 23, 25, 26, 28, 29, 31, 32, 34, 35, 37, 38, 40, 41, 43, 44),
}
LEAD = {"精机": 5}
LEAD_DEFAULT = 10

# 订单明细列位（1-based）
OD_FIRST_ROW = 3
OD_ORDER, OD_DATE, OD_PN, OD_QTY = 5, 7, 11, 12
# 组合品料号：工单品号以 J / B 开头（如 J6D00141SP、B06678-001）
# 这类不是整套成品，不计产出套数，预计产量必须留空
COMBO_PN_PREFIX = ("J", "B")

# QLBG 列位：工单号在 c8，欠料列相对订单明细右移 4（订单明细 c13 <- QLBG c17）
QLBG_FIRST_ROW = 4
QLBG_ORDER = 8
QLBG_OFFSET = 4

# 齐套涂印 sheet1：涂装日期/齐套、印刷日期/齐套
TUYIN_FIRST_ROW = 10
TUYIN_COLS = (("涂装", 11, 13), ("印刷", 21, 24))

# MES 投产表
MES_SHEET = "投产"
MES_DATE, MES_WC, MES_PLAN, MES_DONE = 1, 3, 11, 15

# 「累计落后套数」= 领先 N 天窗口内仍未完成的套数，记负数
# 用户口径：注塑/五金/外采 提前 10 天（算到 考核日+10，如 10-26 考核 -> 11-05 前的欠料）
#           精机、涂装、印刷 提前 5 天
LAG_LEAD = 10
LAG_LEAD_MAP = {"精机": 5}
LAG_TUYIN_LEAD = 5
LAG_COL = 14               # N 列：累计落后数量

DAY_FIRST_COL = 5      # 日列从 E 列开始
DAY_COUNT = 7          # E..K
CUM_OFFSET = 13        # 累计列 = 日列 + 13

# 新增统计指标列（表内原有内容到 26 列为止，27-29 空闲，不动现有列位）
COL_IMPORT_DAYS = 27       # 实际导入天数
COL_NEED_BY_IMPORT = 28    # 应完成套数 = 实际导入天数 × 每日目标套数
COL_RATE_BY_IMPORT = 29    # 导入达成率 = 完成套数 / 应完成套数

# 排班模式 -> ERP 有数据导入的星期（0=周一 … 6=周日）
# 公司默认双休：周一至周五导入，周六周日无数据
# 单休（周六上班）：周一至周六导入，周日仍无数据
SCHEDULE_WEEKDAYS = {"double": (0, 1, 2, 3, 4), "single": (0, 1, 2, 3, 4, 5)}
SCHEDULE_LABEL = {"double": "双休（周一至周五导入ERP，周六周日不导入）",
                  "single": "单休（周一至周六导入ERP，周日不导入）"}


# ---------------------------------------------------------------- 工具函数

def norm(v):
    """归一化文本：去空白、全角括号/逗号转半角。"""
    if v is None:
        return ""
    s = str(v)
    s = re.sub(r"[\u3000\s]+", "", s)
    return s.replace("（", "(").replace("）", ")").replace("，", ",")


def is_blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def is_combo_pn(v):
    """工单品号以 J/B 开头 = 组合品料号，不计产出套数。"""
    return str(v or "").strip().upper()[:1] in COMBO_PN_PREFIX


def to_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        t = v.strip().replace(",", "")
        if t in ("", "-", "—", "/"):
            return None
        try:
            return int(float(t))
        except ValueError:
            return None
    return None


def to_date(v):
    """兼容 datetime / date / 字符串 / Excel 序列号 / 脏数据。"""
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if 30000 < v < 80000:
            try:
                return (date(1899, 12, 30) + timedelta(days=int(v)))
            except (OverflowError, ValueError):
                return None
        return None
    if isinstance(v, str):
        m = re.match(r"(\d{4})[-/年.](\d{1,2})[-/月.](\d{1,2})", v.strip())
        if m:
            try:
                d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
            # 过滤 MES 的 1900-01-10 之类脏数据
            return d if d.year >= 2000 else None
    return None


def ymd(d):
    return d.strftime("%Y-%m-%d") if d else ""


def file_date(path):
    m = re.search(r"(20\d{6})", os.path.basename(path))
    return datetime.strptime(m.group(1), "%Y%m%d").date() if m else None


# ---------------------------------------------------------------- 读取源

def load_order_rows(master, qlbg_path=None, overlay=None, meta=None, append_after=None,
                    fill_qty_blank=False):
    """读订单明细，返回 [(工单, 上线日期, 预计产量, {列: 值})]，可选 QLBG 覆盖 + 主信息更新 + 新单追加。

    meta：read_qlbg_meta() 的结果，按工单更新 客户交期/上线日期/预计产量；
    append_after：只追加 上线日期 >= 该日期 的新单（None 表示不追加），
                  老的已完工单追加进来会虚增齐套（历史上出过 2 单虚增 2500 的事故）；
    fill_qty_blank：预计产量原来为空时是否用 QLBG 补。默认 False——
                  补空会让 5106 零件单首次进入齐套，每部门约 +2000，实测使用方不接受。
    """
    wb = openpyxl.load_workbook(master, data_only=True)
    ws = wb["订单明细"]
    rows = []
    seen = set()
    for r in range(OD_FIRST_ROW, ws.max_row + 1):
        g = ws.cell(r, OD_ORDER).value
        if is_blank(g):
            continue
        d = to_date(ws.cell(r, OD_DATE).value)
        q = to_int(ws.cell(r, OD_QTY).value)
        pn = ws.cell(r, OD_PN).value
        combo = is_combo_pn(pn)
        if d is None:
            continue
        if combo:
            q = None            # 组合品不计产出套数
        rows.append({"order": str(g).strip(), "d": d, "q": q or 0, "row": r, "new": False,
                     "combo": combo, "qty_was_blank": q is None,
                     "vals": {c: ws.cell(r, c).value for c in range(13, 45)}})
        seen.add(str(g).strip())
    wb.close()

    overlay = overlay if overlay is not None else (read_qlbg(qlbg_path) if qlbg_path else {})
    hit = cleared = 0
    for x in rows:
        ov = overlay.get(x["order"])
        if ov:
            x["vals"].update(ov)
            hit += 1
        elif overlay:
            # 新欠料表里没有这个工单 = 它的欠料已经全部不存在，欠料列必须置空白，
            # 否则底稿里上一天的欠料会残留，这些单永远算不成齐套。
            if any(not is_blank(x["vals"].get(c)) for c in range(13, 45)):
                cleared += 1
            for c in range(13, 45):
                x["vals"][c] = None

    # 订单主信息：客户交期/上线日期/预计产量 以新欠料表为准
    meta_hit = qty_upd = 0
    if meta:
        for x in rows:
            m = meta.get(x["order"])
            if not m:
                continue
            meta_hit += 1
            nd = to_date(m.get(OD_DATE))
            if nd:
                x["d"] = nd
            nq = to_int(m.get(OD_QTY))
            if x.get("combo"):
                nq = None
            if nq is not None and nq != x["q"] and (fill_qty_blank or not x.get("qty_was_blank")):
                x["q"] = nq
                qty_upd += 1

    # 新欠料表里有、订单明细里没有的工单：追加为真新单
    added, skipped_old = 0, []
    if meta and append_after is not None:
        for order, m in meta.items():
            if order in seen:
                continue
            d = to_date(m.get(OD_DATE))
            if d is None or d < append_after:
                skipped_old.append((order, d))
                continue
            _combo = is_combo_pn(m.get(OD_PN))
            rows.append({"order": order, "d": d,
                         "q": 0 if _combo else (to_int(m.get(OD_QTY)) or 0),
                         "row": None, "new": True, "combo": _combo,
                         "vals": {c: (overlay.get(order) or {}).get(c) for c in range(13, 45)}})
            added += 1
    return rows, {"hit": hit, "cleared": cleared, "meta": meta_hit,
                  "qty_upd": qty_upd, "added": added, "skipped_old": skipped_old}


def read_qlbg(path):
    """QLBG sheet2：c8=工单号，c17 起为欠料列 -> 映射到订单明细列 c13 起（偏移 +4）。"""
    if not path or not os.path.exists(path):
        return {}
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["sheet2"] if "sheet2" in wb.sheetnames else wb[wb.sheetnames[0]]
    out = {}
    for r in range(QLBG_FIRST_ROW, ws.max_row + 1):
        g = ws.cell(r, QLBG_ORDER).value
        if is_blank(g):
            continue
        out[str(g).strip()] = {
            c: ws.cell(r, c + QLBG_OFFSET).value for c in range(13, 45)
        }
    wb.close()
    return out


def read_qlbg_meta(path):
    """QLBG 里的订单主信息：客户交期/上线日期/预计产量（以及新增订单要用的整行字段）。

    返回 {工单: {订单明细列: 值}}，列号已是订单明细侧（1-based）。
    QLBG 比订单明细整体右移 3 列（D/E/F/G/H → A/B/C/D/E），预计产量是特例：
    QLBG c16 → 订单明细 c12（中间隔了「计划码」c15）。
    """
    if not path or not os.path.exists(path):
        return {}
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["sheet2"] if "sheet2" in wb.sheetnames else wb[wb.sheetnames[0]]
    out = {}
    for r in range(QLBG_FIRST_ROW, ws.max_row + 1):
        g = ws.cell(r, QLBG_ORDER).value
        if is_blank(g):
            continue
        rec = {}
        for oc in range(1, 12):          # A..K ← QLBG D..N
            rec[oc] = ws.cell(r, oc + 3).value
        rec[OD_QTY] = ws.cell(r, 16).value
        out[str(g).strip()] = rec
    wb.close()
    return out


def read_mes_orders(path):
    """MES 投产表里出现过、且当班完工 > 0 的工单集合（用于「组装投产 = 已投」）。"""
    if not path or not os.path.exists(path):
        return set()
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[MES_SHEET] if MES_SHEET in wb.sheetnames else wb[wb.sheetnames[0]]
    got = set()
    for row in ws.iter_rows(min_row=2, values_only=True):
        g = row[6] if len(row) > 6 else None
        if is_blank(g):
            continue
        try:
            done = float(str(row[14]).replace(",", "").strip() or 0)
        except (TypeError, ValueError):
            done = 0.0
        if done > 0:
            got.add(str(g).strip())
    wb.close()
    return got


def read_tuyin_inbound(path):
    """齐套涂印V2 里的 涂装/印刷 入库日期（按工单）。

    表里有三张「XX 齐套总表」叠在一起，标题行分别是「涂 印 / 涂 装 / 印 刷 齐 套 总 表」，
    每张标题行下一行是表头（C=入库日期、E=工单号）。按标题定位，不写死行号/列号。
    """
    res = {"涂装": {}, "印刷": {}}
    if not path or not os.path.exists(path):
        return res
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["sheet1"] if "sheet1" in wb.sheetnames else wb[wb.sheetnames[0]]
    title_rows = []
    for r in range(1, ws.max_row + 1):
        a = str(ws.cell(r, 1).value or "").replace(" ", "")
        if a.endswith("齐套总表"):
            title_rows.append((r, a))
    for i, (r0, title) in enumerate(title_rows):
        name = "涂装" if "涂装" in title else ("印刷" if "印刷" in title else None)
        if not name:
            continue
        r = r0 + 1
        while r <= ws.max_row:
            a = str(ws.cell(r, 1).value or "").replace(" ", "")
            if a.endswith("齐套总表"):
                break
            g = ws.cell(r, 5).value
            d = to_date(ws.cell(r, 3).value)
            if not is_blank(g) and d:
                k = str(g).strip()
                if k not in res[name] or d < res[name][k]:
                    res[name][k] = d
            r += 1
    wb.close()
    return res


def writeback_overlay(wb, overlay):
    """把 QLBG 欠料写回产物的「订单明细」sheet。

    匹配到的工单：整行欠料按 QLBG 覆盖；
    匹配不到的工单：新欠料表里已经没有这单，说明欠料全清了 —— 必须把 22 个欠料列
    写成空白，否则产物里的「订单明细」还挂着上一天的欠料，与日考核的齐料对不上。
    """
    if not overlay or "订单明细" not in wb.sheetnames:
        return 0, 0, 0, 0
    ws = wb["订单明细"]
    rows = cells = crows = ccells = 0
    for r in range(OD_FIRST_ROW, ws.max_row + 1):
        g = ws.cell(r, OD_ORDER).value
        if is_blank(g):
            continue
        ov = overlay.get(str(g).strip())
        if not ov:
            if any(not is_blank(ws.cell(r, c).value) for c in range(13, 45)):
                crows += 1
                for c in range(13, 45):
                    ws.cell(r, c).value = None
                    ccells += 1
            continue
        rows += 1
        for c, v in ov.items():
            ws.cell(r, c).value = v
            cells += 1
    return rows, cells, crows, ccells


# 订单明细里的过程列（1-based）
OD_SHIP, OD_ONLINE, OD_PQTY = 6, 7, 12      # 客户交期 / 上线日期 / 预计产量
OD_START = 48                                # 组装投产
OD_TZ_IN, OD_YIN_IN = 51, 52                 # 涂装入库 / 印刷入库
OD_LAST_COL = 56


def sync_order_sheet(wb, overlay, meta, mes_orders, inb, append_after, fill_qty_blank=False):
    """订单明细的「信息同步」：主信息更新 + 新单追加 + 已投标记 + 涂装/印刷入库日期。

    与 writeback_overlay 分开，方便各自计数；两者都不动欠料以外的历史内容。
    """
    empty = {"meta": 0, "qty": 0, "date": 0, "appended": 0,
             "tou": 0, "tz_in": 0, "yin_in": 0, "combo": 0, "skipped_old": []}
    if "订单明细" not in wb.sheetnames or not meta:
        return empty
    ws = wb["订单明细"]
    idx = {}
    last = OD_FIRST_ROW - 1
    for r in range(OD_FIRST_ROW, ws.max_row + 1):
        g = ws.cell(r, OD_ORDER).value
        if not is_blank(g):
            idx[str(g).strip()] = r
            last = r

    st = dict(empty)
    st["skipped_old"] = []

    def apply_proc(r, order):
        if order in mes_orders and str(ws.cell(r, OD_START).value or "").strip() != "已投":
            ws.cell(r, OD_START).value = "已投"
            st["tou"] += 1
        dt = inb.get("涂装", {}).get(order)
        if dt and is_blank(ws.cell(r, OD_TZ_IN).value):
            ws.cell(r, OD_TZ_IN).value = datetime(dt.year, dt.month, dt.day)
            st["tz_in"] += 1
        dt = inb.get("印刷", {}).get(order)
        if dt and is_blank(ws.cell(r, OD_YIN_IN).value):
            ws.cell(r, OD_YIN_IN).value = datetime(dt.year, dt.month, dt.day)
            st["yin_in"] += 1

    for order, m in meta.items():
        r = idx.get(order)
        if r is None:
            continue
        st["meta"] += 1
        sd = to_date(m.get(OD_SHIP))
        if sd:
            old = to_date(ws.cell(r, OD_SHIP).value)
            if old != sd:
                ws.cell(r, OD_SHIP).value = datetime(sd.year, sd.month, sd.day)
                st["date"] += 1
        od = to_date(m.get(OD_ONLINE))
        if od:
            old = to_date(ws.cell(r, OD_ONLINE).value)
            if old != od:
                ws.cell(r, OD_ONLINE).value = datetime(od.year, od.month, od.day)
                st["date"] += 1
        nq = to_int(m.get(OD_QTY))
        if nq is not None:
            oq = to_int(ws.cell(r, OD_PQTY).value)
            if oq != nq and (fill_qty_blank or oq is not None):
                ws.cell(r, OD_PQTY).value = nq
                st["qty"] += 1

    # 组合品料号（工单品号 J/B 开头）不计产出套数，预计产量必须留空
    for r in range(OD_FIRST_ROW, last + 1):
        if is_blank(ws.cell(r, OD_ORDER).value):
            continue
        if is_combo_pn(ws.cell(r, OD_PN).value) and not is_blank(ws.cell(r, OD_PQTY).value):
            ws.cell(r, OD_PQTY).value = None
            st["combo"] += 1

    # 已投 / 涂装印刷入库 不依赖欠料表：订单明细全部行都要按 MES、齐套涂印 判断
    for r in range(OD_FIRST_ROW, last + 1):
        g = ws.cell(r, OD_ORDER).value
        if is_blank(g):
            continue
        apply_proc(r, str(g).strip())

    # 追加真新单：整行照抄 QLBG + 欠料 + 过程标记
    style_row = last if last >= OD_FIRST_ROW else None
    for order, m in meta.items():
        if order in idx:
            continue
        od = to_date(m.get(OD_ONLINE))
        if append_after is not None and (od is None or od < append_after):
            st["skipped_old"].append((order, od))
            continue
        last += 1
        if style_row:
            for c in range(1, OD_LAST_COL + 1):
                ws.cell(last, c)._style = copy(ws.cell(style_row, c)._style)
        for c in range(1, 12):
            v = m.get(c)
            if isinstance(v, datetime):
                v = datetime(v.year, v.month, v.day)
            ws.cell(last, c).value = v
        ws.cell(last, OD_ORDER).value = order
        ws.cell(last, OD_PQTY).value = None if is_combo_pn(m.get(OD_PN)) else to_int(m.get(OD_QTY))
        ov = overlay.get(order) or {}
        for c in range(13, 45):
            ws.cell(last, c).value = ov.get(c)
        apply_proc(last, order)
        idx[order] = last
        st["appended"] += 1
    return st


def _detect_tuyin_cols(ws):
    """按表头文字定位涂装/印刷的「日期列 + 齐套数列」，找不到则退回 TUYIN_COLS。

    源表布局变过：旧版涂装齐套在 N(c14)、印刷日期在 c20；2026-10 起的导出变成
    涂装齐套 M(c13)、印刷日期 U(c21)、印刷齐套 X(c24)。硬编码必然失效，故用表头探测。
    """
    want = {
        "涂装": ("涂装转料至仓库日期", "涂装齐套"),
        "印刷": ("印刷转料至仓库日期", "印刷齐套"),
    }
    found = {}
    max_r = min(ws.max_row, 20)
    max_c = min(ws.max_column, 60)
    for r in range(1, max_r + 1):
        for c in range(1, max_c + 1):
            v = ws.cell(r, c).value
            if not isinstance(v, str):
                continue
            s = v.strip()
            for name, (dh, vh) in want.items():
                if name in found or s != dh:
                    continue
                for cc in range(c + 1, max_c + 1):
                    vv = ws.cell(r, cc).value
                    if isinstance(vv, str) and vv.strip().startswith(vh):
                        found[name] = (c, cc)
                        break
    return [(name, found[name][0], found[name][1]) if name in found
            else (name, d, v) for name, d, v in TUYIN_COLS]


def load_tuyin(path):
    """齐套涂印：按转料日期汇总涂装/印刷齐套数。"""
    if not path or not os.path.exists(path):
        return {}, "缺少齐套涂印源文件"
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["sheet1"] if "sheet1" in wb.sheetnames else wb[wb.sheetnames[0]]
    cols = _detect_tuyin_cols(ws)
    agg = {"涂装": {}, "印刷": {}}
    for r in range(TUYIN_FIRST_ROW, ws.max_row + 1):
        for name, dcol, vcol in cols:
            d = to_date(ws.cell(r, dcol).value)
            v = to_int(ws.cell(r, vcol).value)
            if d and v is not None:
                agg[name][d] = agg[name].get(d, 0) + v
    wb.close()
    return agg, ""


def last_cum_before(ws_data, row, before_col, max_back=DAY_COUNT + 1):
    """往前找最近一个「有累计值」的列，返回 (列号, 值)，找不到返回 (None, None)。

    周六周日 ERP 不录数时上一列累计是空的（如 10-24 整列空缺），
    此时基准必须回溯到上一个真正有累计值的日期，
    否则「当日值 = 本列累计 − 空 」会虚增成整段累计。
    `ws_data` 必须是 data_only=True 的读本：写本能读到公式字符串，转不出数值。
    """
    first_cum = DAY_FIRST_COL + CUM_OFFSET      # 累计区首列，别扫进 L/M 等派生列
    lo = max(first_cum, before_col - max_back)
    for cc in range(before_col - 1, lo - 1, -1):
        v = to_int(ws_data.cell(row, cc).value)
        if v is not None:
            return cc, v
    return None, None


def prev_cum_across(ws_data, blocks, bi, name_key, cum_col):
    """取「上一个真正有累计值」的列，必要时跨到前一个齐料块。

    返回 (列号, 值, 行号, 日期)。行号与当前块不同时要跨行引用：新周块首列在本块内
    一个历史值都没有，基准只能回到上一周块同部门行的最后一天。
    日期用于算「本列覆盖了哪几个 ERP 导入日」（周末归下周一的可追溯依据）。
    """
    def _date_of(blk, col):
        i = col - DAY_FIRST_COL - CUM_OFFSET
        return blk["dates"][i] if 0 <= i < len(blk["dates"]) else None

    b = blocks[bi]
    r = b["rows"].get(name_key)
    if r is not None:
        col, val = last_cum_before(ws_data, r, cum_col)
        if val is not None:
            return col, val, r, _date_of(b, col)
    after_last = DAY_FIRST_COL + CUM_OFFSET + DAY_COUNT      # 累计区末列之后
    for k in range(bi - 1, -1, -1):
        blk = blocks[k]
        if blk["kind"] != "ready":
            continue
        rr = blk["rows"].get(name_key)
        if rr is None:
            continue
        col, val = last_cum_before(ws_data, rr, after_last)
        if val is not None:
            return col, val, rr, _date_of(blk, col)
    return None, None, None, None


def erp_import_dates(ws_data, blocks, row_key, year, month, upto=None, extra=()):
    """当月「ERP 实际导入日」集合：以该部门齐料行累计列有值为准。

    注塑/五金/精机/外采 的完成套数取自 ERP 欠料报告，只有导入那天才有新的累计，
    所以「累计列非空」就是「那天有导入」。用累计列而非日列判断：
    日列存的是公式，写本里读出来是字符串，会被误判成有数据。
    `extra` 用于补上本次刚写入、源表里还没有的日期。
    """
    out = set()
    if upto is not None:
        out |= {d for d in extra if d and d <= upto}
    else:
        out |= {d for d in extra if d}
    for blk in blocks:
        if blk["kind"] != "ready":
            continue
        r = blk["rows"].get(row_key)
        if r is None:
            continue
        for i, d in enumerate(blk["dates"]):
            if d is None or d.year != year or d.month != month:
                continue
            if upto is not None and d > upto:
                continue
            if not is_blank(ws_data.cell(r, DAY_FIRST_COL + i + CUM_OFFSET).value):
                out.add(d)
    return out


def covered_import_dates(prev_day, cur_day, schedule):
    """本列表头覆盖了哪几个 ERP 导入日：上一个有累计的日期之后，到本列日期为止。

    双休时周六周日不导入，它们的量自然落在下一个周一那列 —— 这就是
    「周六、周日数量统一累计到下周一」的实现方式，并把覆盖范围显式记下来以便追溯。
    """
    if cur_day is None:
        return []
    allowed = SCHEDULE_WEEKDAYS.get(schedule, SCHEDULE_WEEKDAYS["double"])
    start = (prev_day + timedelta(days=1)) if prev_day else cur_day
    out, d = [], start
    while d <= cur_day:
        if d.weekday() in allowed:
            out.append(d)
        d += timedelta(days=1)
    return out


def weekend_in(prev_day, cur_day):
    """本列的量里是否含周末（周六/周日）的增量。

    注意要看「基准日到本列日」的原始区间，不能在 covered_import_dates 的结果里找：
    那个集合已经把周末过滤掉了，永远找不到。
    """
    if prev_day is None or cur_day is None:
        return []
    out, d = [], prev_day + timedelta(days=1)
    while d <= cur_day:
        if d.weekday() >= 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def write_import_stats(kb, b, ws_data, blocks, schedule, new_day, extra_dates, result, limit=None):
    """写 27-29 列：实际导入天数 / 应完成套数 / 导入达成率（按 ERP 实际导入天数口径）。

    `limit` 是统计截止日，默认取 new_day；补录场景下应传表内最新有数据的日期，
    否则 27-29 列会停在补录日、与表里最新那一天的口径对不上。
    """
    hdr = b["header"]
    kb.cell(hdr, COL_IMPORT_DAYS).value = "实际导入天数"
    kb.cell(hdr, COL_NEED_BY_IMPORT).value = "应完成套数(按导入天数)"
    kb.cell(hdr, COL_RATE_BY_IMPORT).value = "导入达成率"
    # 块内行名是 norm 过的（半角括号），result["齐料"] 用的是原始全角名，必须先建映射
    name_map = {norm(k): k for k in result["齐料"]}
    stats = {}
    for name_norm, r in b["rows"].items():
        label = str(kb.cell(r, 1).value or "").strip()
        if label in ("小计", "部门") or not label:
            continue
        orig = name_map.get(name_norm)
        if orig is None:
            continue
        days_set = erp_import_dates(ws_data, blocks, name_norm, new_day.year, new_day.month,
                                    upto=(new_day if limit is None else limit), extra=extra_dates)
        days = len(days_set)
        tgt = to_int(ws_data.cell(r, 4).value) or 0
        cum = result["齐料"][orig]["累计"]
        if cum is None:
            # 周末列齐料留空：27-29 指标维持上一个导入日的口径，不重算
            continue
        need = days * tgt
        kb.cell(r, COL_IMPORT_DAYS).value = days
        kb.cell(r, COL_IMPORT_DAYS).number_format = "0"
        kb.cell(r, COL_NEED_BY_IMPORT).value = need
        kb.cell(r, COL_NEED_BY_IMPORT).number_format = "#,##0"
        kb.cell(r, COL_RATE_BY_IMPORT).value = (round(cum * 1.0 / need, 4) if need else None)
        kb.cell(r, COL_RATE_BY_IMPORT).number_format = "0.0%"
        stats[orig] = {"完成套数": cum, "实际导入天数": days, "每日目标": tgt,
                       "应完成(按导入天数)": need,
                       "导入达成率": round(cum * 1.0 / need, 4) if need else None,
                       "日均完成": round(cum * 1.0 / days, 1) if days else None,
                       "导入日": [ymd(d) for d in sorted(days_set)]}
    result["导入天数口径"] = {"排班": schedule, "说明": SCHEDULE_LABEL.get(schedule, ""),
                          "明细": stats}
    return stats


def output_workdays(ws, blocks, row_key, year, month):
    """数日考核产出块里该车间当月有产出数字的天数（使用方口径：上班多少天乘目标）。

    `row_key` 是行名（已 norm），不能用单一行号：SP/BC/LP 在每个周块里的行号不同
    （10 月实测 12/27/42），拿一个行号去读别的块会串到别的部门行上。
    `ws` 必须是 data_only=True 的读本：日格若存公式，写本读出来是字符串会被误判成有数字。
    """
    n = 0
    for blk in blocks:
        if blk.get("kind") != "output":
            continue
        r = blk["rows"].get(row_key)
        if r is None:
            continue
        for i, d in enumerate(blk["dates"]):
            if d is None or d.year != year or d.month != month:
                continue
            v = ws.cell(r, DAY_FIRST_COL + i).value
            if not is_blank(v):
                n += 1
    return n
    return n


def mes_workdays(path, year, month, upto=None):
    """MES 投产表里各车间当月真正上过班（有投产记录）的日期集合 -> {"SP": {...}, ...}。"""
    if not path or not os.path.exists(path):
        return {}
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[MES_SHEET] if MES_SHEET in wb.sheetnames else wb[wb.sheetnames[0]]
    out = {"SP": set(), "BC": set(), "LP": set()}
    for row in ws.iter_rows(min_row=2, values_only=True):
        d = to_date(row[0] if len(row) > 0 else None)
        if d is None or d.year != year or d.month != month:
            continue
        if upto is not None and d > upto:
            continue
        wc = str(row[2] if len(row) > 2 else "").upper()
        key = "SP" if "SP成品" in wc else ("BC" if ("BC" in wc and "线" in wc) else ("LP" if ("LP" in wc and "线" in wc) else None))
        if key:
            out[key].add(d)
    wb.close()
    return out


def load_mes(path):
    """MES 投产：按 生产日期 × 车间(SP/BC/LP) 汇总 计划数量 / 当班完工。"""
    if not path or not os.path.exists(path):
        return {}, "缺少 MES 源文件"
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[MES_SHEET] if MES_SHEET in wb.sheetnames else wb[wb.sheetnames[0]]
    agg = {}
    for r in range(2, ws.max_row + 1):
        d = to_date(ws.cell(r, MES_DATE).value)
        if not d:
            continue
        wc = str(ws.cell(r, MES_WC).value or "").upper()
        if "SP成品" in wc:
            dep = "SP"
        elif "BC" in wc and "线" in wc:
            dep = "BC"
        elif "LP" in wc and "线" in wc:
            dep = "LP"
        else:
            continue
        a = agg.setdefault((d, dep), {"plan": 0, "done": 0, "rows": 0})
        a["plan"] += to_int(ws.cell(r, MES_PLAN).value) or 0
        a["done"] += to_int(ws.cell(r, MES_DONE).value) or 0
        a["rows"] += 1
    wb.close()
    return agg, ""


def _mes_dep_of(wc):
    """MES 工作中心 → SP/BC/LP，无匹配返回 None。"""
    wc = str(wc or "").upper()
    if "SP成品" in wc:
        return "SP"
    if "BC" in wc and "线" in wc:
        return "BC"
    if "LP" in wc and "线" in wc:
        return "LP"
    return None


def load_mes_month(path, year, month, upto=None):
    """MES 投产表：当月按车间累计 [计划数量, 当班完工]，作为「组装投产/月累计产出数据」数据源。

    口径（2026-11-25 定稿）：产出块 M 列（月累计产出数据）直接写当月「当班完工」累计，
    与历史 M 列公式链（=本周L累计+上一块M）口径一致；upto 之后的日期不计。
    """
    if not path or not os.path.exists(path):
        return {}, "缺少 MES 源文件"
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[MES_SHEET] if MES_SHEET in wb.sheetnames else wb[wb.sheetnames[0]]
    agg = {}
    for r in range(2, ws.max_row + 1):
        d = to_date(ws.cell(r, MES_DATE).value)
        if not d or d.year != year or d.month != month or (upto and d > upto):
            continue
        dep = _mes_dep_of(ws.cell(r, MES_WC).value)
        if not dep:
            continue
        a = agg.setdefault(dep, {"plan": 0, "done": 0})
        a["plan"] += to_int(ws.cell(r, MES_PLAN).value) or 0
        a["done"] += to_int(ws.cell(r, MES_DONE).value) or 0
    wb.close()
    return agg, ""


def load_mes_inbound(path, year, month):
    """MES「入库汇总」透视表：当月各组装车间入库累计（组装入库 S 列数据源，2026-11-25 定稿）。

    表头在第2行：行标签 | BC组装车间 | LP组装车间 | SP组装车间 | 总计；末行为「总计」。
    只统计 year-month 内的日期行（含补报：MES 文件里的透视随补报更新）。
    返回 ({dep: 累计}, 透视最后日期, 错误信息)。
    """
    if not path or not os.path.exists(path):
        return {}, None, "缺少 MES 源文件"
    wb0 = openpyxl.load_workbook(path, read_only=True)
    has_sheet = "入库汇总" in wb0.sheetnames
    wb0.close()
    if not has_sheet:
        return {}, None, "MES 里没有「入库汇总」sheet"
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["入库汇总"]
    hdr_row = None
    for r in range(1, min(8, ws.max_row + 1)):
        if norm(ws.cell(r, 1).value) == "行标签":
            hdr_row = r
            break
    if hdr_row is None:
        wb.close()
        return {}, None, "「入库汇总」未找到表头行（应含「行标签」）"
    col = {}
    for c in range(2, ws.max_column + 1):
        h = norm(ws.cell(hdr_row, c).value)
        if h.startswith("BC"):
            col["BC"] = c
        elif h.startswith("LP"):
            col["LP"] = c
        elif h.startswith("SP"):
            col["SP"] = c
    cum, last = {}, None
    for r in range(hdr_row + 1, ws.max_row + 1):
        lab = ws.cell(r, 1).value
        if lab is None or norm(lab) in ("总计", "合计"):
            continue
        d = to_date(lab)
        if not d or d.year != year or d.month != month:
            continue
        if last is None or d > last:
            last = d
        for dep, c in col.items():
            v = ws.cell(r, c).value
            if isinstance(v, (int, float)):
                cum[dep] = cum.get(dep, 0) + int(v)
    wb.close()
    if not cum:
        return {}, last, f"「入库汇总」透视里没有 {year}-{month:02d} 的数据"
    return cum, last, ""


# ---------------------------------------------------------------- 解析日考核

def parse_blocks(ws):
    """找出所有 A 列 == '部门' 的块，并归类为 ready(齐料) / output(产出) / other。"""
    grid = ws
    heads = []
    for r in range(1, ws.max_row + 1):
        if norm(ws.cell(r, 1).value) == "部门":
            heads.append(r)

    blocks = []
    for idx, h in enumerate(heads):
        end = heads[idx + 1] if idx + 1 < len(heads) else ws.max_row + 1
        # 一个块最多 12 行（齐料 10 行 / 产出 5 行），防止把表尾辅助区并进来
        end = min(end, h + 13)
        rows, order = {}, []
        total_row = subtotal_row = None
        for r in range(h + 1, end):
            nm = norm(ws.cell(r, 1).value)
            if not nm or nm in ("合计", "小计", "部门"):
                # 合计/小计行单独记行号（不进 rows，避免污染逐行逻辑），
                # 配套套数公式、产出块合计列都要用
                if nm == "合计" and total_row is None:
                    total_row = r
                elif nm == "小计" and subtotal_row is None:
                    subtotal_row = r
                continue
            if nm not in rows:
                rows[nm] = r
                order.append(nm)
        dates = [to_date(ws.cell(h, DAY_FIRST_COL + i).value) for i in range(DAY_COUNT)]
        # 用「第一行」判定块类型：齐料块首行是注塑/五金，产出块首行是 SP/BC/LP 组装
        first = order[0] if order else ""
        if first.startswith(("SP", "BC", "LP")) or "组装" in first:
            kind = "output"
        elif first.startswith(("注塑", "五金", "精机", "外采")):
            kind = "ready"
        else:
            kind = "other"
        blocks.append({"header": h, "rows": rows, "order": order,
                       "dates": dates, "kind": kind,
                       "total_row": total_row, "subtotal_row": subtotal_row})
    return blocks


def last_filled_day(ws, blocks):
    """返回 (块索引, 日索引, 日期)：最后一个齐料块里最后一个有数值的日列。"""
    for bi in range(len(blocks) - 1, -1, -1):
        b = blocks[bi]
        if b["kind"] != "ready":
            continue
        for di in range(DAY_COUNT - 1, -1, -1):
            for nm, r in b["rows"].items():
                if to_int(ws.cell(r, DAY_FIRST_COL + di).value) not in (None, 0):
                    return bi, di, b["dates"][di]
    return None, None, None


def last_cum_day(ws, blocks):
    """最后一个「有累计值」的齐料日日期；找不到返回 None。

    基准只看累计列：累计是脚本写进去的纯数值，而日列是「=本列累计-上一列累计」
    这类公式。产物在没有 Excel 的容器里生成后没有公式缓存值，若拿它当第二天的底稿，
    读日列全是 None（`last_filled_day` 会以为那天没写过），于是每天重复写同一列。

    这是 2026-11-10 接列热修（2.0.2）的口径：自动接列必须从累计列出发，
    再跳到下一个 ERP 导入日，不能机械取「最后一个有数值的日列 + 1」。
    """
    first_cum = DAY_FIRST_COL + CUM_OFFSET
    for bi in range(len(blocks) - 1, -1, -1):
        b = blocks[bi]
        if b["kind"] != "ready":
            continue
        for di in range(DAY_COUNT - 1, -1, -1):
            col = first_cum + di
            for nm, r in b["rows"].items():
                if nm == "小计":
                    continue
                if to_int(ws.cell(r, col).value) is not None:
                    return b["dates"][di]
    return None


def find_ready_date(blocks, want):
    """在所有齐料块里按日期找列，返回 (块索引, 日索引, 日期)；找不到返回 None。"""
    if want is None:
        return None
    for i, blk in enumerate(blocks):
        if blk["kind"] != "ready":
            continue
        for j, d in enumerate(blk["dates"]):
            if d == want:
                return i, j, d
    return None


def next_import_day(day, schedule):
    """day 之后（不含）第一个 ERP 导入日：按排班跳过周六/周日。"""
    d = day + timedelta(days=1)
    for _ in range(14):
        if d.weekday() in SCHEDULE_WEEKDAYS[schedule]:
            return d
        d += timedelta(days=1)
    return d


# ---------------------------------------------------------------- 计算

def calc_ready(rows, target, depts):
    """齐料累计：上线日期 <= target + lead，且该部门欠料列全空。"""
    out = {}
    for name in depts:
        cols = DEPT_COLS[name]
        lead = LEAD.get(name, LEAD_DEFAULT)
        lim = target + timedelta(days=lead)
        s = 0
        for x in rows:
            if x["d"] > lim:
                continue
            if all(is_blank(x["vals"].get(c)) for c in cols):
                s += x["q"]
        out[name] = {"cum": s, "lead": lead, "limit": ymd(lim)}
    return out


# ---------------------------------------------------------------- 写回

def calc_lag(rows, target, depts, lag_lead=None):
    """累计落后套数：考核日往后 lead 天内要齐套、却还没齐套的订单套数（返回正数，写负号）。

    口径（使用方）：提前 10 天 = 算到 考核日+10 的欠料（10-26 考核 → 上线 ≤ 11-05）。
    """
    base = lag_lead if lag_lead is not None else LAG_LEAD
    out = {}
    for name in depts:
        cols = DEPT_COLS[name]
        lead = LAG_LEAD_MAP.get(name, base)
        lim = target + timedelta(days=lead)      # 上线日期 <= 考核日 + 提前期 才算"该齐套"
        s = 0
        cnt = 0
        for x in rows:
            if x["d"] > lim:
                continue
            if not all(is_blank(x["vals"].get(c)) for c in cols):
                s += x["q"]
                cnt += 1
        out[name] = {"lag": s, "count": cnt, "lead": lead, "deadline": ymd(lim)}
    return out


def calc_lag_tuyin(rows, target, inb, lead=None):
    """涂装/印刷没有欠料列，按「是否已出现在齐套涂印的总表里」判断未完成。"""
    lead = LAG_TUYIN_LEAD if lead is None else lead
    lim = target + timedelta(days=lead)
    out = {}
    for name in ("涂装", "印刷"):
        done = inb.get(name) or {}
        s = 0
        cnt = 0
        for x in rows:
            if x["d"] > lim or x["order"] in done:
                continue
            s += x["q"]
            cnt += 1
        out[name] = {"lag": s, "count": cnt, "lead": lead, "deadline": ymd(lim)}
    return out


def z_formula(ws, blk, r, label, ref, out_ref, scan_from):
    """生成「配套套数（扣除投入）」Z 列公式。

    两种口径（2026-11-25 用户定稿，8 个值逐一核对通过）：
    - 一般 7 行：`= {本行累计格} − $M${产出块合计行}`（扣三个组装的月累计产出合计）
    - 注塑（涂装）行：**统一公式之外「还需减去涂装这个套数」**，
      即 `= {本行累计格} − $M${产出块合计行} − $Z${涂装行}`。
      业务含义：注塑（涂装）给涂装供毛胚，除扣组装投入外，还要再扣涂装行的配套套数。
      20261125 表实测：235482 − 128329 − 22748 = 84405。
      历史老公式 `=W3-W8` / `=V18-V23`（本行累计 − 涂装行累计）与之**恒等**
      （因 S涂装 = M合计 + Z涂装，展开后 M合计相消），但口径表述以本公式为准。
    """
    n = norm(label)
    # 兼容「注塑(涂装)」「注塑（涂装）」「注塑涂装」等写法，且排除「注塑(组装)」
    is_tz_injection = n.startswith("注塑") and "涂装" in n and "组装" not in n
    if is_tz_injection and out_ref:
        tz = blk["rows"].get(norm("涂装"))
        if tz:
            return f"={ref}-{out_ref}-$Z${tz}"
    return f"={ref}-{out_ref}" if out_ref else None


def write_rate_and_match(ws, blk, out_blk, cum_col):
    """订单完成率 = 当日前完成套数 / 当月排产订单数；配套套数 = 当日完成套数 − 组装月累计产出合计（M列合计行）。

    完成套数取"最近一个有值的累计列"（涂装/印刷当天没数据时自动往前推一天）。
    配套套数（2026-11-25 定稿）：一般行 = {累计列}{行} − $M${产出块合计行}；
    注塑（涂装）行 = {累计列}{行} − $M${产出块合计行} − $Z${涂装行}
    （统一公式之外「还需减去涂装这个套数」，见 z_formula）。
    历史版本曾生成 =S107-$M$117+$M$118+$M$119（只有首项取负，BC/LP 反被加上），已修复。
    """
    from openpyxl.utils import get_column_letter as _L
    # 排产订单数：块内第一个有值的 Q 列
    q_row = None
    for name_norm, r in blk["rows"].items():
        v = to_int(ws.cell(r, 17).value)
        if v:
            q_row = r
            break
    # 组装月累计产出合计：优先用产出块「合计」行；没有合计行时三项全部取负
    out_rows = [r for n, r in (out_blk or {}).get("rows", {}).items()
                if str(ws.cell(r, 1).value or "").startswith(("SP", "BC", "LP"))]
    total_row = (out_blk or {}).get("total_row")
    out_ref = None
    if total_row:
        out_ref = f"$M${total_row}"
    elif len(out_rows) >= 3:
        out_ref = "-".join(f"$M${r}" for r in out_rows[:3])   # =S-$M$1-$M$2-$M$3，三项全减

    for name_norm, r in blk["rows"].items():
        label = str(ws.cell(r, 1).value or "").strip()
        if label in ("小计", "部门") or not label:
            continue
        last = None
        for cc in range(cum_col, cum_col - DAY_COUNT - 1, -1):
            if not is_blank(ws.cell(r, cc).value):
                last = cc
                break
        if last is None:
            continue
        ref = f"{_L(last)}{r}"
        if q_row:
            ws.cell(r, 25).value = f"={ref}/${_L(17)}${q_row}"
        zf = z_formula(ws, blk, r, label, ref, out_ref, cum_col)
        if zf:
            ws.cell(r, 26).value = zf


def write_audit_sheet(wb, info):
    """写「统计口径」sheet：记录本次计算的排班模式、导入天数、源文件与覆盖日期，保证可追溯。"""
    title = "统计口径"
    if title in wb.sheetnames:
        del wb[title]
    ws = wb.create_sheet(title)
    ws.column_dimensions["A"].width = 18
    for col in "BCDEFGH":
        ws.column_dimensions[col].width = 16

    r = 1
    ws.cell(r, 1).value = "产能统计口径与追溯"
    ws.cell(r, 1).font = openpyxl.styles.Font(bold=True, size=13)
    r += 2
    for k, v in info.get("基本信息", {}).items():
        ws.cell(r, 1).value = k
        ws.cell(r, 1).font = openpyxl.styles.Font(bold=True)
        ws.cell(r, 2).value = v
        r += 1

    depts = info.get("部门", [])
    if depts:
        r += 1
        ws.cell(r, 1).value = "各部门完成套数（按 ERP 实际导入天数）"
        ws.cell(r, 1).font = openpyxl.styles.Font(bold=True, size=12)
        r += 1
        heads = ["部门", "完成套数", "实际导入天数", "每日目标", "应完成(按导入天数)",
                 "导入达成率", "日均完成", "导入日"]
        for i, h in enumerate(heads, 1):
            c = ws.cell(r, i)
            c.value = h
            c.font = openpyxl.styles.Font(bold=True)
            c.fill = openpyxl.styles.PatternFill("solid", fgColor="DDEBF7")
        r += 1
        for d in depts:
            ws.cell(r, 1).value = d.get("部门")
            # 本工作簿的默认样式带日期格式，数值列必须显式指定格式，否则会显示成 1900-xx-xx
            c2 = ws.cell(r, 2)
            c2.value = d.get("完成套数")
            c2.number_format = "#,##0"
            c3 = ws.cell(r, 3)
            c3.value = d.get("实际导入天数")
            c3.number_format = "0"
            c4 = ws.cell(r, 4)
            c4.value = d.get("每日目标")
            c4.number_format = "#,##0"
            c5 = ws.cell(r, 5)
            c5.value = d.get("应完成")
            c5.number_format = "#,##0"
            c6 = ws.cell(r, 6)
            c6.value = d.get("导入达成率")
            c6.number_format = "0.00%"
            c7 = ws.cell(r, 7)
            c7.value = d.get("日均完成")
            c7.number_format = "#,##0.0"
            ws.cell(r, 8).value = d.get("导入日")
            r += 1

    cover = info.get("覆盖明细", [])
    if cover:
        r += 1
        ws.cell(r, 1).value = "本次新列覆盖的导入日（周末量归到下一个导入日）"
        ws.cell(r, 1).font = openpyxl.styles.Font(bold=True, size=12)
        r += 1
        for i, h in enumerate(["部门", "本列表头", "覆盖导入日", "其中周末", "当日套数"], 1):
            c = ws.cell(r, i)
            c.value = h
            c.font = openpyxl.styles.Font(bold=True)
            c.fill = openpyxl.styles.PatternFill("solid", fgColor="DDEBF7")
        r += 1
        for d in cover:
            ws.cell(r, 1).value = d.get("部门")
            ws.cell(r, 2).value = d.get("本列表头")
            ws.cell(r, 3).value = d.get("覆盖导入日")
            ws.cell(r, 4).value = d.get("其中周末")
            c5 = ws.cell(r, 5)
            c5.value = d.get("当日套数")
            c5.number_format = "#,##0"
            r += 1

    show = info.get("直展", [])
    if show:
        r += 1
        ws.cell(r, 1).value = "涂装/印刷/组装（由 MES 或手工报表直接展示，不做导入天数口径）"
        ws.cell(r, 1).font = openpyxl.styles.Font(bold=True, size=12)
        r += 1
        for i, h in enumerate(["部门", "当日", "来源", "备注"], 1):
            c = ws.cell(r, i)
            c.value = h
            c.font = openpyxl.styles.Font(bold=True)
            c.fill = openpyxl.styles.PatternFill("solid", fgColor="DDEBF7")
        r += 1
        for d in show:
            ws.cell(r, 1).value = d.get("部门")
            c2 = ws.cell(r, 2)
            c2.value = d.get("当日")
            c2.number_format = "#,##0"
            ws.cell(r, 3).value = d.get("来源")
            ws.cell(r, 4).value = d.get("备注")
            r += 1

    notes = info.get("说明", [])
    if notes:
        r += 1
        ws.cell(r, 1).value = "口径说明"
        ws.cell(r, 1).font = openpyxl.styles.Font(bold=True, size=12)
        r += 1
        for n in notes:
            ws.cell(r, 1).value = n
            r += 1
    return ws


def excel_recalc(path):
    """用 Excel COM 重算并保存（openpyxl 保存会丢公式缓存值）。"""
    ps = (
        "$ErrorActionPreference='Stop';"
        f"$p='{path}';"
        "$x=New-Object -ComObject Excel.Application;$x.Visible=$false;$x.DisplayAlerts=$false;"
        "try{$w=$x.Workbooks.Open($p);$x.CalculateFullRebuild();$w.Save();$w.Close($false);"
        "Write-Output 'OK'}finally{$x.Quit();"
        "[System.Runtime.Interopservices.Marshal]::ReleaseComObject($x)|Out-Null;[GC]::Collect()}"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, text=True, timeout=300)
        return "OK" in (r.stdout or "")
    except Exception:
        return False


# ---------------------------------------------------------------- 日格底纹 + 公式缓存

FILL_OK = "FFFFFF00"   # 当日值 ≥ 每日目标套数
FILL_NG = "FFFF0000"   # 未达标


def fill_by_target(cell, value, target):
    """按「当日值 ≥ 每日目标套数」给日格上黄/红底纹；无值/目标无效时不动。"""
    try:
        v = float(value)
        t = float(target)
    except (TypeError, ValueError):
        return False
    cell.fill = openpyxl.styles.PatternFill(
        "solid", fgColor=(FILL_OK if v >= t else FILL_NG))
    return True


def target_of(ws_v, row):
    return to_int(ws_v.cell(row, 4).value)


def backfill_day_fills(kb, kb_v, blocks):
    """把日列里「有数值但无黄/红底纹」的部门格补齐；已有底色不动。

    覆盖两类场景：本次新写的日列，以及底稿里历史列漏色的格。
    """
    n = 0
    for blk in blocks:
        for _name, row in blk["rows"].items():
            proj = norm(kb.cell(row, 2).value)
            if proj not in ("配套数量", "产出数量"):
                continue
            target = target_of(kb_v, row)
            if target is None:
                continue
            for di in range(DAY_COUNT):
                cell = kb.cell(row, DAY_FIRST_COL + di)
                if cell.fill is not None and cell.fill.patternType == "solid":
                    continue
                v = to_int(kb_v.cell(row, DAY_FIRST_COL + di).value)
                if v is None:
                    continue
                if fill_by_target(cell, v, target):
                    n += 1
    return n


# 本工作簿只用到：单元格引用、+ - * / &、括号、SUM(区域)。
_RANGE_RE = re.compile(r"^\$?([A-Z]{1,3})\$?(\d+):\$?([A-Z]{1,3})\$?(\d+)")
_CELLREF_RE = re.compile(r"^\$?([A-Z]{1,3})\$?(\d+)")
_FUNC_RE = re.compile(r"^([A-Za-z]+)\(")
_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)?(?:[eE][+-]?\d+)?")


class _DivZero(Exception):
    pass


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _col_number(letters):
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _excel_serial(v):
    if isinstance(v, (datetime, date, dt_time)):
        return float(to_excel(v))
    return v


class _FormulaParser:
    """算术公式解析器；每次实例化，避免递归求值时状态互相覆盖。"""

    def __init__(self, ev, text):
        self.ev = ev
        self.s = text
        self.i = 0

    def peek(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1
        return self.s[self.i] if self.i < len(self.s) else ""

    def eat(self, ch):
        if self.peek() == ch:
            self.i += 1
            return True
        return False

    def parse(self):
        v = self.concat()
        if self.peek():
            raise ValueError("trailing %r" % self.s[self.i:])
        return v

    def concat(self):
        left = self.add()
        while self.peek() == "&":
            self.i += 1
            right = self.add()
            left = ("" if left is None else str(left)) + \
                   ("" if right is None else str(right))
        return left

    def add(self):
        left = self.mul()
        while True:
            op = self.peek()
            if op not in ("+", "-"):
                return left
            self.i += 1
            left = self.arith(left, self.mul(), op)

    def mul(self):
        left = self.unary()
        while True:
            op = self.peek()
            if op not in ("*", "/"):
                return left
            self.i += 1
            left = self.arith(left, self.unary(), op)

    def unary(self):
        if self.eat("+"):
            return self.unary()
        if self.eat("-"):
            v = self.unary()
            return None if v is None else -self.num(v)
        return self.primary()

    def arith(self, a, b, op):
        if op == "/":
            bn = 0 if b is None else self.num(b)
            if bn is None or bn == 0:
                raise _DivZero()
            an = 0 if a is None else self.num(a)
            return None if an is None else an / bn
        if a is None and b is None:
            return None
        a = 0 if a is None else self.num(a)
        b = 0 if b is None else self.num(b)
        if a is None or b is None:
            return None
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        return a * b

    def num(self, v):
        if isinstance(v, (datetime, date, dt_time)):
            return float(to_excel(v))
        if isinstance(v, bool):
            return 1 if v else 0
        if _is_number(v):
            return v
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                return None
        return None

    def primary(self):
        if self.peek() == "(":
            self.i += 1
            v = self.concat()
            if not self.eat(")"):
                raise ValueError("missing )")
            return v
        m = _FUNC_RE.match(self.s[self.i:])
        if m and m.group(1).upper() == "SUM":
            self.i += len(m.group(0))
            total = 0.0
            while True:
                rg = _RANGE_RE.match(self.s[self.i:])
                if not rg:
                    raise ValueError("SUM arg")
                self.i += len(rg.group(0))
                c1, r1, c2, r2 = rg.group(1), int(rg.group(2)), rg.group(3), int(rg.group(4))
                for row in self.ev.ws.iter_rows(min_row=min(r1, r2), max_row=max(r1, r2),
                                                min_col=_col_number(c1), max_col=_col_number(c2)):
                    for cell in row:
                        x = self.ev.cell(cell.coordinate)
                        if isinstance(x, (datetime, date, dt_time)):
                            total += float(to_excel(x))
                        elif _is_number(x):
                            total += x
                if self.eat(","):
                    continue
                if not self.eat(")"):
                    raise ValueError("SUM missing )")
                return total
        m = _CELLREF_RE.match(self.s[self.i:])
        if m:
            self.i += len(m.group(0))
            return self.ev.cell(m.group(1) + m.group(2))
        m = _NUMBER_RE.match(self.s[self.i:])
        if m:
            self.i += len(m.group(0))
            return float(m.group(0))
        raise ValueError("unexpected %r" % self.s[self.i:])


class _FormulaEvaluator:
    def __init__(self, ws):
        self.ws = ws
        self.memo = {}
        self.visiting = set()

    def cell(self, ref):
        if ref in self.memo:
            return self.memo[ref]
        if ref in self.visiting:
            return None
        v = self.ws[ref].value
        if isinstance(v, str) and v.startswith("="):
            self.visiting.add(ref)
            try:
                r = _FormulaParser(self, v[1:]).parse()
            finally:
                self.visiting.discard(ref)
            self.memo[ref] = r
            return r
        return v

    def all_formulas(self):
        out = {}
        for row in self.ws.iter_rows():
            for c in row:
                if not (isinstance(c.value, str) and c.value.startswith("=")):
                    continue
                try:
                    out[c.coordinate] = self.cell(c.coordinate)
                except _DivZero:
                    out[c.coordinate] = ("ERR", "#DIV/0!")
                except Exception:
                    out[c.coordinate] = None
        return out


_CELL_XML_RE = re.compile(r'<c r="([A-Z]{1,3}[0-9]+)"([^>]*?)>(.*?)</c>', re.S)
_V_CACHE_RE = re.compile(r"<v>[^<]+</v>")
_EMPTY_V_RE = re.compile(r"<v\s*/>|<v></v>")


def _sheet_xml_paths(zf):
    wbxml = zf.read("xl/workbook.xml").decode("utf-8")
    rels = zf.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    rmap = {}
    for m in re.finditer(r"<Relationship\b[^>]*/>", rels):
        tag = m.group(0)
        idm = re.search(r'\bId="([^"]+)"', tag)
        tm = re.search(r'\bTarget="([^"]+)"', tag)
        if idm and tm:
            rmap[idm.group(1)] = tm.group(1)
    out = {}
    for m in re.finditer(r"<sheet\b[^>]*/>", wbxml):
        tag = m.group(0)
        nm = re.search(r'\bname="([^"]+)"', tag)
        rid = re.search(r'\br:id="([^"]+)"', tag)
        if not (nm and rid):
            continue
        target = rmap.get(rid.group(1))
        if not target:
            continue
        if target.startswith("/"):
            target = target.lstrip("/")
        elif not target.startswith("xl/"):
            target = "xl/" + target
        out[nm.group(1)] = target
    return out


def _fmt_number(v):
    if isinstance(v, int):
        return str(v)
    if float(v).is_integer() and abs(v) < 1e15:
        return str(int(v))
    return repr(float(v))


def inject_formula_caches(path, wb, sheet_name="日考核"):
    """openpyxl 保存会丢公式缓存；用纯 Python 求值把 <v> 回填进 xlsx XML。

    只处理指定 sheet，保留公式本身。返回回填格数。
    """
    ws = wb[sheet_name]
    values = _FormulaEvaluator(ws).all_formulas()
    if not values:
        return 0
    with zipfile.ZipFile(path) as zf:
        target = _sheet_xml_paths(zf).get(sheet_name)
        if not target:
            return 0
        items = [(info, zf.read(info.filename)) for info in zf.infolist()]
    blobs = {info.filename: data for info, data in items}
    if target not in blobs:
        return 0
    xml = blobs[target].decode("utf-8")
    hit = [0]

    def repl(m):
        ref, attrs, body = m.group(1), m.group(2), m.group(3)
        if "<f" not in body or _V_CACHE_RE.search(body):
            return m.group(0)
        body = _EMPTY_V_RE.sub("", body)
        val = values.get(ref)
        if isinstance(val, tuple):
            attrs += ' t="e"'
            body += "<v>%s</v>" % escape(str(val[1]))
        elif isinstance(val, str):
            attrs += ' t="str"'
            body += "<v>%s</v>" % escape(val)
        elif _is_number(val):
            body += "<v>%s</v>" % _fmt_number(val)
        else:
            return m.group(0)
        hit[0] += 1
        return '<c r="%s"%s>%s</c>' % (ref, attrs, body)

    new_xml = _CELL_XML_RE.sub(repl, xml)
    if not hit[0]:
        return 0
    tmp = path + ".tmp"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for info, data in items:
                zout.writestr(info, new_xml.encode("utf-8") if info.filename == target else data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass
    return hit[0]


# ---------------------------------------------------------------- inbox 自动查找

def _pick_latest(folder, pattern):
    """按文件名里的 8 位日期优先、mtime 兜底，取最新的一个。"""
    import glob
    files = glob.glob(os.path.join(folder, pattern))
    if not files:
        return None

    def key(p):
        m = re.search(r"(20\d{6})", os.path.basename(p))
        return (m.group(1) if m else "", os.path.getmtime(p))

    return max(files, key=key)


def _find_mes(folder):
    """MES 文件名无固定规律，按内容识别：首行含 生产日期/工作中心/当班完工。"""
    import glob
    cands = []
    for p in glob.glob(os.path.join(folder, "*.xlsx")):
        try:
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            ws = wb[wb.sheetnames[0]]
            hdr = []
            for row in ws.iter_rows(min_row=1, max_row=1, max_col=20, values_only=True):
                hdr = [str(v).strip() if v is not None else "" for v in row]
                break
            wb.close()
            if all(k in hdr for k in ("生产日期", "工作中心", "当班完工")):
                cands.append(p)
        except Exception:
            continue
    return max(cands, key=os.path.getmtime) if cands else None


def resolve_inbox(folder):
    """从目录里解析四份源文件。"""
    return {
        "master": _pick_latest(folder, "中宇产能表*.xlsx"),
        "qlbg": _pick_latest(folder, "QLBG*.xlsx"),
        "tuyin": _pick_latest(folder, "齐套涂印V2*.xlsx"),
        "mes": _find_mes(folder),
    }


def find_dated_file(folder, prefix, day):
    """在目录里找文件名含指定日期(YYYYMMDD)的源文件，供补录用。"""
    import glob
    if not folder or not os.path.isdir(folder):
        return None
    stamp = day.strftime("%Y%m%d")
    cands = [p for p in glob.glob(os.path.join(folder, f"*{prefix}*.xlsx"))
             if stamp in os.path.basename(p) and not os.path.basename(p).startswith("~$")]
    return max(cands, key=os.path.getmtime) if cands else None


def recalc_day_values_after(kb, ws_data, blocks, from_bi, from_di, ready_names, written,
                            schedule="double"):
    """补录后重算：从补录列开始，把其后所有"有累计值"的列的日值公式重写一遍。

    日值 = 本列累计 − 上一个有累计值的列。补录插进一个原本空缺的日期后，
    后面那些列（尤其"周末并入周一"的那一列）的基准就变了，必须跟着重算，
    否则页面上的当日值会与累计口径不一致。
    `written` 记录本次补录写入的值（ws_data 里还没有）。
    """
    affected = {}
    for name in ready_names:
        key = norm(name)
        seq = []
        for bi_, blk in enumerate(blocks):
            if blk["kind"] != "ready":
                continue
            r = blk["rows"].get(key)
            if r is None:
                continue
            for j in range(DAY_COUNT):
                d = blk["dates"][j]
                if d is None:
                    continue
                day_col = DAY_FIRST_COL + j
                cum_col = day_col + CUM_OFFSET
                if bi_ == from_bi and j == from_di:
                    val = written.get(key)
                else:
                    val = to_int(ws_data.cell(r, cum_col).value)
                if val is None:
                    continue
                seq.append((d, bi_, j, day_col, cum_col, r, val))
        seq.sort(key=lambda x: x[0])
        start = next((i for i, x in enumerate(seq) if x[1] == from_bi and x[2] == from_di), None)
        if start is None:
            continue
        changed = []
        for i in range(start, len(seq)):
            d, bi_, j, day_col, cum_col, r, val = seq[i]
            if i == 0:
                kb.cell(r, day_col).value = val
                continue
            pd_, pbi, pj, pday, pcum, prow, pval = seq[i - 1]
            kb.cell(r, day_col).value = (f"={openpyxl.utils.get_column_letter(cum_col)}{r}"
                                         f"-{openpyxl.utils.get_column_letter(pcum)}{prow}")
            changed.append({"日期": ymd(d), "当日": val - pval,
                            "基准日期": ymd(pd_), "覆盖": [ymd(x) for x in
                                                        covered_import_dates(pd_, d, schedule)]})
        affected[name] = changed
    return affected


def run_backfill(args):
    """补录某一天的 ERP 齐料数据（单休周六上班等场景），并重算其后所有列。

    数据来源：--inbox 里文件名含该日期(YYYYMMDD)的 QLBG 欠料报告。
    """
    day = to_date(args.backfill)
    if day is None:
        print(json.dumps({"ok": False, "error": f"--backfill 日期无法解析：{args.backfill}"},
                         ensure_ascii=False))
        return 1
    folder = os.path.abspath(args.inbox) if args.inbox else (
        os.path.dirname(os.path.abspath(args.master)) if args.master else None)
    master = args.master or (resolve_inbox(folder)["master"] if folder else None)
    if marker_missing := (not master or not os.path.exists(master)):
        print(json.dumps({"ok": False, "reason": "缺少 --master（补录需要明确指向要补哪张表）"},
                         ensure_ascii=False))
        return 2
    qlbg = find_dated_file(folder, "QLBG", day)
    if not qlbg:
        print(json.dumps({"ok": False,
                          "reason": f"inbox 里找不到文件名含 {day:%Y%m%d} 的 QLBG 欠料报告",
                          "提示": f"请把当天文件命名为形如「QLBG按人员RENA - 欠料{day:%Y%m%d}.xlsx」后重试"},
                         ensure_ascii=False))
        return 2

    wb = openpyxl.load_workbook(master, data_only=False)
    kb = wb["日考核"]
    wb_v = openpyxl.load_workbook(master, data_only=True)
    kb_v = wb_v["日考核"]
    blocks = parse_blocks(kb_v)

    bi = di = None
    for i, blk in enumerate(blocks):
        if blk["kind"] != "ready":
            continue
        for j, d in enumerate(blk["dates"]):
            if d == day:
                bi, di = i, j
                break
        if bi is not None:
            break
    if bi is None:
        print(json.dumps({"ok": False,
                          "reason": f"表里没有 {ymd(day)} 对应的齐料日列，无法补录"},
                         ensure_ascii=False))
        return 1

    b = blocks[bi]
    day_col = DAY_FIRST_COL + di
    cum_col = day_col + CUM_OFFSET
    target = day + timedelta(days=1)

    overlay = read_qlbg(qlbg)
    meta = read_qlbg_meta(qlbg)
    rows, ostats = load_order_rows(master, overlay=overlay, meta=meta, append_after=None)
    dept_index = {norm(k): k for k in DEPT_COLS}
    ready_names = [dept_index[n] for n in b["order"] if n in dept_index]
    ready = calc_ready(rows, target, ready_names)
    lag = calc_lag(rows, target, ready_names)
    need_by_lead = {
        ld: sum(x["q"] for x in rows if x["d"] <= target + timedelta(days=ld + 1))
        for ld in {LAG_LEAD, LAG_TUYIN_LEAD, *LAG_LEAD_MAP.values()}
    }

    written, detail = {}, {}
    for name in ready_names:
        key = norm(name)
        r = b["rows"][key]
        cum = ready[name]["cum"]
        written[key] = cum
        kb.cell(r, cum_col).value = cum
        prev_col, prev, prev_row, prev_date = prev_cum_across(kb_v, blocks, bi, key, cum_col)
        kb.cell(r, day_col).value = (f"={openpyxl.utils.get_column_letter(cum_col)}{r}"
                                     + (f"-{openpyxl.utils.get_column_letter(prev_col)}{prev_row}"
                                        if prev_col else ""))
        need = need_by_lead.get(lag[name]["lead"], 0)
        kb.cell(r, LAG_COL).value = -(need - cum)
        detail[name] = {"累计": cum, "基准日期": ymd(prev_date) if prev_date else None,
                        "当日": (cum - prev) if prev is not None else None,
                        "覆盖导入日": [ymd(x) for x in covered_import_dates(prev_date, day, args.schedule)]}

    # 补录列之后的列整列重算（基准变了）
    affected = recalc_day_values_after(kb, kb_v, blocks, bi, di, ready_names, written,
                                       schedule=args.schedule)

    # 订单明细同步（补录日的欠料也要落到明细，保证与日考核口径一致）
    mes_orders = read_mes_orders(args.mes) if args.mes else set()
    st = sync_order_sheet(wb, overlay, meta, mes_orders,
                          read_tuyin_inbound(args.tuyin) if args.tuyin else {"涂装": {}, "印刷": {}},
                          None, fill_qty_blank=args.fill_qty_blank)

    result = {"ok": True, "补录日期": ymd(day), "考核日": ymd(target), "表": master,
              "QLBG源文件": qlbg, "排班": args.schedule,
              "补录": detail, "其后重算": affected,
              "欠料写回": {"行": ostats["hit"], "清空": ostats["cleared"]},
              "订单明细_已投": st["tou"]}

    # 补录改变了导入天数与累计，27-29 列要跟着重算（否则还停在补录前的口径）。
    # 截止日取表内最新有累计值的日期：补录日可能在中间，但指标应反映最新那一天。
    last_day = day
    probe = norm(ready_names[0]) if ready_names else None
    for blk in blocks:
        if blk["kind"] != "ready" or probe is None:
            continue
        pr = blk["rows"].get(probe)
        if pr is None:
            continue
        for j, d in enumerate(blk["dates"]):
            if d and not is_blank(kb_v.cell(pr, DAY_FIRST_COL + j + CUM_OFFSET).value):
                last_day = max(last_day, d)
    def _cum_at(name_key, target_day):
        for blk in blocks:
            if blk["kind"] != "ready":
                continue
            r0 = blk["rows"].get(name_key)
            if r0 is None:
                continue
            for j, d in enumerate(blk["dates"]):
                if d == target_day:
                    return to_int(kb_v.cell(r0, DAY_FIRST_COL + j + CUM_OFFSET).value)
        return None

    fake = {"齐料": {}}
    for n in ready_names:
        # 完成套数取「最新列」的累计；补录日不在最后时不要用补录日的数
        val = ready[n]["cum"] if last_day == day else (_cum_at(norm(n), last_day) or ready[n]["cum"])
        fake["齐料"][n] = {"累计": val}

    # 27-29 列写进「最新那一天」所在的块：补录可能发生在中间（如补周六），
    # 指标仍应反映当期口径，不能写到补录日那个块上去。
    lb = b
    for blk in blocks:
        if blk["kind"] == "ready" and last_day in blk["dates"]:
            lb = blk
            break
    stats = write_import_stats(kb, lb, kb_v, blocks, args.schedule, last_day,
                               extra_dates=[day], result=fake, limit=last_day)
    result["导入天数口径"] = {"排班": args.schedule,
                          "说明": SCHEDULE_LABEL.get(args.schedule, ""), "明细": stats}
    write_audit_sheet(wb, {
        "基本信息": {
            "计算时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": f"补录 {ymd(day)} 并重算其后各列",
            "排班模式": f"{args.schedule} · {SCHEDULE_LABEL.get(args.schedule, '')}",
            "补录日期": ymd(day),
            "考核日": ymd(target),
            "指标截止日": ymd(last_day),
            "表": master,
            "QLBG 欠料报告": qlbg,
            "完成套数口径": "上线日期 ≤ 考核日+提前期，且该部门欠料列全空",
        },
        "部门": [{"部门": k, "完成套数": v["完成套数"], "实际导入天数": v["实际导入天数"],
                  "每日目标": v["每日目标"], "应完成": v["应完成(按导入天数)"],
                  "导入达成率": v["导入达成率"], "日均完成": v["日均完成"],
                  "导入日": "、".join(v["导入日"])} for k, v in stats.items()],
        "说明": [f"本表为 {ymd(day)} 补录后的重算结果，其后各列的当日值已按新基准重写。",
                 "补录不回溯修改补录日之前的历史列。",
                 "应完成(按导入天数) = 实际导入天数 × 每日目标；导入达成率 = 完成套数 ÷ 该应完成。"],
    })

    out = args.out or master
    wb.save(out)
    try:
        result["公式缓存回填"] = inject_formula_caches(out, wb, "日考核")
    except Exception as exc:
        result.setdefault("警告", []).append(f"公式缓存回填失败：{exc}")
    if not args.no_recalc:
        result["Excel重算"] = "成功" if excel_recalc(os.path.abspath(out)) else "失败"
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------- 口径刷新

def run_refresh(args):
    """口径刷新（不新增日列，2026-11-25 定稿口径）：
    1) 修复全表「配套套数」Z 列公式：历史符号错误 =S92-$M$102+$M$103+$M$104
       （只有首项取负，BC/LP 反被加进去）→ 统一改为 =S{行}-$M${产出块合计行}；
    2) 用数据源直写最后一块：
       组装 M 列（月累计产出数据）= MES 投产表当月「当班完工」累计；
       组装 S 列（入库汇总）     = MES「入库汇总」透视表当月累计（只计算当月）；
       涂装/印刷 M 列            = 齐套涂印V2 当月累计。
    """
    folder = os.path.abspath(args.inbox) if args.inbox else (
        os.path.dirname(os.path.abspath(args.master)) if args.master else None)
    master = args.master or (resolve_inbox(folder)["master"] if folder else None)
    if not master or not os.path.exists(master):
        print(json.dumps({"ok": False, "reason": "缺少 --master（要刷新哪张表）"},
                         ensure_ascii=False))
        return 2
    if folder and not (args.tuyin and args.mes):
        found = resolve_inbox(folder)
        args.tuyin = args.tuyin or found["tuyin"]
        args.mes = args.mes or found["mes"]
    src = os.path.abspath(master)
    out = args.out or f"{os.path.splitext(src)[0]}-刷新.xlsx"

    wb = openpyxl.load_workbook(src, data_only=False)
    kb = wb["日考核"]
    wb_v = openpyxl.load_workbook(src, data_only=True)
    kb_v = wb_v["日考核"]
    blocks = parse_blocks(kb_v)

    bi, di, new_day = last_filled_day(kb_v, blocks)
    if new_day is None:
        print(json.dumps({"ok": False, "reason": "表内没有可识别的已完成日列"},
                         ensure_ascii=False))
        return 1

    tuyin, tuyin_err = load_tuyin(args.tuyin) if args.tuyin else ({"涂装": {}, "印刷": {}}, "")
    mes_month, mes_month_err = load_mes_month(args.mes, new_day.year, new_day.month, upto=new_day) \
        if args.mes else ({}, "")
    inb_cum, inb_last, inb_err = load_mes_inbound(args.mes, new_day.year, new_day.month) \
        if args.mes else ({}, None, "")

    # 1) 修复 Z 列（配套套数）公式：保留原累计引用，按定稿口径重写减数
    #    一般行       -> ={累计格}-$M${合计行}
    #    注塑（涂装）行 -> ={累计格}-$M${合计行}-$Z${涂装行}（还需减去涂装这个套数）
    z_fixed = []
    pat = re.compile(r"^=([A-Z]+\d+)((?:[+-]\$?M\$?\d+)+)$")
    scan_from = DAY_FIRST_COL + CUM_OFFSET + DAY_COUNT - 1   # X 列：累计区最右
    for i, blk in enumerate(blocks):
        if blk["kind"] != "ready":
            continue
        ob = blocks[i + 1] if i + 1 < len(blocks) and blocks[i + 1]["kind"] == "output" else None
        total_row = (ob or {}).get("total_row")
        if not total_row:
            continue
        out_ref = f"$M${total_row}"
        for _nm, r in blk["rows"].items():
            f = kb.cell(r, 26).value
            if not isinstance(f, str) or "$M$" not in f.replace(" ", ""):
                continue
            m = pat.match(f.replace(" ", "").upper())
            if not m:
                continue
            ref = f"{m.group(1)}"
            label = str(kb_v.cell(r, 1).value or "").strip()
            new_f = z_formula(kb_v, blk, r, label, ref, out_ref, scan_from)
            if not new_f or new_f.upper() == f.replace(" ", "").upper():
                continue
            kb.cell(r, 26).value = new_f
            z_fixed.append({"行": r, "部门": label, "旧": f, "新": new_f})

    # 2) 最后一块直写（涂装/印刷 M 列；组装 M/S 列；合计行是 SUM 公式不动）
    refreshed = {}
    last_ready = max((i for i, b in enumerate(blocks) if b["kind"] == "ready"), default=None)
    if last_ready is not None:
        b = blocks[last_ready]
        ob = blocks[last_ready + 1] \
            if last_ready + 1 < len(blocks) and blocks[last_ready + 1]["kind"] == "output" else None
        for name in ("涂装", "印刷"):
            if norm(name) in b["rows"]:
                r = b["rows"][norm(name)]
                m_cum = sum(int(x) for d2, x in (tuyin.get(name) or {}).items()
                            if getattr(d2, "year", None) == new_day.year
                            and getattr(d2, "month", None) == new_day.month
                            and d2 <= new_day and isinstance(x, (int, float)) and x)
                if m_cum:
                    kb.cell(r, 13).value = m_cum
                    refreshed[f"{name}_月累计"] = m_cum
        if ob:
            for _nm, r in ob["rows"].items():
                label = str(kb_v.cell(r, 1).value or "").upper()
                key = "SP" if label.startswith("SP") else ("BC" if label.startswith("BC") else
                      ("LP" if label.startswith("LP") else None))
                if not key:
                    continue
                mm = mes_month.get(key)
                if mm and mm.get("done"):
                    kb.cell(r, 13).value = mm["done"]
                    refreshed[f"{key}组装_月累计投产"] = mm["done"]
                sc = inb_cum.get(key)
                if sc is not None:
                    kb.cell(r, 19).value = sc
                    refreshed[f"{key}组装_入库汇总"] = sc

    filled = backfill_day_fills(kb, kb_v, blocks)
    wb.save(out)
    res = {"ok": True, "模式": "刷新", "源表": src, "输出": out,
           "基准日期": ymd(new_day), "Z列公式修复数": len(z_fixed),
           "Z列明细": z_fixed[:10] if len(z_fixed) > 10 else z_fixed,
           "刷新值": refreshed,
           "入库汇总_透视最后日期": ymd(inb_last) if inb_last else None}
    if filled:
        res["补齐底纹"] = filled
    try:
        res["公式缓存回填"] = inject_formula_caches(out, wb, "日考核")
    except Exception as exc:
        res.setdefault("警告", []).append(f"公式缓存回填失败：{exc}")
    warns = [w for w in (tuyin_err, mes_month_err, inb_err) if w]
    if warns:
        res["警告"] = warns
    if not args.no_recalc:
        res["Excel重算"] = "成功" if excel_recalc(os.path.abspath(out)) \
            else "失败（公式缓存值可能为空，用 Excel 打开会自动重算）"
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description="四源 -> 次日中宇产能表")
    ap.add_argument("--master", help="中宇产能表(上一天).xlsx；使用 --inbox 时可省略")
    ap.add_argument("--inbox", help="源文件目录：自动找最新四源（中宇产能表/QLBG/齐套涂印V2/MES）")
    ap.add_argument("--qlbg", help="QLBG按人员RENA - 欠料.xlsx")
    ap.add_argument("--tuyin", help="齐套涂印V2 - 邮件.xlsx")
    ap.add_argument("--mes", help="MES.xlsx")
    ap.add_argument("--out", help="输出文件路径")
    ap.add_argument("--no-recalc", action="store_true", help="不做 Excel 重算")
    ap.add_argument("--force", action="store_true", help="产物已存在时强制重算")
    ap.add_argument("--fill-qty-blank", action="store_true",
                    help="预计产量为空时也用新欠料表补齐（默认不补：补空会让 5106 零件单首次进入齐套）")
    ap.add_argument("--append-after-date", help="只在 上线日期 >= 该日期(YYYY-MM-DD) 时把新工单追加进订单明细；"
                                                "默认取本次考核日；传 1900-01-01 表示全部追加")
    ap.add_argument("--day", help="显式指定要写入的日期列(YYYY-MM-DD)，默认自动接在最后一个有值的日列后面。"
                                  "当底稿已手工开好新周块时用它指定写入哪一列")
    ap.add_argument("--schedule", choices=sorted(SCHEDULE_WEEKDAYS), default="double",
                    help="排班模式：double=双休(周一至周五导入ERP，周六周日归下周一，默认)；"
                         "single=单休周六上班(周一至周六导入，周日归下周一)")
    ap.add_argument("--backfill", help="补录某一天的 ERP 数据(YYYY-MM-DD)：从 --inbox 找文件名含该日期的 "
                                       "QLBG 文件，写入该日齐料列，并重算其后所有列的当日值与派生指标")
    ap.add_argument("--refresh", action="store_true",
                    help="口径刷新（不新增日列）：修复全表「配套套数」Z 列公式（符号错误），"
                         "并把最后一块的组装投产 M 列（MES 当月完工累计）、入库汇总 S 列（MES入库汇总"
                         "透视当月累计）、涂装/印刷 M 列（齐套涂印V2 当月累计）直写刷新")
    args = ap.parse_args()

    # 补录分支：回填某一天的 ERP 齐料并重算其后各列，不新增列
    if args.backfill:
        return run_backfill(args)

    # 刷新分支：修 Z 列公式 + 最后一块 M/S 直写，不新增日列
    if args.refresh:
        return run_refresh(args)

    if args.inbox:
        folder = os.path.abspath(args.inbox)
        if not os.path.isdir(folder):
            print(json.dumps({"ok": False, "reason": f"目录不存在：{folder}"}, ensure_ascii=False))
            return 2
        found = resolve_inbox(folder)
        args.master = args.master or found["master"]
        args.qlbg = args.qlbg or found["qlbg"]
        args.tuyin = args.tuyin or found["tuyin"]
        args.mes = args.mes or found["mes"]
        if not args.master:
            print(json.dumps({"ok": False, "reason": "inbox 里没有「中宇产能表*.xlsx」，今天无需出新表"},
                             ensure_ascii=False))
            return 2

    if not args.master:
        print(json.dumps({"ok": False, "reason": "缺少 --master 或 --inbox"}, ensure_ascii=False))
        return 2

    src = os.path.abspath(args.master)
    if not os.path.exists(src):
        print(json.dumps({"ok": False, "error": f"找不到主表：{src}"}, ensure_ascii=False))
        return 1

    base = file_date(src)
    out = args.out or os.path.join(
        os.path.dirname(src),
        f"中宇产能表{(base + timedelta(days=1)).strftime('%Y%m%d')}.xlsx" if base else "输出.xlsx")

    # 防重复：产物已存在且不比源表旧，说明这份源已处理过
    if not args.force and os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
        print(json.dumps({"ok": True, "skipped": True, "输出": out,
                          "reason": "该源表已生成过产物，跳过（加 --force 可强制重算）"},
                         ensure_ascii=False))
        return 0

    # 读结构
    wb_v = openpyxl.load_workbook(src, data_only=True)
    kb_v = wb_v["日考核"]
    blocks = parse_blocks(kb_v)
    if args.day:
        # 显式指定写入列：底稿已手工开好新周块时（如第5周块 10-27 起）用这个。
        want = to_date(args.day)
        if want is None:
            print(json.dumps({"ok": False, "error": f"--day 日期无法解析：{args.day}"},
                             ensure_ascii=False))
            return 1
        found = None
        for i, blk in enumerate(blocks):
            if blk["kind"] != "ready":
                continue
            for j, d in enumerate(blk["dates"]):
                if d == want:
                    found = (i, j, d)
                    break
            if found:
                break
        if not found:
            print(json.dumps({"ok": False,
                              "error": f"日考核里没有 {args.day} 对应的齐料日列"},
                             ensure_ascii=False))
            return 1
        bi, new_di, new_day = found
    else:
        # 自动接列：基准取「最后一个有累计值的齐料日」，再跳到下一个 ERP 导入日。
        # 不能机械取「最后一个有数值的日列 + 1」：涂装/印刷/SP·BC·LP 会在周末列先有数，
        # 那样会接出周六/周日列；而周末列的齐料按排班口径留空，页面就会整屏是 0。
        last_cum = last_cum_day(kb_v, blocks)
        if last_cum is None:
            print(json.dumps({"ok": False, "error": "日考核里找不到已填数的齐料块"},
                             ensure_ascii=False))
            return 1

        want = next_import_day(last_cum, args.schedule)
        found = find_ready_date(blocks, want)
        if found is None:
            print(json.dumps({
                "ok": False,
                "error": f"日考核里没有 {ymd(want)} 这一列（最后一列累计是 {ymd(last_cum)}）："
                         f"请先在日考核里开好这一天所在的新周块，或用 --day 指定要写的日期",
            }, ensure_ascii=False))
            return 1
        bi, new_di, new_day = found
    target = new_day + timedelta(days=1)     # 新列的考核日 = 次日

    # 排班校验：周末列齐料部门留空（双休周六周日不计、单休周日不计），
    # 但涂装/印刷/SP/BC/LP 组装周末照常取齐套涂印V2 / MES 数据写入（2026-11-09 定稿口径）
    weekend_blank = new_day.weekday() not in SCHEDULE_WEEKDAYS[args.schedule]
    sched_warn = []
    if weekend_blank:
        sched_warn.append(f"{ymd(new_day)} 是周末：齐料部门按排班口径留空（双休=周六周日、"
                          f"单休=周日），涂装/印刷/SP/BC/LP 组装照常写入")

    # 读源
    overlay = read_qlbg(args.qlbg) if args.qlbg else {}
    meta = read_qlbg_meta(args.qlbg) if args.qlbg else {}
    mes_orders = read_mes_orders(args.mes) if args.mes else set()
    inb = read_tuyin_inbound(args.tuyin) if args.tuyin else {"涂装": {}, "印刷": {}}
    append_after = (to_date(args.append_after_date) or target) if args.append_after_date else target
    # 新单只追加 上线日期 >= 次日；--append-after-date 1900-01-01 表示全部追加
    rows, ostats = load_order_rows(src, overlay=overlay, meta=meta, append_after=append_after,
                                  fill_qty_blank=args.fill_qty_blank)
    tuyin, tuyin_err = load_tuyin(args.tuyin)
    mes, mes_err = load_mes(args.mes)
    # 组装投产（M列）/ 组装入库（S列）的月累计数据源（2026-11-25 定稿口径）
    mes_month, mes_month_err = load_mes_month(args.mes, new_day.year, new_day.month, upto=new_day) \
        if args.mes else ({}, "")
    inb_cum, inb_last, inb_err = load_mes_inbound(args.mes, new_day.year, new_day.month) \
        if args.mes else ({}, None, "")

    # 算齐料
    dept_index = {norm(k): k for k in DEPT_COLS}
    ready_names = [dept_index[n] for n in blocks[bi]["order"] if n in dept_index]
    ready = calc_ready(rows, target, ready_names)

    # 产出
    out_depts = [n for n in blocks[bi + 1]["order"] if n.upper().startswith(("SP", "BC", "LP"))] \
        if bi + 1 < len(blocks) and blocks[bi + 1]["kind"] == "output" else []

    # 写回
    shutil.copyfile(src, out)
    wb = openpyxl.load_workbook(out, data_only=False)
    kb = wb["日考核"]
    b = blocks[bi]
    hdr = b["header"]

    # 新列表头
    kb.cell(hdr, DAY_FIRST_COL + new_di).value = datetime.combine(new_day, datetime.min.time())
    kb.cell(hdr, DAY_FIRST_COL + new_di + CUM_OFFSET).value = \
        f"{new_day.month}/{new_day.day}前完成套数"

    day_col = DAY_FIRST_COL + new_di
    cum_col = day_col + CUM_OFFSET
    prev_cum_col = cum_col - 1

    result = {"ok": True, "新列日期": ymd(new_day), "考核日": ymd(target),
              "输出": out, "覆盖欠料_有效行": ostats["hit"], "QLBG工单数": len(meta),
              "清空欠料_工单数": ostats["cleared"],
              "齐料": {}, "累计落后": {}, "涂印": {}, "产出": {}}

    lag = calc_lag(rows, target, ready_names)
    # 应完成套数：上线日期 ≤ 考核日 + 提前期 + 1（10-26 考核、提前 10 天 → 上线 ≤ 11-06）
    need_by_lead = {
        ld: sum(x["q"] for x in rows if x["d"] <= target + timedelta(days=ld + 1))
        for ld in {LAG_LEAD, LAG_TUYIN_LEAD, *LAG_LEAD_MAP.values()}
    }
    for name in ready_names:
        if weekend_blank:
            # 周末列：齐料部门不计（ERP 不导入），整行留空，累计落后 N 也不动，
            # 保持上一个导入日（通常是周五）的值；周一列再由累计差覆盖周末的量
            result["齐料"][name] = {"当日": None, "累计": None,
                                  "备注": "周末列：该部门双休/周日不计，留空"}
            continue
        r = b["rows"][norm(name)]
        # 基准必须是「上一个真正有累计值的列」：周末整列空缺、或新周块首列时，
        # 机械用 cum_col-1 会让当日值虚增成整段累计。
        prev_ref_col, prev, prev_row, prev_date = prev_cum_across(kb_v, blocks, bi, norm(name), cum_col)
        cum = ready[name]["cum"]
        kb.cell(r, cum_col).value = cum
        # 累计落后 = 应完成（上线 ≤ 考核日+提前期+1）− 本列累计（"X/X前完成套数"），记负数
        need = need_by_lead.get(lag[name]["lead"], 0)
        kb.cell(r, LAG_COL).value = -(need - cum)
        # 当日值 = 本列累计 - 上一个有累计值的列（跨周块时引用上一块的行）
        kb.cell(r, day_col).value = f"={openpyxl.utils.get_column_letter(cum_col)}{r}" \
            + (f"-{openpyxl.utils.get_column_letter(prev_ref_col)}{prev_row}"
               if prev_ref_col else "")
        # 当日值 = 累计 − 上一个有累计值的列；按目标上黄/红（2.1.1）
        day_value = cum if prev is None else (cum - prev)
        fill_by_target(kb.cell(r, day_col), day_value, target_of(kb_v, r))
        # 本列表头覆盖的 ERP 导入日：周末的增量归到下一个周一那列，这里显式留痕
        covered = covered_import_dates(prev_date, new_day, args.schedule)
        result["累计落后"][name] = {"套数": -(need - cum), "应完成": need, "已完成": cum,
                                  "提前天数": lag[name]["lead"], "截止": lag[name]["deadline"]}
        result["齐料"][name] = {"累计": cum, "前一日累计": prev,
                              "前一日累计列": openpyxl.utils.get_column_letter(prev_ref_col)
                                          if prev_ref_col else None,
                              "前一日日期": ymd(prev_date) if prev_date else None,
                              "当日": (cum - prev) if prev is not None else None,
                              "覆盖导入日": [ymd(d) for d in covered],
                              "含周末累计": [ymd(d) for d in weekend_in(prev_date, new_day)],
                              "提前期": ready[name]["lead"], "窗口至": ready[name]["limit"]}

    # 涂装 / 印刷：取源表当日值，累计 = 前日累计 + 当日
    for name in ("涂装", "印刷"):
        if norm(name) not in b["rows"]:
            continue
        r = b["rows"][norm(name)]
        v = tuyin.get(name, {}).get(new_day)
        prev_ref_col, prev, prev_row, prev_date = prev_cum_across(kb_v, blocks, bi, norm(name), cum_col)
        # M 列（月累计产出数据）：齐套涂印V2 当月累计直写，替代公式链（2026-11-25 定稿）
        m_cum = sum(int(x) for d2, x in (tuyin.get(name) or {}).items()
                    if getattr(d2, "year", None) == new_day.year
                    and getattr(d2, "month", None) == new_day.month
                    and d2 <= new_day and isinstance(x, (int, float)) and x)
        if m_cum:
            kb.cell(r, 13).value = m_cum
        if v is None:
            result["涂印"][name] = {"当日": None, "月累计": m_cum or None,
                                  "备注": "源表无该日期数据，日值留空；月累计已按当月全部数据刷新"}
            continue
        kb.cell(r, day_col).value = v
        kb.cell(r, cum_col).value = (prev or 0) + v
        fill_by_target(kb.cell(r, day_col), v, target_of(kb_v, r))
        result["涂印"][name] = {"当日": v, "累计": (prev or 0) + v, "月累计": m_cum or None,
                              "前一日累计": prev,
                              "前一日累计列": openpyxl.utils.get_column_letter(prev_ref_col)
                                          if prev_ref_col else None}

    # 涂装/印刷落后：没有欠料列，按「齐套涂印总表里有没有这单」判断未完成；
    # 已完成取本列累计，当天没数据（如源表无该日期）时往前找最近一个有值的累计列。
    lag_t = calc_lag_tuyin(rows, target, inb)
    for name in ("涂装", "印刷"):
        if norm(name) not in b["rows"]:
            continue
        r = b["rows"][norm(name)]
        # 本列刚写入的是数值，直接取；没写（源表无当日数据）就回溯历史列。
        # 历史必须从 kb_v（data_only）读：kb 里累计格是 "=S38+G38" 这类公式，to_int 全是 None。
        done = to_int(kb.cell(r, cum_col).value)
        if done is None:
            _, done, _, _ = prev_cum_across(kb_v, blocks, bi, norm(name), cum_col)
        if done is None:
            done = to_int(kb_v.cell(r, 13).value) or 0
        need5 = need_by_lead.get(LAG_TUYIN_LEAD, 0)
        kb.cell(r, LAG_COL).value = -(need5 - done)
        result["累计落后"][name] = {"套数": -(need5 - done), "应完成": need5, "已完成": done,
                                  "提前天数": LAG_TUYIN_LEAD, "未完成单数": lag_t[name]["count"]}

    # 小计
    if norm("小计") in b["rows"]:
        r = b["rows"][norm("小计")]
        names = [n for n in list(ready_names) + ["涂装", "印刷"] if norm(n) in b["rows"]]
        if names:
            kb.cell(r, day_col).value = (f"=SUM({openpyxl.utils.get_column_letter(day_col)}"
                                         f"{b['rows'][names[0]]}:"
                                         f"{openpyxl.utils.get_column_letter(day_col)}"
                                         f"{b['rows'][names[-1]]})")

    # ERP 实际导入天数口径：应完成 = 实际导入天数 × 每日目标，达成率据此算（27-29 列）
    extra_dates = [new_day] if new_day.weekday() in SCHEDULE_WEEKDAYS[args.schedule] else []
    write_import_stats(kb, b, kb_v, blocks, args.schedule, new_day,
                       extra_dates=extra_dates, result=result)

    # 产出块
    if out_depts:
        ob = blocks[bi + 1]
        workdays = mes_workdays(args.mes, new_day.year, new_day.month, upto=new_day)
        for name in out_depts:
            key = "SP" if name.upper().startswith("SP") else ("BC" if name.upper().startswith("BC") else "LP")
            a = mes.get((new_day, key))
            r = ob["rows"][norm(name)]
            if a:
                kb.cell(r, day_col).value = a["done"]
                fill_by_target(kb.cell(r, day_col), a["done"], target_of(kb_v, r))
                result["产出"][name] = {"完工": a["done"], "计划": a["plan"],
                                      "达成率": round(a["done"] * 100.0 / a["plan"], 1) if a["plan"] else None}
            else:
                result["产出"][name] = {"完工": None, "备注": "MES 无该日期数据，留空"}

            # M 列（月累计产出数据）：MES 投产表当月「当班完工」累计直写，替代公式链（2026-11-25 定稿）
            mm = mes_month.get(key)
            if mm and mm.get("done"):
                kb.cell(r, 13).value = mm["done"]
                result["产出"][name]["月累计投产"] = mm["done"]
            # S 列（入库汇总）：MES「入库汇总」透视表当月累计直写（只计算当月）
            sc = inb_cum.get(key)
            if sc is not None:
                kb.cell(r, 19).value = sc
                result["产出"][name]["入库汇总"] = sc

            # 产出落后 = 累计产出 − 上班天数 × 每日目标（落后为负）
            m_old = to_int(kb_v.cell(r, 13).value) or 0
            done = a["done"] if a else 0
            tgt = to_int(kb_v.cell(r, 4).value) or 0
            days = output_workdays(kb_v, blocks, norm(name), new_day.year, new_day.month)
            # 新列若在源表里还是空、又是本次首次写入，则要计入这个上班日
            if a and is_blank(kb_v.cell(r, day_col).value):
                days += 1
            if not days:
                days = len(workdays.get(key, ()))
            lag_out = (m_old + done) - days * tgt
            kb.cell(r, LAG_COL).value = lag_out
            result["产出"][name]["落后"] = lag_out
            result["产出"][name]["上班天数"] = days
        write_rate_and_match(kb, b, ob, cum_col)
        if ob.get("total_row"):
            r = ob["total_row"]
            rs = [ob["rows"][norm(n)] for n in out_depts]
            kb.cell(r, day_col).value = (f"=SUM({openpyxl.utils.get_column_letter(day_col)}{min(rs)}:"
                                         f"{openpyxl.utils.get_column_letter(day_col)}{max(rs)})")

    # 欠料写回订单明细（否则产物里的订单明细还停在上一天的欠料）
    wb_rows, wb_cells, wb_crows, wb_ccells = writeback_overlay(wb, overlay)
    result["欠料写回_行"], result["欠料写回_格"] = wb_rows, wb_cells
    result["欠料清空_行"], result["欠料清空_格"] = wb_crows, wb_ccells

    # 订单明细同步：主信息 / 新单 / 已投 / 涂装印刷入库日期
    st = sync_order_sheet(wb, overlay, meta, mes_orders, inb, append_after,
                          fill_qty_blank=args.fill_qty_blank)
    result["订单明细_主信息更新"] = {"客户交期或上线日期": st["date"], "预计产量": st["qty"]}
    result["订单明细_新单追加"] = st["appended"]
    result["订单明细_跳过老单"] = [{"工单": o, "上线日期": ymd(d) if d else None}
                                 for o, d in st["skipped_old"]]
    result["组合品预计产量清空"] = st["combo"]
    result["组装投产_标记已投"] = st["tou"]
    result["入库日期_涂装"] = st["tz_in"]
    result["入库日期_印刷"] = st["yin_in"]

    # 统计口径 sheet：把本次计算的依据固化进产物，事后可追溯
    _depts = [{"部门": k, "完成套数": v["完成套数"], "实际导入天数": v["实际导入天数"],
               "每日目标": v["每日目标"], "应完成": v["应完成(按导入天数)"],
               "导入达成率": v["导入达成率"], "日均完成": v["日均完成"],
               "导入日": "、".join(v["导入日"])}
              for k, v in result.get("导入天数口径", {}).get("明细", {}).items()]
    _cover = [{"部门": k, "本列表头": result["新列日期"],
               "覆盖导入日": "、".join(v.get("覆盖导入日") or []),
               "其中周末": "、".join(v.get("含周末累计") or []) or "无",
               "当日套数": v.get("当日")}
              for k, v in result["齐料"].items()]
    write_audit_sheet(wb, {
        "基本信息": {
            "计算时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "排班模式": f"{args.schedule} · {SCHEDULE_LABEL.get(args.schedule, '')}",
            "新列日期": result["新列日期"],
            "考核日": result["考核日"],
            "底稿": src,
            "QLBG 欠料报告": args.qlbg or "",
            "齐套涂印V2": args.tuyin or "",
            "MES 投产": args.mes or "",
            "完成套数口径": "上线日期 ≤ 考核日+提前期，且该部门欠料列全空（注塑/五金/精机/外采 取自 ERP 欠料报告）",
            "涂印产出口径": "涂装/印刷取齐套涂印V2 入库；SP/BC/LP 取 MES 当班完工，缺失则留空待手工补",
            "组装投产口径": "M列（月累计产出数据）= MES 投产表当月「当班完工」累计（SP/BC/LP）；涂装/印刷 = 齐套涂印V2 当月累计",
            "组装入库口径": "S列（入库汇总）= MES「入库汇总」透视表当月累计（只计算当月）",
            "配套套数口径": "当日累计完成套数 − M列合计行（2026-11-25 修复符号错误）",
        },
        "部门": _depts,
        "覆盖明细": _cover,
        "直展": ([{"部门": k, "当日": v.get("当日"), "来源": "齐套涂印V2 入库",
                   "备注": v.get("备注", "累计见日考核累计列")}
                  for k, v in result["涂印"].items()]
                 + [{"部门": k, "当日": v.get("完工"),
                     "来源": "MES 当班完工" if v.get("完工") is not None else "MES 无该日数据",
                     "备注": (f"计划 {v.get('计划')}，达成率 {v.get('达成率')}%"
                              if v.get("计划") else "待手工报表补录")}
                    for k, v in result["产出"].items()]),
        "说明": [
            "双休：周六、周日无 ERP 数据导入，其增量并入下一个导入日（通常为周一）那列。",
            "单休（周六上班）：周一至周六导入，周日仍不导入；周六缺数用 --backfill 补录后自动重算。",
            "应完成(按导入天数) = 实际导入天数 × 每日目标；导入达成率 = 完成套数 ÷ 该应完成。",
            "补录后，其后的当日值与派生指标会整列重算，历史列不回溯修改。",
        ],
    })

    # 底稿里历史列漏色的格补齐（例如底稿是工具产物、后接列没上色）
    filled = backfill_day_fills(kb, kb_v, blocks)
    if filled:
        result["补齐底纹"] = filled

    wb.save(out)

    # openpyxl 保存会丢公式缓存；回填后不重算的查看器也能看到历史值（2.1.1）
    try:
        result["公式缓存回填"] = inject_formula_caches(out, wb, "日考核")
    except Exception as exc:
        result.setdefault("警告", []).append(f"公式缓存回填失败：{exc}")

    if not args.no_recalc:
        result["Excel重算"] = "成功" if excel_recalc(os.path.abspath(out)) else "失败（公式缓存值可能为空，用 Excel 打开会自动重算）"

    if tuyin_err:
        result["警告"] = result.get("警告", []) + [tuyin_err]
    if mes_err:
        result["警告"] = result.get("警告", []) + [mes_err]
    if mes_month_err:
        result["警告"] = result.get("警告", []) + [f"MES月累计投产：{mes_month_err}"]
    if inb_err:
        result["警告"] = result.get("警告", []) + [f"MES入库汇总：{inb_err}"]
    result["入库汇总_透视最后日期"] = ymd(inb_last) if inb_last else None
    if inb_last and inb_last < new_day:
        result["警告"] = result.get("警告", []) + [
            f"MES入库汇总透视只更新到 {ymd(inb_last)}，之后日期的补报未含在 S 列里"]

    # 源表比本次写入日更新：提醒底稿可能落后（页面勾“追平断档”可自动补齐）
    src_dates = [d for (d, _k) in mes.keys()] if mes else []
    for _name, series in (tuyin or {}).items():
        src_dates.extend(series.keys())
    if inb_last:
        src_dates.append(inb_last)
    src_max = max(src_dates) if src_dates else None
    if src_max and src_max > target:
        result["警告"] = result.get("警告", []) + [
            f"源表已到 {ymd(src_max)}，但本次只写到 {ymd(new_day)}（考核日 {ymd(target)}）；"
            f"底稿可能落后，请先补底稿或勾选“追平断档”"]

    if sched_warn:
        result["警告"] = result.get("警告", []) + sched_warn

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
