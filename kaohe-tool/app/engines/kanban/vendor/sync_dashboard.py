# -*- coding: utf-8 -*-
"""
日欠料看板 · 数据同步（技能 ID qlbg-dashboard-sync）：读取最新欠料表 → 看板自带 parseWorkbook 引擎离线重建 D/S → 注回看板 HTML。

特点：
- 解析逻辑 100% 来自看板自身代码（每次运行时从模板 HTML 抽取引擎），与浏览器「导入」功能完全同源，永不漂移；
- 幂等：同源数据重复执行时检测到看板已是最新则跳过写入（--force 可强制重写）；
- 写入前自动备份模板，写入后回读自检（md5 + D/S 逐条比对）。

用法示例：
  python sync_dashboard.py                              # 自动找最新欠料表 + 默认模板，同步
  python sync_dashboard.py --excel "D:/kaohe/data/欠料回复/QLBG按人员RENA - 欠料20261118.xlsx"
  python sync_dashboard.py --dry-run                    # 只算不写，输出将变更的统计
输出：JSON 一行（stdout），字段见下方 report 结构。
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULT_INBOX = [r'D:/kaohe/data/欠料回复', r'D:/kaohe/data/inbox']
DEFAULT_TEMPLATES = [
    r'D:/project/日欠料看板/QLBG看板(16).html',
    r'C:/Users/hlh/Desktop/QLBG看板(16).html',
]
EXCEL_PATTERNS = [r'QLBG按人员RENA - 欠料*.xlsx', r'QLBG按人员RENA*欠*.xlsx', r'QLBG按人员RENA*.xlsx']

# parseWorkbook 及依赖（从看板 HTML 抽取的函数名清单；看板函数重命名/增删时同步维护此处）
ENGINE_FUNCS = ['iso', 'str', 'toISO', 'maskName', 'custKey', 'maskCust', 'parseShortText',
                'cellText', 'isoWeek', 'datesOf', 'pnList', 'tzYear', 'tzDateOf', 'tzJudged',
                'tzDone', 'tzJudgeWhy', 'tzReply', 'applyKit', 'parseWorkbook', 'sheetRows', 'repIsOk']


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def find_latest_excel(inbox_dirs):
    cands = []
    for d in inbox_dirs:
        if not os.path.isdir(d):
            continue
        for pat in EXCEL_PATTERNS:
            import glob as _g
            for p in _g.glob(os.path.join(d, pat)):
                base = os.path.basename(p)
                if '~$' in base or base.startswith('.'):
                    continue
                # 排除明显不是欠料明细的（如不欠料工单附表）
                if '不欠料' in base:
                    continue
                cands.append(p)
    if not cands:
        return None
    cands.sort(key=lambda p: (os.path.getmtime(p), os.path.getsize(p)))
    return cands[-1]


def find_bracket_block(s, start):
    """start 指向 '['，返回配对 ']' 位置（字符串感知）"""
    depth = 0
    instr = None
    esc = False
    k = start
    while k < len(s):
        ch = s[k]
        if instr:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == instr:
                instr = None
        else:
            if ch in '"\'':
                instr = ch
            elif ch == '[':
                depth += 1
            elif ch == ']':
                depth -= 1
                if depth == 0:
                    return k
        k += 1
    raise ValueError('括号不配对（起点 %d）' % start)


def extract_func(src, name):
    m = re.search(r'(?<![A-Za-z0-9_$])function\s+' + re.escape(name) + r'\s*\(', src)
    if not m:
        return None
    k = m.end() - 1
    depth = 0
    instr = None
    esc = False
    in_comment = None
    start = m.start()
    while k < len(src):
        ch = src[k]
        nxt = src[k + 1] if k + 1 < len(src) else ''
        if in_comment == 'line':
            if ch == '\n':
                in_comment = None
        elif in_comment == 'block':
            if ch == '*' and nxt == '/':
                in_comment = None
                k += 1
        elif instr:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == instr:
                instr = None
        else:
            if ch == '/' and nxt == '/':
                in_comment = 'line'
                k += 1
            elif ch == '/' and nxt == '*':
                in_comment = 'block'
                k += 1
            elif ch in '"\'`':
                instr = ch
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return src[start:k + 1]
        k += 1
    return None


def extract_engine(template_path, workdir):
    """从看板模板抽取 xlsx.js 块与 parseWorkbook 依赖函数 → workdir"""
    s = io.open(template_path, encoding='utf-8').read()
    i = s.find('<script>/*! xlsx.js')
    if i < 0:
        raise RuntimeError('模板中未找到 xlsx.js 块（确认是否为 QLBG 看板文件）')
    j = s.find('</script>', i)
    io.open(os.path.join(workdir, 'xlsx_block.js'), 'w', encoding='utf-8').write(s[i + len('<script>'):j])

    parts = []
    missing = []
    for fn in ENGINE_FUNCS:
        code = extract_func(s, fn)
        if code is None:
            missing.append(fn)
        else:
            parts.append(code)
    if missing:
        raise RuntimeError('引擎函数抽取失败，缺失: %s（看板代码结构可能已变化，需核对 ENGINE_FUNCS 清单）' % ','.join(missing))
    io.open(os.path.join(workdir, 'engine_functions.js'), 'w', encoding='utf-8').write(
        '// ===== 从看板 HTML 自动抽取的解析引擎（与浏览器导入 parseWorkbook 完全同源） =====\n' + '\n\n'.join(parts) + '\n')
    return s


def run_node_parse(excel_path, today_iso, workdir):
    node = os.environ.get('NODE_BIN') or shutil.which('node') or shutil.which('nodejs') or 'node'
    cmd = [node, os.path.join(HERE, 'parse_offline.js'), excel_path, today_iso,
           os.path.join(workdir, 'xlsx_block.js'), os.path.join(workdir, 'engine_functions.js')]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    out = r.stdout.decode('utf-8', 'replace').strip()
    if not out:
        raise RuntimeError('node 无输出: %s' % r.stderr.decode('utf-8', 'replace')[:500])
    try:
        data = json.loads(out)
    except ValueError:
        raise RuntimeError('node 输出非法 JSON: %s' % out[:300])
    if not data.get('ok'):
        raise RuntimeError('解析失败：%s' % data.get('error'))
    return data


def norm_crlf(obj):
    """字符串内 \r\n → \n（与内嵌数据展示口径一致，避免多行文本伪差异）"""
    if isinstance(obj, str):
        return obj.replace('\r\n', '\n').replace('\r', '\n')
    if isinstance(obj, list):
        return [norm_crlf(x) for x in obj]
    if isinstance(obj, dict):
        return {k: norm_crlf(v) for k, v in obj.items()}
    return obj


def compact_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def xlsx_block_end(s):
    """xlsx.js 库块的结束位置（数据锚点都在其后，避免误匹配库内部代码）"""
    i = s.find('<script>/*! xlsx.js')
    if i < 0:
        return 0
    j = s.find('</script>', i)
    return j + len('</script>') if j >= 0 else 0


def grab_let_json(s, varname, from_idx=0):
    """定位 `let VAR = [` 或 `var VAR = [` 的数组字面量，返回 (起始索引含'let', 数组json, 结束]索引)"""
    m = re.compile(r'(let|var)\s+' + re.escape(varname) + r'\s*=\s*').search(s, from_idx)
    if not m:
        raise RuntimeError('模板中未找到 %s 定义' % varname)
    j = s.find('[', m.end())
    k = find_bracket_block(s, j)
    return m.start(), json.loads(s[j:k + 1]), k + 1


def inject(template_s, D, S, today_iso, src_name):
    """注入 D/S/TODAY/SRC/DATA_DATE + hInfo 副标题；返回新 HTML 文本"""
    s = template_s
    off = xlsx_block_end(s)

    # D / S（先替换靠后的 S，再在更新后的串上定位替换 D）
    s_start, s_val, s_end = grab_let_json(s, 'S', off)
    d_start, d_val, d_end = grab_let_json(s, 'D', off)
    assert d_end <= s_start, '模板锚点顺序异常（D 应在 S 之前）'
    s = s[:s_start] + 'let S = ' + compact_json(S) + ';' + s[s_end:]
    d_start, d_val, d_end = grab_let_json(s, 'D', off)
    s = s[:d_start] + 'let D = ' + compact_json(D) + ';' + s[d_end:]

    s = re.sub(r"let TODAY = new Date\('[^']*'\);",
               "let TODAY = new Date('%sT00:00:00');" % today_iso, s, count=1)
    s = re.sub(r'let SRC = "[^"]*";',
               'let SRC = %s;' % json.dumps(src_name, ensure_ascii=False), s, count=1)
    s = re.sub(r'let DATA_DATE = "[^"]*";',
               'let DATA_DATE = "%s";' % today_iso, s, count=1)
    s = re.sub(r'(<div class="sub" id="hInfo">).*?(</div>)',
               lambda m: m.group(1) + ('数据来源：%s ｜ 数据日期：<b>%s</b> ｜ 原表只读，看板自动生成' % (src_name, today_iso)) + m.group(2),
               s, count=1, flags=re.S)
    return s


def main():
    ap = argparse.ArgumentParser(description='日欠料看板 · 数据同步（欠料表 → 看板 HTML，ID qlbg-dashboard-sync）')
    ap.add_argument('--excel', help='欠料表路径（默认在 inbox 目录自动取最新 QLBG按人员RENA 欠料表）')
    ap.add_argument('--inbox', nargs='*', default=DEFAULT_INBOX, help='欠料表搜索目录（默认 D:/kaohe/data/欠料回复 与 inbox）')
    ap.add_argument('--template', help='看板模板 HTML（默认自动定位项目/桌面 QLBG看板(16).html）')
    ap.add_argument('--out', help='输出 HTML（默认覆盖模板文件，覆盖前自动备份）')
    ap.add_argument('--date', help='数据日期 YYYY-MM-DD（默认今天，写入 TODAY/SRC/DATA_DATE）')
    ap.add_argument('--dry-run', action='store_true', help='只算不写，输出统计与差异')
    ap.add_argument('--force', action='store_true', help='即使看板已是最新也强制重写')
    ap.add_argument('--no-backup', action='store_true', help='覆盖前不备份（不建议）')
    args = ap.parse_args()

    report = {'ok': False, 'warnings': [], 'steps': {}}
    try:
        # ① 定位输入
        excel = args.excel or find_latest_excel(args.inbox)
        if not excel or not os.path.isfile(excel):
            raise RuntimeError('未找到欠料表：请在 --excel 指定，或将 QLBG按人员RENA*.xlsx 放入 %s' % args.inbox)
        template = args.template
        if not template:
            for t in DEFAULT_TEMPLATES:
                if os.path.isfile(t):
                    template = t
                    break
        if not template or not os.path.isfile(template):
            raise RuntimeError('未找到看板模板：请用 --template 指定 QLBG看板(16).html 路径')
        report['steps']['excel'] = os.path.abspath(excel)
        report['steps']['template'] = os.path.abspath(template)
        today_iso = args.date or datetime.now().strftime('%Y-%m-%d')

        # ② 抽引擎 + 离线解析
        workdir = tempfile.mkdtemp(prefix='qlbg_sync_')
        try:
            extract_engine(template, workdir)
            data = run_node_parse(excel, today_iso, workdir)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        D = norm_crlf(data['D'])
        S = norm_crlf(data['S'])
        src_name = os.path.basename(excel)

        # ③ 校验与告警
        wo_counts = {}
        for rec in D:
            wo_counts[rec.get('工单号', '')] = wo_counts.get(rec.get('工单号', ''), 0) + 1
        dup = {k: v for k, v in wo_counts.items() if v > 1}
        if dup:
            report['warnings'].append('工单号重复 %d 个（源表可能含重复行）：%s' % (len(dup), list(dup)[:5]))
        n_no_short = sum(1 for r_ in D if not r_.get('欠料条数'))
        n_abn = sum(1 for r_ in D if r_.get('齐套状态') == '异常')
        n_silent = sum(1 for r_ in D if r_.get('未回复数'))
        if not S:
            report['warnings'].append('欠料条目为 0，请确认导入的是欠料明细表而非空表')
        if n_no_short == len(D):
            report['warnings'].append('全部工单欠料条数为 0，疑似导出了筛选后的空欠料视图')

        # ④ 幂等检查：与看板现内嵌数据比对
        t_s = io.open(template, encoding='utf-8').read()
        off = xlsx_block_end(t_s)
        _, d_old, _ = grab_let_json(t_s, 'D', off)
        _, s_old, _ = grab_let_json(t_s, 'S', off)
        m_old = re.search(r'let SRC = "([^"]*)"', t_s)
        mm_old = re.search(r'let DATA_DATE = "([^"]*)"', t_s)
        old_src = m_old.group(1) if m_old else ''
        old_date = mm_old.group(1) if mm_old else ''
        same = (compact_json(norm_crlf(d_old)) == compact_json(D)
                and compact_json(norm_crlf(s_old)) == compact_json(S)
                and old_src == src_name and old_date == today_iso)
        report['steps']['already_synced'] = bool(same)
        report['steps']['prev_src'] = old_src
        report['steps']['prev_date'] = old_date

        from collections import Counter
        report['统计'] = {
            '工单数': len(D), '欠料条数': len(S),
            '齐套状态分布': dict(Counter(r_.get('齐套状态', '') for r_ in D)),
            '预计齐套非空': sum(1 for r_ in D if r_.get('预计齐套')),
            '回复异常单': n_abn, '有未回复的单': n_silent,
            '产量合计': int(sum(float(r_.get('产量') or 0) for r_ in D)),
        }

        if same and not args.force:
            report['ok'] = True
            report['message'] = '看板已是最新（数据源 %s ／ 数据日期 %s），未写入。用 --force 可强制重写。' % (src_name, today_iso)
            print(json.dumps(report, ensure_ascii=False))
            return

        # ⑤ 注入
        new_html = inject(t_s, D, S, today_iso, src_name)

        # ⑥ 自检：回读输出，比对 D/S 与 TODAY/SRC
        _, d_chk, _ = grab_let_json(new_html, 'D', xlsx_block_end(new_html))
        _, s_chk, _ = grab_let_json(new_html, 'S', xlsx_block_end(new_html))
        assert compact_json(d_chk) == compact_json(D), '注入后 D 回读不一致'
        assert compact_json(s_chk) == compact_json(S), '注入后 S 回读不一致'
        assert "let DATA_DATE = \"%s\";" % today_iso in new_html, 'DATA_DATE 注入失败'
        report['steps']['self_check'] = 'pass'

        if args.dry_run:
            report['ok'] = True
            report['steps']['dry_run'] = True
            report['message'] = 'dry-run：解析与注入自检通过，未写文件。将变更：D %d 条 / S %d 条（原 D %d / S %d），数据日期 → %s' % (
                len(D), len(S), len(d_old), len(s_old), today_iso)
            print(json.dumps(report, ensure_ascii=False))
            return

        # ⑦ 备份 + 写入
        out_path = os.path.abspath(args.out) if args.out else os.path.abspath(template)
        if not args.no_backup and os.path.isfile(out_path):
            bak = re.sub(r'\.html$', '', out_path) + '_sync备份%s.html' % datetime.now().strftime('%Y%m%d_%H%M%S')
            shutil.copy2(out_path, bak)
            report['steps']['backup'] = bak
        tmp = out_path + '.tmp_sync'
        io.open(tmp, 'w', encoding='utf-8').write(new_html)
        try:
            os.replace(tmp, out_path)
        except PermissionError:
            raise RuntimeError('目标文件被占用（可能在编辑器/预览中打开），请关闭后重试：%s' % out_path)
        report['steps']['output'] = out_path
        report['steps']['output_md5'] = md5(out_path)

        # ⑧ 汇总
        report['ok'] = True
        report['message'] = ('看板已更新：%s（%d 单 / %d 条欠料，齐套日 %d 单，异常 %d 单），数据日期 %s → %s'
                             % (src_name, len(D), len(S),
                                report['统计']['预计齐套非空'], n_abn, old_date or '（无）', today_iso))
        if report['warnings']:
            report['message'] += '　警告：' + '；'.join(report['warnings'])
        print(json.dumps(report, ensure_ascii=False))
    except Exception as e:
        report['error'] = str(e)
        print(json.dumps(report, ensure_ascii=False))
        sys.exit(1)


if __name__ == '__main__':
    main()
