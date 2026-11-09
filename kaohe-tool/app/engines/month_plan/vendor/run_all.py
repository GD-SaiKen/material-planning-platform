# -*- coding: utf-8 -*-
"""一条命令跑完月计划报表更新：明细页（投产/入库）+ 计划达成汇总（每日投产/入库）。

用法：
    python run_all.py --mes "MES(7).xlsx" --plan "LP2026年10月计划.xlsx" "BC 2026年10月计划.xlsx"
    python run_all.py --mes MES.xlsx --plan LP.xlsx BC.xlsx --ym 2026-10 --dry-run

流程：
    1) update_plan   —— 按工单把 投产/入库 写进明细页的 Q/R/T/U，另存 "_更新.xlsx"
    2) update_summary —— 按车间按天把 投产/入库 写进 计划达成汇总 的 D/E

注意：明细页写的是「按工单的历史日期」，汇总是「按车间按天」，两者口径不同、不能互相推。
"""
import argparse
import datetime
import json
import os
import traceback

import update_plan as P
import update_summary as S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mes', required=True)
    ap.add_argument('--plan', nargs='+', required=True)
    ap.add_argument('--ym', default=None, help='年月，如 2026-10；默认当年当月')
    ap.add_argument('--year', type=int, default=None, help='明细页 "M-D" 归属年份，默认同 --ym')
    ap.add_argument('--prefix', default='5104-')
    ap.add_argument('--outdir', default=None)
    ap.add_argument('--suffix', default='_更新')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--skip-summary', action='store_true')
    a = ap.parse_args()
    a.plan = [p for p in a.plan if p and str(p).strip() and not str(p).startswith('--')]
    if not a.plan:
        print(json.dumps({'ok': False, 'error': '没有给 --plan（月计划表路径）'}, ensure_ascii=False))
        return 2

    today = datetime.date.today()
    ym = a.ym or today.strftime('%Y-%m')
    year = a.year or int(ym[:4])

    prod_p, recv_p = P.load_mes(a.mes, a.prefix)
    prod_s, recv_s = S.load_mes(a.mes, a.prefix, ym)

    print(json.dumps({'mes': a.mes, 'ym': ym, 'year': year,
                      'mes_prod_orders': len(prod_p), 'mes_recv_orders': len(recv_p),
                      'mes_prod_days': len({d for _, d in prod_s}),
                      'mes_recv_days': len({d for _, d in recv_s})}, ensure_ascii=False))

    for plan in a.plan:
        head = os.path.basename(plan)
        out_path = plan
        detail = {}
        try:
            detail = P.run_one(plan, prod_p, recv_p, a.outdir, a.suffix, a.prefix, year, a.dry_run)
            for st in detail.values():
                if st.get('output'):
                    out_path = st['output']
        except Exception as e:
            detail = {'error': '%s: %s' % (type(e).__name__, e)}
        print(json.dumps({'file': head, '明细页': detail}, ensure_ascii=False, indent=1))

        if a.skip_summary or a.dry_run:
            continue
        try:
            summ = S.run(out_path, prod_s, recv_s, ym, False, '')
        except PermissionError as e:
            summ = {'error': '文件被占用（预览面板/Excel 打开着）：%s' % e}
        except Exception as e:
            summ = {'error': '%s: %s\n%s' % (type(e).__name__, e, traceback.format_exc(limit=2))}
        print(json.dumps({'file': os.path.basename(out_path), '达成汇总': summ}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
