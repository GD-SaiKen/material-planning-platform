# -*- coding: utf-8 -*-
"""把 MES 投产表的「组装产出套数」（生产日期 × 车间 汇总当班完工）填进中宇报表的 Sheet2 矩阵。

口径与每日产能脚本 build_capacity.py 完全一致：
  投产 sheet 按 生产日期(col A) × 工作中心(col C 判定 SP/BC/LP) 累加 计划数量(col K) / 当班完工(col O)，
  不做工序去重（与日考核产出块口径相同）。

Sheet2 结构：A=入库日期(Excel 序列), B=SP组装车间, C=BC组装车间, D=LP组装车间；
每月末有一行「X月汇总」（绿色底），可选写入 =SUM 公式。

用法：
  python fill_sheet2.py --mes MES.xlsx --target 中宇产能表.xlsx --date 2026-10-29 --dry-run
  python fill_sheet2.py --mes MES.xlsx --target 中宇产能表.xlsx --backfill-from 2026-10-08
"""
import argparse
import shutil
import sys
from collections import defaultdict
from datetime import datetime, date, timedelta

import openpyxl

MES_SHEET = '投产'
MES_DATE, MES_WC, MES_PLAN, MES_DONE = 1, 3, 11, 15
EXCEL_EPOCH = date(1899, 12, 30)
DEP_COLS = {'SP': 2, 'BC': 3, 'LP': 4}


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


def serial_of(d):
    return (d - EXCEL_EPOCH).days


def load_mes(path):
    ws = openpyxl.load_workbook(path, data_only=True)[MES_SHEET]
    agg = defaultdict(lambda: {'SP': 0, 'BC': 0, 'LP': 0})
    rows = defaultdict(int)
    for r in range(2, ws.max_row + 1):
        d = todate(ws.cell(r, MES_DATE).value)
        if d is None:
            continue
        dep = dep_of(ws.cell(r, MES_WC).value)
        if dep is None:
            continue
        agg[d][dep] += toint(ws.cell(r, MES_DONE).value)
        rows[d] += 1
    return agg, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mes', required=True)
    ap.add_argument('--target', required=True)
    ap.add_argument('--date', help='要填的日期 YYYY-MM-DD；省略则取 MES 里最新一天')
    ap.add_argument('--backfill-from', help='从该日期起把所有有数据的日期全部填上')
    ap.add_argument('--month-sum', action='store_true', help='同时给「X月汇总」行写 =SUM 公式')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--no-backup', action='store_true')
    args = ap.parse_args()

    agg, rows = load_mes(args.mes)
    if not agg:
        print('MES 投产表没有可识别的组装产出数据')
        return 1
    latest = max(agg)
    print(f'MES 投产数据范围: {min(agg)} ~ {latest}，共 {len(agg)} 个生产日期')

    if args.backfill_from:
        start = datetime.strptime(args.backfill_from, '%Y-%m-%d').date()
        targets = sorted(d for d in agg if d >= start)
    else:
        d = datetime.strptime(args.date, '%Y-%m-%d').date() if args.date else latest
        targets = [d]
        if d not in agg:
            print(f'!! MES 投产表里没有生产日期 {d} 的记录（最新只到 {latest}）')
            return 2

    wb = openpyxl.load_workbook(args.target)
    if 'Sheet2' not in wb.sheetnames:
        print("目标工作簿没有 Sheet2")
        return 3
    ws = wb['Sheet2']

    hdr = [ws.cell(3, c).value for c in range(1, 5)]
    if hdr != ['入库日期', 'SP组装车间', 'BC组装车间', 'LP组装车间']:
        print('Sheet2 表头与预期不符:', hdr)
        return 4

    # A 列 序列日期 -> 行号
    rowmap = {}
    for r in range(4, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, (int, float)) and 40000 < v < 60000:
            rowmap[int(v)] = r

    month_rows = defaultdict(list)  # 月份 -> 该月数据行
    for r in range(4, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, (int, float)) and 40000 < v < 60000:
            month_rows[(EXCEL_EPOCH + timedelta(days=int(v))).strftime('%Y-%m')].append(r)

    plan = []
    missing = []
    for d in targets:
        s = serial_of(d)
        r = rowmap.get(s)
        if r is None:
            missing.append(d)
            continue
        vals = [agg[d]['SP'], agg[d]['BC'], agg[d]['LP']]
        plan.append((d, r, vals, rows[d]))

    print()
    print(f'{"日期":<12}{"行号":<6}{"SP组装车间":>12}{"BC组装车间":>12}{"LP组装车间":>12}{"合计":>9}{"MES行数":>8}')
    for d, r, vals, n in plan:
        print(f'{str(d):<12}{r:<6}{vals[0]:>12}{vals[1]:>12}{vals[2]:>12}{sum(vals):>9}{n:>8}')
    if missing:
        print('!! 这些日期在 Sheet2 里没有对应行:', [str(x) for x in missing])

    if args.dry_run:
        print('\n[干跑] 未写入任何内容')
        return 0
    if not plan:
        print('没有可写入的数据')
        return 5

    if not args.no_backup:
        bak = args.target + '.bak'
        shutil.copy2(args.target, bak)
        print(f'\n已备份原文件 -> {bak}')

    for d, r, vals, _ in plan:
        for dep, col in DEP_COLS.items():
            ws.cell(r, col).value = vals[0] if dep == 'SP' else (vals[1] if dep == 'BC' else vals[2])
            ws.cell(r, col).number_format = 'General'

    if args.month_sum:
        for ym, rs in month_rows.items():
            if not rs:
                continue
            srow = max(rs) + 1
            first, last = min(rs), max(rs)
            if str(ws.cell(srow, 1).value or '').endswith('汇总'):
                for col in (2, 3, 4):
                    ws.cell(srow, col).value = f'=SUM({openpyxl.utils.get_column_letter(col)}{first}:{openpyxl.utils.get_column_letter(col)}{last})'
                    ws.cell(srow, col).number_format = 'General'

    wb.save(args.target)
    print(f'已写入 {len(plan)} 天数据 -> {args.target}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
