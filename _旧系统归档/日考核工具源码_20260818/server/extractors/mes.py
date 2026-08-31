# -*- coding: utf-8 -*-
"""MES 投产/汇总 → 组装车间日产出与已投未入。

列结构(投产 sheet, header row1):
  col1=生产日期  col3=工作中心  col15=当班完工
已验证基准(7/27~7/29): SP=5294/5450/5412  BC=688/816/560  LP=582/450/450
"""
from datetime import date, datetime, timedelta

import openpyxl


def extract_output(mes_path, target_date):
    """读 MES「投产」sheet,按 工作中心前缀(SP/BC/LP) × 生产日期==date 汇总「当班完工」。

    返回 {'SP': int, 'BC': int, 'LP': int}。若该日期无任何产出记录,返回空 dict(表示'无数据,不应写入')。
    """
    wb = openpyxl.load_workbook(mes_path, read_only=True, data_only=True)
    try:
        ws = wb["投产"]
        result = {"SP": 0, "BC": 0, "LP": 0}
        found = False
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] is None:
                continue
            d = _to_date(row[0])
            if d != target_date:
                continue
            dept = _map_worksite(row[2])
            if dept not in result:
                continue
            val = _to_int(row[14])
            if val is not None:
                result[dept] += val
                found = True
        return result if found else {}
    finally:
        wb.close()


def extract_wip(mes_path):
    """读 MES「汇总」sheet 的 已投未入,按 组装线前缀(SP/BC/LP) 汇总。

    汇总是透视表,数值列被日期格式污染(显示成 1900-xx-xx),须读底层数字。
    列: col1=行标签(投产线)  col8=组装线  col5=已投未入  col11=已投未入汇总。
    注:此函数为次要能力,未参与 6 行实算写回,语义待录入员复核。
    """
    wb = openpyxl.load_workbook(mes_path, read_only=True, data_only=True)
    try:
        ws = wb["汇总"]
        result = {"SP": 0, "BC": 0, "LP": 0}
        for row in ws.iter_rows(min_row=2, values_only=True):
            dept = _map_worksite(row[7])  # col8 = 组装线
            if dept not in result:
                continue
            val = _to_int_serial(row[4])  # col5 = 已投未入(底层数字)
            if val is not None:
                result[dept] += val
        return result
    finally:
        wb.close()


def _map_worksite(site):
    if site is None:
        return ""
    upper = str(site).upper()
    if "SP" in upper:
        return "SP"
    if "BC" in upper:
        return "BC"
    if "LP" in upper:
        return "LP"
    return ""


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


def _to_int_serial(v):
    """透视表数值列可能以 datetime 呈现(日期格式污染),转回底层数字。"""
    if isinstance(v, datetime):
        # openpyxl 的 datetime 可直接转 Excel 序列号
        return int(openpyxl.utils.datetime.to_excel(v))
    if isinstance(v, date):
        return int(openpyxl.utils.datetime.to_excel(datetime(v.year, v.month, v.day)))
    return _to_int(v)
