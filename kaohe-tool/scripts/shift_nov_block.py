# -*- coding: utf-8 -*-
"""把 11 月两个块的日列数据整体前移一格，使「表头日期 = 数据日期」。

背景：11 月块 E=11-02 空、F(11-03) 装的是 11-02 的数据、G(11-04) 装的是 11-03 的数据。
做法：对每个数据行把 F..K 的内容左移一列（F->E, G->F …），清空 K；表头不动。
      只重写引用了日列的公式（涂装/印刷的累计列 S=R+F / T=S+G），其余一格不动。
"""
import argparse
import shutil
from copy import copy

import openpyxl
from openpyxl.utils import get_column_letter

DAY_FIRST, DAY_LAST = 5, 11          # E..K
ROWS_QILIAO = list(range(62, 70))    # 11月齐料 8 行（62-69）
ROWS_CHUCHU = list(range(72, 75))    # 11月产出 3 行（72-74）


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', required=True)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()

    wb = openpyxl.load_workbook(args.target)
    ws = wb['日考核']

    # 前置校验：确认 E 空、F/G 有值、表头是 11-02 起
    hdr = [ws.cell(61, c).value for c in range(DAY_FIRST, DAY_FIRST + 7)]
    assert str(hdr[0])[:10] == '2026-11-02', f'11月齐料块表头不是 11-02 起: {hdr}'
    print('齐料块表头:', [str(x)[:10] for x in hdr])
    print('产出块表头:', [str(ws.cell(71, c).value)[:10] for c in range(DAY_FIRST, DAY_FIRST + 7)])

    print('迁移前 E/F/G 值：')
    for r in ROWS_QILIAO + ROWS_CHUCHU:
        print(' ', r, [ws.cell(r, c).value for c in (5, 6, 7)])

    if args.dry_run:
        print('[干跑] 未写入')
        return 0

    shutil.copy2(args.target, args.target + '.bak2')
    print('已备份 ->', args.target + '.bak2')

    for r in ROWS_QILIAO + ROWS_CHUCHU:
        for c in range(DAY_FIRST, DAY_LAST):        # E..J 依次取右边一格
            src, dst = ws.cell(r, c + 1), ws.cell(r, c)
            dst.value = src.value
            dst._style = copy(src._style)
        ws.cell(r, DAY_LAST).value = None               # 清空 K

    # 涂装/印刷（68/69）的累计列引用了日列，跟着改写
    for r in (68, 69):
        ws.cell(r, 19).value = f'=R{r}+E{r}'   # S = R + E（11-02）
        ws.cell(r, 20).value = f'=S{r}+F{r}'   # T = S + F（11-03）

    # 累计列标题同样晚了一天：R..X = 11/1前..11/7前（脚本按标题找累计列，不改会写错列）
    for k in range(7):
        ws.cell(61, 18 + k).value = '11/%d前完成套数' % (1 + k)
    print('累计列标题改为:', [ws.cell(61, c).value for c in range(18, 25)])

    wb.save(args.target)
    print('已前移；迁移后 E/F/G：')
    wb2 = openpyxl.load_workbook(args.target)
    ws2 = wb2['日考核']
    for r in ROWS_QILIAO + ROWS_CHUCHU:
        print(' ', r, [ws2.cell(r, c).value for c in (5, 6, 7)])
    print('S68/T68 =', ws2['S68'].value, ws2['T68'].value)
    return 0


if __name__ == '__main__':
    main()
