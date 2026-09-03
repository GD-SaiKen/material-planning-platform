# -*- coding: utf-8 -*-
"""MES 投产 → 组装车间日产出。

MES 改版(8/18 起):
  sheet 名随机(Sheet0 等),按「行1含 当班完工 列」动态定位;文件名随机哈希,由 config 按内容识别。
  列结构不变: col1=生产日期  col3=工作中心  col15=当班完工。

组装线精确匹配(排除前工序):
  SP = 工作中心含「SP成品」(如 SP~06线SP成品6线)
  BC = 含「BC」且含「线」(如 BC~09线三楼装配线)
  LP = 含「LP」且含「线」
  注塑/压铸/五金CNC/机加齿盘 等前工序不含上述特征,一律不计入。

已验证基准(8/18 全量): SP=5280 BC=1129 LP=839 ; 8/17: SP=4800 BC=1103 LP=730
"""
from datetime import date, datetime, timedelta

import openpyxl

# MES 文件 dimension 常为 A1:A1(导出工具未正确写 dimension),read_only 下 ws.max_row/max_column
# 会误报 1/1。用远大于实际行数的上界(实际 ~39509 行)显式迭代,读完自动停。
_MAX_ROWS = 5_000_000
_MAX_COLS = 18


def _find_output_sheet(wb):
    """在 wb 里找行1含「当班完工」列的 sheet(兼容 Sheet0/投产 等命名)。找不到返回 None。"""
    for name in wb.sheetnames:
        ws = wb[name]
        for row in ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=_MAX_COLS, values_only=True):
            hdr = [str(v).strip() if v is not None else "" for v in row]
            if "当班完工" in hdr:
                return ws
    return None


def extract_output(mes_path, target_date):
    """按 工作中心(成品线) × 生产日期==target_date 汇总「当班完工」为 SP/BC/LP。

    返回 {'SP': int, 'BC': int, 'LP': int}。若该日期无任何产出记录,返回空 dict(表示'无数据,不应写入')。
    """
    wb = openpyxl.load_workbook(mes_path, read_only=True, data_only=True)
    try:
        ws = _find_output_sheet(wb)
        if ws is None:
            return {}
        result = {"SP": 0, "BC": 0, "LP": 0}
        found = False
        for row in ws.iter_rows(min_row=2, max_row=_MAX_ROWS, min_col=1, max_col=_MAX_COLS, values_only=True):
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


def sp_weekend_tail(mes_path, target_date):
    """检测 target_date 前一日(周末)是否有 休息班 SP成品线 当班完工 >0,返回该尾数(int)。

    真值表会把周末休息班补投并入次日列;工具按 MES 精确归日,故 SP 会少这部分尾数。
    用于在 UI 提示(算法不硬凑)。非周末(前一日周一~周五)或无线班 SP 时返回 0。
    """
    prev = target_date - timedelta(days=1)
    if prev.weekday() < 5:  # 前一日报 0~4 = 周一~周五,不存在周末休息班
        return 0

    wb = openpyxl.load_workbook(mes_path, read_only=True, data_only=True)
    try:
        ws = _find_output_sheet(wb)
        if ws is None:
            return 0
        tail = 0
        for row in ws.iter_rows(min_row=2, max_row=_MAX_ROWS, min_col=1, max_col=_MAX_COLS, values_only=True):
            if row[0] is None:
                continue
            if _to_date(row[0]) != prev:
                continue
            site = str(row[2]).upper() if row[2] else ""
            if "SP成品" not in site:
                continue
            shift = str(row[1]).strip() if row[1] is not None else ""
            if shift != "休息":
                continue
            val = _to_int(row[14])
            if val is not None:
                tail += val
        return tail
    finally:
        wb.close()


def _map_worksite(site):
    """成品线精确匹配: SP成品→SP、BC+线→BC、LP+线→LP;其余(前工序)返回''。"""
    if site is None:
        return ""
    upper = str(site).upper()
    if "SP成品" in upper:
        return "SP"
    if "BC" in upper and "线" in upper:
        return "BC"
    if "LP" in upper and "线" in upper:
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
