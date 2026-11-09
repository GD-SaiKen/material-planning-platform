# -*- coding: utf-8 -*-
"""按 MES 的投产/入库数据刷新组装月计划表的「投产 / 入库」两组列。

用法：
    python update_plan.py --mes "MES(7).xlsx" --plan "BC 2026年10月计划.xlsx" "LP2026年10月计划.xlsx"
    python update_plan.py --mes MES.xlsx --plan 月计划.xlsx --outdir out --suffix _更新 --dry-run

口径：
    投产 = MES「投产」页：按工单号汇总「当班完工」，按「生产日期」分组（只取 >0）
    入库 = MES「入库」页：按「来源」=工单号汇总「数量」，按「处理日期」分组
    写入：投产日期列 "M-D：数量" 多行文本 / 已投产 = 合计；入库同理

实现要点（重要，勿改）：
    1. 不用 openpyxl 保存工作簿——它会丢掉外部链接、把公式里的 [2]xx 重编号成 [1]xx。
       这里只改写 sheet XML 的目标单元格，其余字节原样保留。
    2. 把公式单元格改成值后 calcChain.xml 会失效，Excel 直接打不开文件，
       必须删掉 calcChain.xml 及其 rel / Content_Types 里的 Override。
    3. 给 <calcPr> 加 fullCalcOnLoad="1"，让 Excel 打开时重算 S/V 等公式。
"""
import argparse
import collections
import json
import os
import re
import zipfile

import openpyxl
from openpyxl.utils import get_column_letter

# ---------------- MES 取数 ----------------
def load_mes(path, prefix='5104-', year=None):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = [n.lower() for n in wb.sheetnames]
    prod_sheet = next((n for n in wb.sheetnames if '投产' in n), None)
    recv_sheet = next((n for n in wb.sheetnames if '入库' in n), None)
    if not prod_sheet or not recv_sheet:
        raise SystemExit('MES 文件里找不到「投产」「入库」工作表：%s' % wb.sheetnames)

    def idx(header, *keys):
        for i, h in enumerate(header):
            if isinstance(h, str):
                t = h.replace('\n', '').strip()
                for k in keys:
                    if t == k:
                        return i
        return None

    prod = collections.defaultdict(lambda: collections.Counter())
    ws = wb[prod_sheet]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    c_date, c_wo, c_qty = idx(header, '生产日期'), idx(header, '工单号'), idx(header, '当班完工')
    for row in ws.iter_rows(min_row=2, values_only=True):
        wo, d, q = row[c_wo], str(row[c_date])[:10], num(row[c_qty])
        if isinstance(wo, str) and wo.strip().startswith(prefix) and q > 0 \
                and re.match(r'^\d{4}-\d{2}-\d{2}$', d):
            prod[wo.strip()][d] += q

    recv = collections.defaultdict(lambda: collections.Counter())
    ws = wb[recv_sheet]
    header = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
    c_src, c_date, c_qty = idx(header, '来源'), idx(header, '处理日期'), idx(header, '数量')
    for row in ws.iter_rows(min_row=2, values_only=True):
        src, d, q = row[c_src], row[c_date], num(row[c_qty])
        if isinstance(src, str) and src.strip().startswith(prefix) and q != 0:
            ds = d.strftime('%Y-%m-%d') if hasattr(d, 'strftime') else str(d)[:10]
            if re.match(r'^\d{4}-\d{2}-\d{2}$', ds):
                recv[src.strip()][ds] += q
    wb.close()
    return prod, recv


def num(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(',', '').strip() or 0)
    except Exception:
        return 0.0


# ---------------- 文本解析 / 生成 ----------------
LINE = re.compile(r'^\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[:：;；,，\s"“”]+?\s*(-?\d+(?:\.\d+)?)\s*$')
NOTE_QTY = re.compile(r'(-?\d+(?:\.\d+)?)\s*$')


def parse_cell(v, year):
    """'7-10：100\\n4月开发：4' -> ({'2026-07-10':100}, ['4月开发：4'])"""
    m, notes = {}, []
    if v is None or hasattr(v, 'strftime'):
        return m, notes
    for raw in str(v).replace('\r', '').split('\n'):
        s = raw.strip()
        if not s:
            continue
        mm = LINE.match(s)
        if mm:
            key = '%d-%02d-%02d' % (year, int(mm.group(1)), int(mm.group(2)))
            m[key] = m.get(key, 0) + float(mm.group(3))
        else:
            notes.append(s)
    return m, notes


def fmt_qty(q):
    return str(int(q)) if abs(q - round(q)) < 1e-9 else ('%g' % q)


