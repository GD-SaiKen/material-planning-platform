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
  3. 提前期过滤: 上线日期 ≤ 数据日期 + lead + 2, 精机 lead=5、其余 lead=10。
     +2 由回归真值反推(7/28、7/29 两天 0% 误差): 数据日期+1+lead 会漏掉 8/10 上线的量,
     要再 +1(=文件名日期次日)才对得上。别改回 +1。

各工序跨行重叠是设计使然(8 行齐料 Σ ≫ 总产出 ~4.3×), 不要「去重修复」。
"""
from datetime import date, datetime, timedelta

import openpyxl

from .. import config

# 外采 = 其余 8 位联络员(排除罗萍/刘七妹/刘七妹精机M68)的 A/B 列
_EXTERNAL_COLS = (22, 23, 25, 26, 28, 29, 31, 32, 34, 35, 37, 38, 40, 41, 43, 44)

# (行名, 需全空白的 A/B 列, lead): 行名与 config.ROWS 的 name 一致
_READY_ROWS = [
    ("注塑", (13, 14), config.LEADTIME_OTHER),
    ("注塑（涂装）", (13,), config.LEADTIME_OTHER),
    ("注塑（组装）", (14,), config.LEADTIME_OTHER),
    ("五金（压铸，冲压）", (16, 17), config.LEADTIME_OTHER),
    ("精机", (19, 20), config.LEADTIME_JINGJI),
    ("外采", _EXTERNAL_COLS, config.LEADTIME_OTHER),
]


def extract_ready(orders_path, target_date):
    """一次加载订单明细, 返回 6 前工序行齐套数 {行名: int}。

    target_date = 数据日期(= 文件名日期 − 1)。提前期过滤阈值 = target_date + 2 + lead。
    """
    snapshot = target_date + timedelta(days=2)

    result = {name: 0 for name, _, _ in _READY_ROWS}
    wb = openpyxl.load_workbook(orders_path, data_only=True)
    try:
        ws = wb["订单明细"]
        for r in range(3, ws.max_row + 1):
            gongdan = ws.cell(r, 5).value
            if gongdan is None or not str(gongdan).strip():
                continue
            qty = _to_int(ws.cell(r, 12).value)
            if qty is None:
                continue
            d = _to_date(ws.cell(r, 7).value)
            if d is None:
                continue
            for name, cols, lead in _READY_ROWS:
                if d > snapshot + timedelta(days=lead):
                    continue
                if all(_is_blank(ws.cell(r, c).value) for c in cols):
                    result[name] += qty
    finally:
        wb.close()

    return result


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
