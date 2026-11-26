# -*- coding: utf-8 -*-
"""按 10 月块的标准结构重建 11 月块的前两列，使「表头日期 = 数据日期」。

10 月块的结构基准（从表里核对得出）：
  日列 E..K 与累计列 R..X 同日期：E(10-26) ↔ R("10/26前")，X ↔ K
  首日 E 是常量，F..K 用 =S-R、=T-S 递推
  累计 R..X = 截至当日的累计完成套数

11 月块现状：E 空、F=11-02 的数、G=11-03 的数；累计 R=截至 11-01、S=截至 11-02、T=截至 11-03（整体晚一天）。
重建目标：E=11-02(常量)、F=11-03(公式)、R=截至 11-02、S=截至 11-03、G/T 空出来给新的一天。
"""
import argparse
import shutil

import openpyxl
from copy import copy

DAY_FIRST = 5          # E
ROWS_QILIAO = list(range(62, 70))
ROWS_CHUCHU = list(range(72, 75))
FMT = '11/%d前完成套数'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True, help='原始底稿（未改过的）')
    ap.add_argument('--out', required=True, help='重建后的底稿')
    args = ap.parse_args()

    vals = openpyxl.load_workbook(args.src, data_only=True)
    wv = vals['日考核']
    shutil.copy2(args.src, args.out)
    wb = openpyxl.load_workbook(args.out)
    ws = wb['日考核']

    assert str(ws.cell(61, 5).value)[:10] == '2026-11-02', '11月齐料块表头不是 11-02 起'

    touched = []
    for r in ROWS_QILIAO:
        d1 = wv.cell(r, 6).value      # 11-02 当日值（现在放在 F）
        d2 = wv.cell(r, 7).value      # 11-03 当日值（现在放在 G）
        c0 = wv.cell(r, 18).value     # R：截至 11-01
        c1 = wv.cell(r, 19).value     # S：截至 11-02
        c2 = wv.cell(r, 20).value     # T：截至 11-03
        if None in (d1, d2, c0, c1, c2):
            print('  跳过（数据不全）', r, [d1, d2, c0, c1, c2])
            continue
        assert c0 + d1 == c1, f'第{r}行 累计不连续: {c0}+{d1}!={c1}'
        assert c1 + d2 == c2, f'第{r}行 累计不连续: {c1}+{d2}!={c2}'

        # 日列：E 常量、F 公式，G..K 清空
        ws.cell(r, 5).value = d1
        ws.cell(r, 5)._style = copy(ws.cell(r, 6)._style)
        ws.cell(r, 6).value = f'=S{r}-R{r}'
        for c in range(7, 12):
            ws.cell(r, c).value = None
        # 累计列：R=截至11-02、S=截至11-03，T 起清空（留给新一天）
        ws.cell(r, 18).value = c1
        ws.cell(r, 19).value = c2
        for c in range(20, 25):
            ws.cell(r, c).value = None
        touched.append((r, d1, d2, c1, c2))

    # 产出块没有「按日累计列」（R/S/T 是已投未入/入库汇总），只需把日值左移一格
    for r in ROWS_CHUCHU:
        for c in range(5, 11):
            src_cell, dst = ws.cell(r, c + 1), ws.cell(r, c)
            dst.value = src_cell.value
            dst._style = copy(src_cell._style)
        ws.cell(r, 11).value = None

    # 累计列标题回到与日列同日期：R..X = 11/2前..11/8前
    for k in range(7):
        ws.cell(61, 18 + k).value = FMT % (2 + k)

    # 订单完成率 / 配套套数先指向当前最新的累计列（S），运行脚本时会再自动重写
    for r in ROWS_QILIAO:
        if isinstance(ws.cell(r, 25).value, str) or ws.cell(r, 25).value is None:
            ws.cell(r, 25).value = f'=S{r}/242183'
        if isinstance(ws.cell(r, 26).value, str) or ws.cell(r, 26).value is None:
            ws.cell(r, 26).value = f'=S{r}-$M$75'

    wb.save(args.out)
    print('重建完成，明细：')
    for r, d1, d2, c1, c2 in touched:
        print(f'  行{r}: E(11-02)={d1}  F(11-03)=公式  R(11/2前)={c1}  S(11/3前)={c2}')
    print('累计列标题:', [ws.cell(61, c).value for c in range(18, 25)])
    return 0


if __name__ == '__main__':
    main()
