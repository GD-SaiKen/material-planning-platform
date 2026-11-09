# -*- coding: utf-8 -*-
"""把 MES 的每日投产数、入库数写进月计划表的「计划达成汇总」sheet（投入数 / 入库数 两列）。

用法：
    python update_summary.py --mes "MES(7).xlsx" --plan "LP2026年10月计划_更新.xlsx" "BC 2026年10月计划_更新.xlsx"

口径（与月计划明细页一致）：
    投产数(投入数) = 投产 sheet 按 工作中心前缀(LP/BC/SP) + 生产日期 汇总 当班完工
    入库数        = 入库 sheet 单据名称=成品生产入库单、部门=XX组装车间、来源以 5104- 开头，按 处理日期 汇总 数量
    （入库必须排除 5106- 的组合品/零件单，否则一天会多出两三千）
"""
import argparse
import collections
import json
import os
import re
import zipfile

import openpyxl
from openpyxl.utils import column_index_from_string, get_column_letter

CELL_RE = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)


def num(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(',', '').strip() or 0)
    except Exception:
        return 0.0


def load_mes(path, prefix, ym):
    """ym: '2026-10'"""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    prod_sheet = next(n for n in wb.sheetnames if '投产' in n)
    recv_sheet = next(n for n in wb.sheetnames if '入库' in n)
    prod, recv = collections.defaultdict(float), collections.defaultdict(float)

    ws = wb[prod_sheet]
    hdr = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ci = {k: i for i, k in enumerate(hdr) if isinstance(k, str)}
    c_date, c_wc, c_qty = ci['生产日期'], ci['工作中心'], ci['当班完工']
    for row in ws.iter_rows(min_row=2, values_only=True):
        wc, d, q = row[c_wc], str(row[c_date])[:10], num(row[c_qty])
        if isinstance(wc, str) and d.startswith(ym):
            prod[(wc.split('~')[0], d)] += q

    ws = wb[recv_sheet]
    hdr = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    ci = {k: i for i, k in enumerate(hdr) if isinstance(k, str)}
    c_dep, c_date, c_qty, c_name, c_src = ci['部门'], ci['处理日期'], ci['数量'], ci['单据名称'], ci['来源']
    for row in ws.iter_rows(min_row=2, values_only=True):
        dep, d, q, name, src = row[c_dep], row[c_date], num(row[c_qty]), row[c_name], row[c_src]
        if name != '成品生产入库单':
            continue
        if not isinstance(src, str) or not src.startswith(prefix):
            continue
        ds = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
        if ds.startswith(ym):
            recv[(str(dep), ds)] += q
    wb.close()
    return prod, recv


def norm(s):
    if s is None:
        return ''
    t = str(s).replace('\n', '').replace(' ', '').strip()
    return t.replace('(', '').replace(')', '').replace('（', '').replace('）', '')


# ---------- XML 写入（与 update_plan.py 同一套，勿改成 openpyxl 保存） ----------
def colidx(letters):
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def make_num(ref, attrs, val):
    m = re.search(r'\ss="(\d+)"', attrs)
    sa = ' s="%s"' % m.group(1) if m else ''
    v = ('%d' % val) if abs(val - round(val)) < 1e-9 else ('%g' % val)
    return '<c r="%s"%s><v>%s</v></c>' % (ref, sa, v)


