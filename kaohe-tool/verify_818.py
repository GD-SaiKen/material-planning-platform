# -*- coding: utf-8 -*-
"""对拍脚本: 8/18 源文件 → 11 行日考核,与回归锚点逐一比对。纯读,不写库。

用法: 在 kaohe-tool/ 下 `python verify_818.py`,或从项目根 `python kaohe-tool/verify_818.py`。
依赖 inbox/ 里的 4 个样例源文件(中宇产能表20260818 / MES全量 / 涂印V2 / QLBG74)。
"""
import io
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from datetime import date
from pathlib import Path

from server import config
from server.kaohe import assemble_rows
from server.extractors.orders import extract_ready

TARGET = date(2026, 8, 18)
MASTER_818 = Path(config.SOURCE_DIR) / "中宇产能表20260818.xlsx"

# 齐料 6 行(QLBG 覆盖 + snapshot=8/18)
READY_OVERLAY = {
    "注塑": 146217, "注塑（涂装）": 186001, "注塑（组装）": 156632,
    "五金（压铸，冲压）": 159643, "精机": 116390, "外采": 128464,
}
# 齐料 6 行(订单明细原样 + snapshot=8/18 = 8/17 累计真值)
READY_PLAIN = {
    "注塑": 140411, "注塑（涂装）": 180431, "注塑（组装）": 149796,
    "五金（压铸，冲压）": 151184, "精机": 111632, "外采": 120532,
}
# 产出 3 行(8/18)
OUTPUT_818 = {"SP组装": 5280, "BC组装": 1129, "LP组装": 839}
# 涂印 2 行(8/18)
TUYIN_818 = {"涂装": 7227, "印刷": 5046}

ALL_ANCHORS = {**READY_OVERLAY, **OUTPUT_818, **TUYIN_818}


def sources_for_818():
    sources = config.require_sources()
    if not MASTER_818.is_file():
        raise FileNotFoundError(f"历史验证缺少固定样本：{MASTER_818}")
    sources["master"] = str(MASTER_818)
    return sources


def main():
    s = sources_for_818()
    print("=" * 78)
    print("源文件解析 (sources_for_818)")
    print("=" * 78)
    for k, v in s.items():
        print(f"  {k:8s} {v}")
    if not all(s[k] for k in ("master", "mes", "tuyin")):
        print("!! 缺必需源文件,无法对拍")
        return 1
    print(f"  overlay 开关 = {config.USE_QLBG_OVERLAY}")

    print()
    print("=" * 78)
    print(f"[1] assemble_rows({TARGET}) —— 11 行 vs 锚点(QLBG 覆盖)")
    print("=" * 78)
    rows = assemble_rows(TARGET, s)
    by_name = {r["name"]: r for r in rows}
    fail = 0
    for name in ["注塑", "注塑（涂装）", "注塑（组装）", "五金（压铸，冲压）", "精机", "外采",
                 "涂装", "印刷", "SP组装", "BC组装", "LP组装"]:
        r = by_name[name]
        anchor = ALL_ANCHORS.get(name)
        val = r["value"]
        ok = (anchor is None) or (val == anchor)
        if not ok:
            fail += 1
        note = f"  note={r['note']!r}" if r.get("note") else ""
        print(f"  {'OK ' if ok else 'DIFF'} {name:12s} got={val}  anchor={anchor}{note}")
    print(f"  → {'0 误差通过' if fail == 0 else f'{fail} 处差异'}")

    print()
    print("=" * 78)
    print(f"[2] extract_ready({TARGET}, overlay=None) —— 原样 = 8/17 累计真值")
    print("=" * 78)
    ready_plain = extract_ready(s["master"], TARGET, None)
    fail2 = 0
    for name, anchor in READY_PLAIN.items():
        val = ready_plain[name]
        ok = val == anchor
        if not ok:
            fail2 += 1
        print(f"  {'OK ' if ok else 'DIFF'} {name:12s} got={val}  anchor={anchor}")
    print(f"  → {'0 误差通过' if fail2 == 0 else f'{fail2} 处差异'}")

    print()
    print("=" * 78)
    print("[3] SP 周末休息班转班提示 (8/17 应有 ±150, 8/18 应无)")
    print("=" * 78)
    from server.extractors.mes import sp_weekend_tail
    t817 = sp_weekend_tail(s["mes"], date(2026, 8, 17))
    t818 = sp_weekend_tail(s["mes"], date(2026, 8, 18))
    print(f"  8/17 前一日(8/16) 休息班 SP 尾数 = {t817}  (期望 150)")
    print(f"  8/18 前一日(8/17) 休息班 SP 尾数 = {t818}  (期望 0)")

    print()
    print("=" * 78)
    print("[4] export 涂装/印刷 累计列(8/18前完成) 应补 =前一日累计+当日 公式")
    print("=" * 78)
    import os
    import shutil
    import tempfile

    import openpyxl
    from openpyxl.utils import get_column_letter

    from server.kaohe import locate_blocks
    from server.writer import export_copy

    tmp = tempfile.mkdtemp(prefix="kaohe_tuyin_cum_")
    old_out = config.OUT_DIR
    fail4 = 0
    try:
        config.OUT_DIR = tmp
        exported = export_copy(TARGET, rows, sources=s)
        wb = openpyxl.load_workbook(exported["path"], data_only=False)
        try:
            ws = wb["日考核"]
            loc = locate_blocks(ws, TARGET)["qianzhi"]
            daily_col = loc["daily_col"]
            cum_col = loc["cum_col"]
            for name in ("涂装", "印刷"):
                rr = loc["rows"][name]
                expect = (
                    f"={get_column_letter(cum_col - 1)}{rr}"
                    f"+{get_column_letter(daily_col)}{rr}"
                )
                got = ws.cell(rr, cum_col).value
                ok = got == expect
                if not ok:
                    fail4 += 1
                coord = f"{get_column_letter(cum_col)}{rr}"
                print(f"  {'OK ' if ok else 'DIFF'} {name} {coord} got={got!r}  expect={expect!r}")
        finally:
            wb.close()
    finally:
        config.OUT_DIR = old_out
        shutil.rmtree(tmp, ignore_errors=True)

    total_fail = fail + fail2 + (0 if t817 == 150 else 1) + (0 if t818 == 0 else 1) + fail4
    print()
    print("=" * 78)
    print(f"总计: {'ALL PASS (0 diff)' if total_fail == 0 else f'{total_fail} 处不匹配'}")
    print("=" * 78)
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
