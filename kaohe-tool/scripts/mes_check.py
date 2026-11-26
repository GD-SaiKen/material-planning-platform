# -*- coding: utf-8 -*-
import openpyxl
from collections import defaultdict
from datetime import datetime, date

P = r'C:/Users/hlh/Documents/WeChat Files/wxid_x70c048rdj5g22/FileStorage/Temp/Copy/MES(6).xlsx'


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
    wb = openpyxl.load_workbook(P, data_only=True)
    ws = wb['投产']
    agg = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    other_wc = defaultdict(int)
    for r in range(2, ws.max_row + 1):
        d = todate(ws.cell(r, 1).value)
        if d is None:
            continue
        wc = ws.cell(r, 3).value
        dep = dep_of(wc)
        if dep is None:
            other_wc[str(wc)] += 1
            continue
        a = agg[d][dep]
        a[0] += toint(ws.cell(r, 11).value)
        a[1] += toint(ws.cell(r, 15).value)
        a[2] += 1
    ds = sorted(agg)
    print('日期范围', ds[0], '~', ds[-1], '共', len(ds), '天')
    for d in ds[-8:]:
        print(d, {k: tuple(v) for k, v in sorted(agg[d].items())})
    print('--- 非组装工作中心样例 ---')
    for k, v in sorted(other_wc.items(), key=lambda x: -x[1])[:12]:
        print(repr(k), v)


if __name__ == '__main__':
    main()