def process_sheet(xml, cells):
    by_row = {}
    for ref, v in cells.items():
        by_row.setdefault(int(re.match(r'^[A-Z]+(\d+)$', ref).group(1)), {})[ref] = v
    out, pos = [], 0
    for rm in re.finditer(r'<row r="(\d+)"([^>]*)>(.*?)</row>', xml, re.S):
        rnum = int(rm.group(1))
        if rnum not in by_row:
            continue
        out.append(xml[pos:rm.start()])
        head = '<row r="%d"%s>' % (rnum, rm.group(2))
        pieces, last = [], 0
        for cm in CELL_RE.finditer(rm.group(3)):
            if cm.start() > last:
                pieces.append((None, None, rm.group(3)[last:cm.start()]))
            pieces.append((cm.group(1) + cm.group(2), colidx(cm.group(1)), cm.group(0)))
            last = cm.end()
        if last < len(rm.group(3)):
            pieces.append((None, None, rm.group(3)[last:]))
        for ref, val in by_row[rnum].items():
            hit = [i for i, p in enumerate(pieces) if p[0] == ref]
            letters = re.match(r'^[A-Z]+', ref).group(0)
            if hit:
                i = hit[0]
                am = re.match(r'<c r="[A-Z]+\d+"([^>]*?)(?:/>|>)', pieces[i][2])
                pieces[i] = (ref, colidx(letters), make_num(ref, am.group(1) if am else '', val))
            else:
                ins = len(pieces)
                for i, p in enumerate(pieces):
                    if p[1] is not None and p[1] > colidx(letters):
                        ins = i
                        break
                pieces.insert(ins, (ref, colidx(letters), make_num(ref, '', val)))
        out.append(head + ''.join(p[2] for p in pieces) + '</row>')
        pos = rm.end()
    out.append(xml[pos:])
    return ''.join(out)


def write_xlsx(src, dst, sheet_cells):
    zin = zipfile.ZipFile(src)
    wbx = zin.read('xl/workbook.xml').decode('utf-8')
    rels = zin.read('xl/_rels/workbook.xml.rels').decode('utf-8')
    parts = {}
    for name in sheet_cells:
        rid = re.search(r'<sheet name="%s"[^>]*r:id="(rId\d+)"' % re.escape(name), wbx).group(1)
        t = re.search(r'<Relationship Id="%s"[^>]*Target="([^"]+)"' % rid, rels).group(1).lstrip('/')
        parts[t if t.startswith('xl/') else 'xl/' + t] = name
    zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        if item.filename == 'xl/calcChain.xml':
            continue
        data = zin.read(item.filename)
        if item.filename == '[Content_Types].xml':
            data = re.sub(r'<Override PartName="/xl/calcChain\.xml"[^>]*/>', '', data.decode('utf-8')).encode('utf-8')
        elif item.filename == 'xl/_rels/workbook.xml.rels':
            data = re.sub(r'<Relationship[^>]*calcChain[^>]*/>', '', data.decode('utf-8')).encode('utf-8')
        elif item.filename in parts:
            data = process_sheet(data.decode('utf-8'), sheet_cells[parts[item.filename]]).encode('utf-8')
        elif item.filename == 'xl/workbook.xml':
            t = data.decode('utf-8')
            def _calcpr(m):
                attrs = re.sub(r'\s*fullCalcOnLoad="[^"]*"', '', m.group(1))
                return '<calcPr%s fullCalcOnLoad="1"/>' % attrs
            t = re.sub(r'<calcPr([^>]*?)/>', _calcpr, t, count=1)
            data = t.encode('utf-8')
        zout.writestr(item, data)
    zout.close()
    zin.close()


# ---------- 主流程 ----------
def check_total(ws, *cols):
    """静态检查「总计」行的公式是否漏掉某一周的「小计」（不依赖重算）。"""
    subtotal_rows, total_row = set(), None
    for r in range(1, ws.max_row + 1):
        a = norm(ws.cell(r, 1).value)
        if a == '小计':
            subtotal_rows.add(r)
        elif a == '总计':
            total_row = r
    if not total_row or not subtotal_rows:
        return []
    warn = []
    for c in cols:
        f = ws.cell(total_row, c).value
        if not isinstance(f, str) or not f.startswith('='):
            continue
        rows = {int(m) for m in re.findall(r'[A-Z]+(\d+)', f)}
        miss = sorted(subtotal_rows - rows)
        if miss:
            warn.append('%s%d 公式 %s 漏了小计行 %s' %
                        (get_column_letter(c), total_row, f, ','.join(str(x) for x in miss)))
    return warn


