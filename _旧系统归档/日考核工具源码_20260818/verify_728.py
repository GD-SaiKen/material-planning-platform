# -*- coding: utf-8 -*-
"""验证已有 7/28 副本中的 11 行值与颜色，对比刚计算的实算值。"""
import json
import sys
import io
import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# 7/28 实算值 (data_date=2026-07-28, 周二, 日列=F, 累计列=S)
computed_728 = {
    "注塑":             {"cell": "S472", "value": 234405, "target": None},
    "注塑（涂装）":      {"cell": "S473", "value": 251149, "target": None},
    "注塑（组装）":      {"cell": "S474", "value": 240264, "target": None},
    "五金（压铸，冲压）": {"cell": "S475", "value": 215694, "target": None},
    "精机":             {"cell": "S476", "value": 193016, "target": None},
    "外采":             {"cell": "S477", "value": 184029, "target": None},
    "涂装":             {"cell": "F478", "value": 9901, "target": 7500},
    "印刷":             {"cell": "F479", "value": 5403, "target": 7500},
    "SP组装":           {"cell": "F482", "value": 5450, "target": 5000},
    "BC组装":           {"cell": "F483", "value": 816, "target": 1400},
    "LP组装":           {"cell": "F484", "value": 450, "target": 800},
}

existing_path = r"C:\Users\23234\Front-end-process-planning-workflow\日考核工具\输出\中宇产能表_2026-07-28_自动填.xlsx"

wb = openpyxl.load_workbook(existing_path, data_only=False)
ws = wb["日考核"]

print("=" * 80)
print(f"已有副本路径: {existing_path}")
print(f"Sheet: 日考核  max_row={ws.max_row}")
print("=" * 80)

results = []
all_match = True

for name, spec in computed_728.items():
    cell_ref = spec["cell"]
    cell = ws[cell_ref]
    existing_val = cell.value
    expected_val = spec["value"]
    target = spec["target"]

    fill = cell.fill
    fg_color = fill.fgColor.rgb if fill.fgColor else "00000000"
    pattern = fill.patternType

    color_note = ""
    if target is not None:
        if str(fg_color).endswith("FFFF00"):
            color_note = "黄(达标)"
        elif str(fg_color).endswith("FF0000"):
            color_note = "红(未达标)"
        elif pattern is None:
            color_note = "无填充色"
        else:
            color_note = f"其他色:{fg_color}"
    else:
        color_note = "累计行(不上色)"

    val_match = (existing_val == expected_val)
    if not val_match:
        all_match = False

    status = "OK" if val_match else "DIFF"
    results.append({
        "name": name,
        "cell": cell_ref,
        "existing": existing_val,
        "computed": expected_val,
        "target": target,
        "color": color_note,
        "match": val_match,
    })

    print(f"\n[{status}] {name} ({cell_ref})")
    print(f"  副本值: {existing_val}")
    print(f"  实算值: {expected_val}")
    if target is not None:
        gap = expected_val - target
        print(f"  目标值: {target}  缺口: {'+' if gap >= 0 else ''}{gap}")
    print(f"  填充色: {color_note}  (raw: {fg_color}, pattern: {pattern})")

print("\n" + "=" * 80)
if all_match:
    print("RESULT: 11/11 行完全一致 - 已有副本与实算值匹配")
else:
    diffs = [r for r in results if not r["match"]]
    print(f"RESULT: {len(results) - len(diffs)}/{len(results)} 一致, {len(diffs)} 处差异:")
    for d in diffs:
        print(f"  - {d['name']} ({d['cell']}): 副本={d['existing']} 实算={d['computed']}")
print("=" * 80)

print("\n达标判定核对(日列5行):")
daily_rows = [r for r in results if r["target"] is not None]
for r in daily_rows:
    expected_color = "黄(达标)" if r["computed"] >= r["target"] else "红(未达标)"
    actual_color = r["color"]
    color_ok = expected_color == actual_color
    print(f"  {r['name']}: 值={r['computed']} 目标={r['target']} → 期望={expected_color} 实际={actual_color} {'OK' if color_ok else 'COLOR_DIFF'}")

wb.close()
