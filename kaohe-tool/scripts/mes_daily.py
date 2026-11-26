# -*- coding: utf-8 -*-
"""按 生产日期 × 车间（SP/BC/LP）汇总 MES 投产表的 计划数量 / 当班完工，口径与每日产能脚本一致。"""
import openpyxl
from collections import defaultdict
from datetime import datetime, date

P = r'C:/Users/hlh/Documents/WeChat Files/wxid_x70c048rdj5g22/FileStorage/Temp/Copy/MES(6).xlsx'
TARGET = {'SP': 5000, 'BC': 1400, 'LP': 700}


def todate(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for f in ('%Y-%m-%d', '%Y/%m/%d', '%Y-%m-%d %H:%M:%S'):
        try:
            return datetime.strptime(s, f).date()
        except Exception:
            pass
    return None


def toint(v):
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return int(round(v))
    s = str(v).strip().replace(',', '')
    if not s:
        return 0
    try:
        return int(round(float(s)))
    except Exception:
        return 0


def dep_of(wc):
    wc = str(wc or '').upper()
    if 'SP成品' in wc:
        return 'SP'
    if 'BC' in wc and '线' in wc:
        return 'BC'
    if 'LP' in wc and '线' in wc:
        return 'LP'
    return None


def main():
    ws = openpyxl.load_workbook(P, data_only=True)['投产']
    agg = defaultdict(lambda: defaultdict(lambda: {'plan': 0, 'done': 0, 'rows': 0}))
    for r in range(2, ws.max_row + 1):
        d = todate(ws.cell(r, 1).value)
        if d is None or d.year != 2026 or d.month != 10:
            continue
        dep = dep_of(ws.cell(r, 3).value)
        if dep is None:
            continue
        a = agg[d][dep]
        a['plan'] += toint(ws.cell(r, 11).value)
        a['done'] += toint(ws.cell(r, 15).value)
        a['rows'] += 1

    print('日期       SP完工/计划/行   BC完工/计划/行   LP完工/计划/行   合计完工   合计计划   达成')
    tot = {'SP': [0, 0], 'BC': [0, 0], 'LP': [0, 0]}
    for d in sorted(agg):
        row = []
        sv = bv = lv = 0
        tv = 0
        for dep in ('SP', 'BC', 'LP'):
            a = agg[d].get(dep, {'plan': 0, 'done': 0, 'rows': 0})
            tot[dep][0] += a['done']
            tot[dep][1] += a['plan']
            row.append(f"{a['done']}/{a['plan']}/{a['rows']}")
            tv += a['done']
            if dep == 'SP':
                sv = a['done']
            elif dep == 'BC':
                bv = a['done']
            else:
                lv = a['done']
        base = TARGET['SP'] + TARGET['BC'] + TARGET['LP']
        print(f"{d}  {row[0]:>14}  {row[1]:>14}  {row[2]:>14}  {tv:>8}  {base:>8}  {tv / base:.1%}")
    print()
    print('10月累计 : SP', tot['SP'], 'BC', tot['BC'], 'LP', tot['LP'])
    print('上班天数 :', {k: sum(1 for d in agg if k in agg[d]) for k in ('SP', 'BC', 'LP')})


if __name__ == '__main__':
    main()
