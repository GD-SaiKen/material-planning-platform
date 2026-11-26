# -*- coding: utf-8 -*-
"""以 XML 注入方式，把缺失日期的投产明细追加到 MES(5) 的「投产」表。

不动 openpyxl，直接改写 xl/worksheets/sheet1.xml：
- 新行样式取自原末行各列（s= 编号），文字用 inlineStr，数值用 <v>
- T 列复刻 VLOOKUP(G:G,G:S,13,0)，U 列复刻 IF(T=S,1,0)，并写入算好的缓存值
- 同步扩展 <dimension> 与 xl/tables/table1.xml 的 ref/autoFilter
- 其余部件（透视表、缓存、共享字符串、样式）逐字节保留
"""
import argparse
import re
import shutil
import zipfile
from copy import copy

import openpyxl
from openpyxl.utils import get_column_letter

SHEET_PART = 'xl/worksheets/sheet1.xml'
TABLE_PART = 'xl/tables/table1.xml'
STYLE_COLS = 21  # A..U


def xml_escape(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def col_style_map(sheet_xml, row_ref):
    m = re.search(r'<row r="%d"[^>]*>(.*?)</row>' % row_ref, sheet_xml, re.S)
    if not m:
        raise SystemExit(f'找不到第 {row_ref} 行')
    styles = {}
    for cm in re.finditer(r'<c r="([A-Z]+)%d"([^>]*)>' % row_ref, m.group(1)):
        col, attrs = cm.group(1), cm.group(2)
        s = re.search(r's="(\d+)"', attrs)
        styles[col] = s.group(1) if s else None
    return styles


def build_row(r, values, styles, first_match):
    """values: A..S 的 19 个值；styles: {列字母: 样式号}"""
    parts = []
    for i, v in enumerate(values):
        col = get_column_letter(i + 1)
        s = styles.get(col)
        s_attr = f' s="{s}"' if s else ''
        if v is None or (isinstance(v, str) and v == ''):
            parts.append(f'<c r="{col}{r}"{s_attr}/>')
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            parts.append(f'<c r="{col}{r}"{s_attr}><v>{v}</v></c>')
        else:
            parts.append(f'<c r="{col}{r}"{s_attr} t="inlineStr"><is><t xml:space="preserve">{xml_escape(v)}</t></is></c>')
    # T 列：VLOOKUP(G:G,G:S,13,0) 的缓存值
    tv = first_match
    sT = styles.get('T')
    sT_attr = f' s="{sT}"' if sT else ''
    parts.append(f'<c r="T{r}"{sT_attr} t="str"><f>VLOOKUP(G{r},G:S,13,0)</f><v>{xml_escape(tv)}</v></c>')
    # U 列：IF(T=S,1,0)
    uv = 1 if tv == values[18] else 0
    sU = styles.get('U')
    sU_attr = f' s="{sU}"' if sU else ''
    parts.append(f'<c r="U{r}"{sU_attr}><f>IF(T{r}=S{r},1,0)</f><v>{uv}</v></c>')
    return f'<row r="{r}" spans="1:21" x14ac:dyDescent="0.15">' + ''.join(parts) + '</row>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', required=True)
    ap.add_argument('--source', required=True)
    ap.add_argument('--dates', nargs='+', required=True)
    args = ap.parse_args()

    src = openpyxl.load_workbook(args.source, data_only=True)['投产']
    want = set(args.dates)
    new_rows = []
    for r in range(2, src.max_row + 1):
        d = str(src.cell(r, 1).value).strip()[:10]
        if d in want:
            new_rows.append([src.cell(r, c).value for c in range(1, 20)])
    if not new_rows:
        raise SystemExit('源表没有目标日期的明细')

    zin = zipfile.ZipFile(args.target)
    sheet_xml = zin.read(SHEET_PART).decode('utf8')

    rows = [int(m.group(1)) for m in re.finditer(r'<row r="(\d+)"', sheet_xml)]
    last = max(rows)
    styles = col_style_map(sheet_xml, last)
    print(f'原末行 {last}，样式: {styles}')

    # 工单号 -> 首次出现行的 S(工作中心) 值，用于复刻 VLOOKUP(...,13,0)
    g_col = {}
    for rm in re.finditer(r'<row r="(\d+)"[^>]*>(.*?)</row>', sheet_xml, re.S):
        rr = int(rm.group(1))
        if rr < 2:
            continue
        g = re.search(r'<c r="G%d"[^>]*>(?:<is><t[^>]*>([^<]*)</t></is>|<v>([^<]*)</v>)' % rr, rm.group(2))
        s = re.search(r'<c r="S%d"[^>]*>(?:<is><t[^>]*>([^<]*)</t></is>|<v>([^<]*)</v>)' % rr, rm.group(2))
        if g and s:
            gv = (g.group(1) if g.group(1) is not None else g.group(2))
            sv = (s.group(1) if s.group(1) is not None else s.group(2))
            if gv and gv not in g_col:
                g_col[gv] = sv

    shutil.copy2(args.target, args.target + '.xmlbak')
    print(f'已备份 -> {args.target}.xmlbak')

    chunks = []
    for i, vals in enumerate(new_rows):
        r = last + 1 + i
        gv = str(vals[6])
        chunks.append(build_row(r, vals, styles, g_col.get(gv, vals[18])))
    new_xml = sheet_xml.replace('</sheetData>', ''.join(chunks) + '</sheetData>', 1)

    new_last = last + len(new_rows)
    new_xml, n1 = re.subn(r'<dimension ref="A1:[A-Z]+\d+"/>', f'<dimension ref="A1:Z{new_last}"/>', new_xml, count=1)
    print(f'dimension 更新 {n1} 处')

    table_xml = zin.read(TABLE_PART).decode('utf8')
    table_xml, n2 = re.subn(r'ref="A1:R\d+"', f'ref="A1:R{new_last}"', table_xml)
    print(f'表对象 ref 更新 {n2} 处')

    tmp = args.target + '.tmp'
    with zipfile.ZipFile(args.target) as zi, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename == SHEET_PART:
                data = new_xml.encode('utf8')
            elif item.filename == TABLE_PART:
                data = table_xml.encode('utf8')
            zo.writestr(item, data)
    shutil.move(tmp, args.target)

    print(f'已追加 {len(new_rows)} 行，末行 {new_last}')


if __name__ == '__main__':
    main()
