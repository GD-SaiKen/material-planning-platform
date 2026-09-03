# -*- coding: utf-8 -*-
"""订单明细 → 6 前工序行齐套数(注塑/注塑涂装/注塑组装/五金/精机/外采)。

列结构(订单明细, header row2, 数据从 row3 起):
  col5=工单号  col7=上线日期  col12=预计产量
  col13~45 = 11 位联络员 × (欠料信息A/欠料信息B/回复确认) 三元组:
    罗萍(13/14/15)、刘七妹(16/17/18)、刘七妹(精机M68)(19/20/21)、朱金花(22/23/24)、
    吕昭阳(25/26/27)、刘传秀(28/29/30)、梅伟兵(31/32/33)、李贤丽(34/35/36)、
    屈志华(37/38/39)、于少霞(40/41/42)、李燕芳(43/44/45)

三规则口径(已对照日考核真值 0% 误差):
  1. 完成规则: 某联络员「欠料信息A 且 欠料信息B」均空白 → 该工单对其齐套。
     回复确认列与完成无关。
  2. 联络员→行映射:
     注塑       = 罗萍 A空 且 B空 (A=涂装欠料13, B=组装欠料14)
     注塑(涂装) = 罗萍 A空
     注塑(组装) = 罗萍 B空
     五金       = 刘七妹 A空 且 B空 (16/17)
     精机       = 刘七妹(精机M68) A空 且 B空 (19/20)
     外采       = 其余 8 位联络员 A/B 全空
  3. 提前期过滤: 上线日期 ≤ snapshot + lead, 精机 lead=5、其余 lead=10。

8/18 口径变更:
  - 目标日 = 文件名日期(不再「文件名 −1」)→ snapshot = target_date(不再 +2)。
    旧 +2 是「数据日期(=文件名−1) + 2」的产物,目标日改回文件名日期后自然归零。
    实测: snapshot=8/18 复现 8/17 累计真值 0 误差;+1/+2 会多算精机/五金。
  - QLBG 覆盖: 主表订单明细 A/B 快照停 8/17,当日最新 A/B 由 QLBG 按工单号覆盖。

各工序跨行重叠是设计使然(8 行齐料 Σ ≫ 总产出 ~4.3×), 不要「去重修复」。
"""
from datetime import date, datetime, timedelta

import openpyxl

from .. import config

# 外采 = 其余 8 位联络员(排除罗萍/刘七妹/刘七妹精机M68)的 A/B 列
_EXTERNAL_COLS = (22, 23, 25, 26, 28, 29, 31, 32, 34, 35, 37, 38, 40, 41, 43, 44)

# 全部参与齐套判定的 A/B 列(11 位联络员的欠料信息A/欠料信息B,不含回复确认)
_OVERLAY_COLS = (13, 14, 16, 17, 19, 20, 22, 23, 25, 26, 28, 29, 31, 32, 34, 35, 37, 38, 40, 41, 43, 44)

# (行名, 需全空白的 A/B 列, lead): 行名与 config.ROWS 的 name 一致
_READY_ROWS = [
    ("注塑", (13, 14), config.LEADTIME_OTHER),
    ("注塑（涂装）", (13,), config.LEADTIME_OTHER),
    ("注塑（组装）", (14,), config.LEADTIME_OTHER),
    ("五金（压铸，冲压）", (16, 17), config.LEADTIME_OTHER),
    ("精机", (19, 20), config.LEADTIME_JINGJI),
    ("外采", _EXTERNAL_COLS, config.LEADTIME_OTHER),
]


def read_qlbg_overlay(qlbg_path):
    """读 QLBG 欠料报表,按工单号抽 A/B 三元组列,返回 {工单号: {col: value}}。

    QLBG(sheet2, header row3, 数据 row4 起)结构与订单明细一致:col5=工单号, col13~45=三元组。
    仅取参与齐套判定的 A/B 列(回复确认列与完成无关,不取)。
    """
    overlay = {}
    wb = openpyxl.load_workbook(qlbg_path, data_only=True)
    try:
        ws = wb["sheet2"]
        for r in range(4, ws.max_row + 1):
            gd = ws.cell(r, 5).value
            if gd is None or not str(gd).strip():
                continue
            gd = str(gd).strip()
            overlay[gd] = {c: ws.cell(r, c).value for c in _OVERLAY_COLS}
    finally:
        wb.close()
    return overlay


def read_qlbg_full(qlbg_path):
    """QLBG sheet2 row4 起, 返回 {工单号: [None, c1..c45]}（下标 1-45）。"""
    out = {}
    wb = openpyxl.load_workbook(qlbg_path, data_only=True)
    try:
        ws = wb["sheet2"]
        for r in range(4, ws.max_row + 1):
            gd = ws.cell(r, 5).value
            if gd is None or not str(gd).strip():
                continue
            gd = str(gd).strip()
            row = [None]
            for c in range(1, 46):
                row.append(ws.cell(r, c).value)
            out[gd] = row
    finally:
        wb.close()
    return out


def extract_ready(orders_path, target_date, overlay=None):
    """一次加载订单明细, 返回 6 前工序行齐套数。

    返回 {行名: 目标日累计, 行名+"_prev": 前一日累计}:
      - 目标日累计: A/B 用 QLBG 覆盖(overlay 有则),阈值 d <= target_date + lead。
      - 前一日累计: A/B 用订单明细原样(主表 A/B 停在前一日),阈值同 target_date + lead。

    target_date = 目标日(= 文件名日期)。提前期过滤阈值 = target_date + lead(snapshot=target_date)。
    overlay: QLBG 覆盖 {工单号: {col: value}};overlay 为 None 时两种累计一致(日差=0)。
    """
    snapshot = target_date

    result = {}
    for name, _, _ in _READY_ROWS:
        result[name] = 0
        result[name + "_prev"] = 0
    wb = openpyxl.load_workbook(orders_path, data_only=True)
    try:
        ws = wb["订单明细"]
        for r in range(3, ws.max_row + 1):
            gd = ws.cell(r, 5).value
            if gd is None or not str(gd).strip():
                continue
            gd = str(gd).strip()
            qty = _to_int(ws.cell(r, 12).value)
            if qty is None:
                continue
            d = _to_date(ws.cell(r, 7).value)
            if d is None:
                continue
            ov = overlay.get(gd) if overlay else None
            for name, cols, lead in _READY_ROWS:
                if d > snapshot + timedelta(days=lead):
                    continue
                if _cols_blank(ws, r, cols, ov):
                    result[name] += qty
                if _cols_blank(ws, r, cols, None):
                    result[name + "_prev"] += qty
    finally:
        wb.close()

    return result


def _cols_blank(ws, r, cols, ov):
    """判断某行在指定 A/B 列是否全部空白。ov 提供覆盖值(命中该列时替代单元格)。"""
    for c in cols:
        v = ov[c] if (ov is not None and c in ov) else ws.cell(r, c).value
        if not _is_blank(v):
            return False
    return True


def _is_blank(v):
    if v is None:
        return True
    if isinstance(v, str) and not v.strip():
        return True
    return False


def _to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        s = v.strip()
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    return None


def _to_int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    if isinstance(v, str):
        try:
            return int(float(v.strip()))
        except ValueError:
            return None
    return None