def build(exist_val, mes_map, year):
    ex, notes = parse_cell(exist_val, year)
    merged = dict(mes_map)                      # MES 为准
    dropped = [k for k in ex if k not in merged]
    conflict = [(k, ex[k], merged[k]) for k in merged if k in ex and abs(ex[k] - merged[k]) > 1e-9]
    lines = list(notes)                          # 非日期备注（如「4月开发：4」「不用生产」）保留
    total = 0.0
    for n in notes:
        mm = NOTE_QTY.search(n)
        if mm:
            total += float(mm.group(1))
    for k in sorted(merged):
        y, mo, da = k.split('-')
        lines.append('%d-%d：%s' % (int(mo), int(da), fmt_qty(merged[k])))
        total += merged[k]
    return ('\n'.join(lines) if lines else None), total, dropped, conflict


# ---------------- 表头定位 ----------------
def norm(s):
    return str(s).replace('\n', '').replace(' ', '').strip() if s is not None else ''


def find_layout(ws, want):
    """返回 (表头行, {字段: 列号})"""
    hrow = None
    for r in range(1, min(ws.max_row, 60) + 1):
        for c in range(1, min(ws.max_column, 40) + 1):
            if norm(ws.cell(r, c).value) == '投产日期':
                hrow = r
                break
        if hrow:
            break
    if not hrow:
        return None, None
    cols = {}
    for field in want:
        best = None
        for r in (hrow, hrow - 1, hrow - 2):
            if r < 1:
                continue
            for c in range(1, min(ws.max_column, 40) + 1):
                if norm(ws.cell(r, c).value) == field:
                    best = c
                    break
            if best:
                break
        cols[field] = best
    return hrow, cols


FIELDS = ['工单', '订单数量', '排产数量', '投产日期', '已投产', '未投产', '入库日期', '已入库', '未入库']


# ---------------- XML 写入 ----------------
CELL_RE = re.compile(r'<c r="([A-Z]+)(\d+)"([^>]*?)(?:/>|>(.*?)</c>)', re.S)


def colidx(letters):
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def esc(t):
    return t.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def make_cell(ref, attrs, kind, val):
    m = re.search(r'\ss="(\d+)"', attrs)
    sa = ' s="%s"' % m.group(1) if m else ''
    if kind == 's':
        return '<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, sa, esc(val))
    v = ('%d' % val) if abs(val - round(val)) < 1e-9 else ('%g' % val)
    return '<c r="%s"%s><v>%s</v></c>' % (ref, sa, v)


def process_sheet(xml, cells):
    by_row = {}
    for ref, v in cells.items():
        m = re.match(r'^([A-Z]+)(\d+)$', ref)
        by_row.setdefault(int(m.group(2)), {})[ref] = v
    out, pos = [], 0
    for rm in re.finditer(r'<row r="(\d+)"([^>]*)>(.*?)</row>', xml, re.S):
        rnum = int(rm.group(1))
        if rnum not in by_row:
            continue
        out.append(xml[pos:rm.start()])
        head = '<row r="%d"%s>' % (rnum, rm.group(2))
        inner = rm.group(3)
        pieces, last = [], 0
        for cm in CELL_RE.finditer(inner):
            if cm.start() > last:
                pieces.append((None, None, inner[last:cm.start()]))
            pieces.append((cm.group(1) + cm.group(2), colidx(cm.group(1)), cm.group(0)))
            last = cm.end()
        if last < len(inner):
            pieces.append((None, None, inner[last:]))
        for ref, (kind, val) in by_row[rnum].items():
            hit = [i for i, p in enumerate(pieces) if p[0] == ref]
            letters = re.match(r'^[A-Z]+', ref).group(0)
            if hit:
                i = hit[0]
                am = re.match(r'<c r="[A-Z]+\d+"([^>]*?)(?:/>|>)', pieces[i][2])
                pieces[i] = (ref, colidx(letters), make_cell(ref, am.group(1) if am else '', kind, val))
            else:
                ins = len(pieces)
                for i, p in enumerate(pieces):
                    if p[1] is not None and p[1] > colidx(letters):
                        ins = i
                        break
                pieces.insert(ins, (ref, colidx(letters), make_cell(ref, '', kind, val)))
        out.append(head + ''.join(p[2] for p in pieces) + '</row>')
        pos = rm.end()
    out.append(xml[pos:])
    return ''.join(out)