def run(plan_path, prod, recv, ym, dry, out_suffix):
    wb = openpyxl.load_workbook(plan_path, data_only=True)
    result = {}
    for sh in wb.sheetnames:
        if '达成汇总' not in sh:
            continue
        ws = wb[sh]
        title = norm(ws.cell(1, 1).value)
        m = re.search(r'(LP|BC|SP)\s*组装', title)
        if not m:
            continue
        shop = m.group(1)
        dep = shop + '组装车间'
        # 表头：找含 "投产日期" 的那一行
        hrow = None
        for r in range(1, 8):
            for c in range(1, 10):
                if norm(ws.cell(r, c).value) == '投产日期':
                    hrow = r
                    break
            if hrow:
                break
        if not hrow:
            continue
        cols = {}
        for c in range(1, 10):
            h = norm(ws.cell(hrow, c).value)
            if h in ('计划数A', '投入数C', '入库数B', '投产日期'):
                cols.setdefault(h, []).append(c)
        # 表里 A、B 两列标题都叫「投产日期」，日期序列号在数值那一列
        c_date = None
        for c in cols.get('投产日期', []):
            if any(isinstance(ws.cell(r, c).value, (int, float))
                   for r in range(hrow + 1, min(hrow + 5, ws.max_row + 1))):
                c_date = c
                break
        c_plan = (cols.get('计划数A') or [None])[0]
        c_in = (cols.get('投入数C') or [None])[0]
        c_out = (cols.get('入库数B') or [None])[0]
        if not all([c_date, c_plan, c_in, c_out]):
            continue

        # 本月有投产记录的日期范围（当天的数据还没出来就留空）
        dates = sorted({d for (k, d) in prod if k == shop})
        if not dates:
            continue
        d_min, d_max = dates[0], dates[-1]

        cells, log = {}, []
        for r in range(hrow + 1, ws.max_row + 1):
            raw = ws.cell(r, c_date).value
            if not isinstance(raw, (int, float)):
                continue
            y, mo, dd = openpyxl.utils.datetime.from_excel(raw).strftime('%Y-%m-%d').split('-')
            ds = '%s-%s-%s' % (y, mo, dd)
            if not ds.startswith(ym):
                continue
            if norm(ws.cell(r, c_plan).value) == '':
                continue                     # 没排计划的日子（周日、假期）不写
            if not (d_min <= ds <= d_max):
                continue                     # 当天/未来日还没数据，保持空白
            p = int(prod.get((shop, ds), 0))
            q = int(recv.get((dep, ds), 0))
            ref_d = get_column_letter(c_in) + str(r)
            if p != int(num(ws.cell(r, c_in).value)):
                cells[ref_d] = p
                log.append([ds, '投产', int(num(ws.cell(r, c_in).value)), p])
            if q > 0 and q != int(num(ws.cell(r, c_out).value)):
                ref_e = get_column_letter(c_out) + str(r)
                cells[ref_e] = q
                log.append([ds, '入库', int(num(ws.cell(r, c_out).value)), q])
        # 总计检查要看公式文本，用非 data_only 的方式另开一次
        wbf = openpyxl.load_workbook(plan_path)
        warns = check_total(wbf[sh], c_in, c_out)
        wbf.close()
        result[sh] = dict(shop=shop, rows=len(cells), changes=log,
                          total_warnings=warns)
        if cells and not dry:
            tmp = plan_path + '.tmp'
            write_xlsx(plan_path, tmp, {sh: cells})
            wb.close()
            os.replace(tmp, plan_path)
            wb = openpyxl.load_workbook(plan_path, data_only=True)
    wb.close()
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mes', required=True)
    ap.add_argument('--plan', nargs='+', required=True)
    ap.add_argument('--ym', default=None, help='年月，如 2026-10，默认取系统当前月')
    ap.add_argument('--prefix', default='5104-')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    import datetime
    ym = a.ym or datetime.date.today().strftime('%Y-%m')
    prod, recv = load_mes(a.mes, a.prefix, ym)
    print(json.dumps({'mes': a.mes, 'ym': ym,
                      'prod_days': len({d for _, d in prod}), 'recv_days': len({d for _, d in recv})},
                     ensure_ascii=False))
    for p in a.plan:
        print(json.dumps({os.path.basename(p): run(p, prod, recv, ym, a.dry_run, '')},
                         ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
