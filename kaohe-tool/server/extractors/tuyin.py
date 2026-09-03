# -*- coding: utf-8 -*-
"""齐套涂印V2 - 邮件 → 涂装/印刷 当日齐套数。

列结构(sheet1, 数据从 row10 起):
  涂装区: K(11)=涂装转料至仓库日期  N(14)=涂装齐套
  印刷区: T(20)=印刷转料至仓库日期  U(21)=印刷齐套
  (另有 D/F「涂印转料/涂印齐套」为涂装+印刷合并口径,不采用)
已验证基准(7/27~7/29): 涂装=4054/9901/7601  印刷=6467/5403/6801
"""
from datetime import date, datetime

import openpyxl


def extract_tuyin(v2_path, target_date):
    """按 转仓日期==date 汇总涂装/印刷齐套。返回 {'涂装': int, '印刷': int}。

    若该日期两区都无数据,返回空 dict(表示'无数据,不应写入')。
    """
    wb = openpyxl.load_workbook(v2_path, data_only=True)
    try:
        ws = wb["sheet1"]
        result = {"涂装": 0, "印刷": 0}
        found = False
        for r in range(10, ws.max_row + 1):
            # 涂装区 K(11)/N(14)
            d_tz = _to_date(ws.cell(r, 11).value)
            v_tz = _to_int(ws.cell(r, 14).value)
            if d_tz == target_date and v_tz is not None:
                result["涂装"] += v_tz
                found = True
            # 印刷区 T(20)/U(21)
            d_ys = _to_date(ws.cell(r, 20).value)
            v_ys = _to_int(ws.cell(r, 21).value)
            if d_ys == target_date and v_ys is not None:
                result["印刷"] += v_ys
                found = True
        return result if found else {}
    finally:
        wb.close()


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