def write_xlsx(src, dst, sheet_cells):
    """sheet_cells: {sheetname: {cellref: (kind, value)}}，一次写入全部目标 sheet。"""
    zin = zipfile.ZipFile(src)
    workbook = zin.read('xl/workbook.xml').decode('utf-8')
    rels = zin.read('xl/_rels/workbook.xml.rels').decode('utf-8')
    part_map = {}
    for sheetname in sheet_cells:
        rid = re.search(r'<sheet name="%s"[^>]*r:id="(rId\d+)"' % re.escape(sheetname), workbook).group(1)
        target = re.search(r'<Relationship Id="%s"[^>]*Target="([^"]+)"' % rid, rels).group(1).lstrip('/')
        part_map[target if target.startswith('xl/') else 'xl/' + target] = sheetname

    zout = zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED)
    for item in zin.infolist():
        if item.filename == 'xl/calcChain.xml':
            continue                                   # 公式被值替换后失效，删除让 Excel 重建
        data = zin.read(item.filename)
        if item.filename == '[Content_Types].xml':
            data = re.sub(r'<Override PartName="/xl/calcChain\.xml"[^>]*/>', '', data.decode('utf-8')).encode('utf-8')
        elif item.filename == 'xl/_rels/workbook.xml.rels':
            data = re.sub(r'<Relationship[^>]*calcChain[^>]*/>', '', data.decode('utf-8')).encode('utf-8')
        elif item.filename in part_map:
            data = process_sheet(data.decode('utf-8'), sheet_cells[part_map[item.filename]]).encode('utf-8')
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


# ---------------- 主流程 ----------------
def run_one(plan_path, mes_prod, mes_recv, outdir, suffix, prefix, year, dry):
    wb = openpyxl.load_workbook(plan_path, data_only=True)
    results = {}
    for sheetname in wb.sheetnames:
        ws = wb[sheetname]
        hrow, cols = find_layout(ws, FIELDS)
        if not hrow or not cols.get('工单') or not cols.get('投产日期'):
            continue
        c_wo = cols['工单']
        c_p = cols['订单数量']
        cells, st = {}, dict(sheet=sheetname, rows=0, chg_prod=0, chg_recv=0,
                             no_mes=0, conflicts=[], dropped=[], over=[])
        for r in range(hrow + 1, ws.max_row + 1):
            wo = ws.cell(r, c_wo).value
            if not isinstance(wo, str) or not wo.strip().startswith(prefix):
                continue
            wo = wo.strip()
            st['rows'] += 1
            pm, rm = mes_prod.get(wo, {}), mes_recv.get(wo, {})
            if not pm and not rm:
                st['no_mes'] += 1
                continue
            P = num(ws.cell(r, c_p).value) if c_p else 0
            for txt_f, qty_f, mes_map, kind in (('投产日期', '已投产', pm, 'prod'),
                                                ('入库日期', '已入库', rm, 'recv')):
                ct, cq = cols.get(txt_f), cols.get(qty_f)
                if not ct or not cq or not mes_map:
                    continue
                new_txt, new_qty, drop, conf = build(ws.cell(r, ct).value, mes_map, year)
                for d in drop:
                    st['dropped'].append([r, wo, kind, d])
                for c in conf:
                    st['conflicts'].append([r, wo, kind] + list(c))
                if new_txt == ws.cell(r, ct).value and abs(new_qty - num(ws.cell(r, cq).value)) < 1e-9:
                    continue
                if new_txt is not None:
                    cells[get_column_letter(ct) + str(r)] = ('s', new_txt)
                cells[get_column_letter(cq) + str(r)] = ('n', new_qty)
                st['chg_prod' if kind == 'prod' else 'chg_recv'] += 1
            if P and rm and sum(rm.values()) > P:
                st['over'].append([r, wo, P, sum(rm.values())])
        if cells:
            st['cells'] = len(cells)
            results[sheetname] = (st, cells)
        else:
            st['cells'] = 0
            results[sheetname] = (st, None)
    wb.close()

    if dry:
        return {k: v[0] for k, v in results.items()}

    base = os.path.basename(plan_path)
    stem, ext = os.path.splitext(base)
    dst = os.path.join(outdir or os.path.dirname(plan_path), stem + suffix + ext)
    todo = {k: v[1] for k, v in results.items() if v[1]}
    if todo:
        write_xlsx(plan_path, dst, todo)
    out = {k: dict(v[0], output=dst if v[1] else None) for k, v in results.items()}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mes', required=True, help='MES 导出文件（含 投产/入库 两个 sheet）')
    ap.add_argument('--plan', nargs='+', required=True, help='一个或多个组装月计划表')
    ap.add_argument('--prefix', default='5104-', help='成品工单前缀，默认 5104-')
    ap.add_argument('--year', type=int, default=None, help='月份归属年份，默认取系统当前年')
    ap.add_argument('--outdir', default=None)
    ap.add_argument('--suffix', default='_更新')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    import datetime
    year = a.year or datetime.date.today().year
    prod, recv = load_mes(a.mes, a.prefix)
    print(json.dumps({'mes': a.mes, 'prod_wos': len(prod), 'recv_wos': len(recv),
                      'year': year}, ensure_ascii=False))
    for p in a.plan:
        res = run_one(p, prod, recv, a.outdir, a.suffix, a.prefix, year, a.dry_run)
        print(json.dumps({os.path.basename(p): res}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
