# -*- coding: utf-8 -*-
"""把 MES(6) 投产表里缺失日期的明细行，追加到 MES(5) 的投产表末尾。

- 只追加 MES(5) 里尚不存在的生产日期，逐行 19 列（含 状态 / 工作中心 两个附加列）原样搬运
- 样式（字体/边框/对齐/数字格式）复制自原有末行，底色不复制（原表 19 列底色为手工零散高亮）
- 保存前自动 .bak 备份；追加后逐格比对旧区未变
"""
import argparse
import shutil
from collections import Counter

import openpyxl
from openpyxl.styles import PatternFill

COLS = 19


def day_of(v):
    return str(v).strip()[:10]


def read_export(path, dates):
    ws = openpyxl.load_workbook(path, data_only=True)['投产']
    out = {d: [] for d in dates}
    for r in range(2, ws.max_row + 1):
        d = day_of(ws.cell(r, 1).value)
        if d in out:
            out[d].append([ws.cell(r, c).value for c in range(1, COLS + 1)])
    return out


def snapshot(ws, rows):
    return [[ws.cell(r, c).value for c in range(1, COLS + 1)] for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', required=True)
    ap.add_argument('--source', required=True)
    ap.add_argument('--dates', nargs='+', required=True)
    args = ap.parse_args()

    data = read_export(args.source, set(args.dates))
    for d in args.dates:
        print(f'{d}: 源表 {len(data[d])} 行')
        if not data[d]:
            raise SystemExit(f'源表没有 {d} 的明细，终止')

    wb = openpyxl.load_workbook(args.target)
    ws = wb['投产']
    last = ws.max_row
    old_rows = list(range(2, last + 1))
    before = snapshot(ws, old_rows)
    print(f'目标表现有 {last - 1} 行明细，末行 {last}')

    existing = {day_of(ws.cell(r, 1).value) for r in old_rows}
    dup = [d for d in args.dates if d in existing]
    if dup:
        raise SystemExit(f'目标表已存在这些日期，避免重复追加: {dup}')

    shutil.copy2(args.target, args.target + '.bak')
    print(f'已备份 -> {args.target}.bak')

    r = last
    added = 0
    for d in args.dates:
        for row in data[d]:
            r += 1
            for c in range(1, COLS + 1):
                src = ws.cell(last, c)
                dst = ws.cell(r, c)
                dst.value = row[c - 1]
                dst.font = src.font.copy()
                dst.border = src.border.copy()
                dst.alignment = src.alignment.copy()
                dst.number_format = src.number_format
                dst.fill = PatternFill()
            added += 1

    wb.save(args.target)
    print(f'已追加 {added} 行，现共 {r - 1} 行明细')

    # 校验：旧区一格未变
    wb2 = openpyxl.load_workbook(args.target)
    ws2 = wb2['投产']
    after = snapshot(ws2, old_rows)
    diff = sum(1 for a, b in zip(before, after) for x, y in zip(a, b) if x != y)
    print(f'旧区逐格比对差异: {diff}')

    # 校验：新行与源表一致
    bad = 0
    for i, d in enumerate(args.dates):
        pass
    start = last + 1
    flat = [row for d in args.dates for row in data[d]]
    for i, row in enumerate(flat):
        got = [ws2.cell(start + i, c).value for c in range(1, COLS + 1)]
        if [str(x).strip() if x is not None else '' for x in got] != [str(x).strip() if x is not None else '' for x in row]:
            bad += 1
    print(f'新行与源表不一致行数: {bad}')
    print('状态分布:', Counter(ws2.cell(start + i, 18).value for i in range(len(flat))))


if __name__ == '__main__':
    main()
