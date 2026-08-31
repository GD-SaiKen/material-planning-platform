# -*- coding: utf-8 -*-
"""验证已有 7/29 副本中的 11 行值与颜色，对比刚计算的实算值。"""
import json
import sys
import io
import openpyxl

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# 刚计算的实算值（来自 run_aggregate.py 的 JSON 输出）
computed = {
    # 齐料块 - 累计列 T472~T477
    "注塑":             {"cell": "T472", "value": 237273, "target": None},
    "注塑（涂装）":      {"cell": "T473", "value": 251877, "target": None},
    "注塑（组装）":      {"cell": "T474", "value": 246332, "target": None},
    "五金（压铸，冲压）": {"cell": "T475", "value": 231720, "target": None},
    "精机":             {"cell": "T476", "value": 199951, "target": None},
    "外采":             {"cell": "T477", "value": 190555, "target": None},
    # 齐料块 - 日列 G478~G479
    "涂装":             {"cell": "G478", "value": 7601, "target": 7500},
    "印刷":             {"cell": "G479", "value": 6801, "target": 7500},
    # 产出块 - 日列 G482~G484
    "SP组装":           {"cell": "G482", "value": 5412, "target": 5000},
    "BC组装":           {"cell": "G483", "value": 560, "target": 1400},
    "LP组装":           {"cell": "G484", "value": 450, "target": 800},
}

existing_path = r"C:\Users\23234\Front-end-process-planning-workflow\日考核工具\输出\中宇产能表_2026-07-29_自动填.xlsx"

wb = openpyxl.load_workbook(existing_path, data_only=False)
ws = wb["日考核"]

print("=" * 80)
print(f"已有副本路径: {existing_path}")
print(f"Sheet: 日考核  max_row={ws.max_row}")
print("=" * 80)

results = []
all_match = True

for name, spec in computed.items():
    cell_ref = spec["cell"]
    cell = ws[cell_ref]
    existing_val = cell.value
    expected_val = spec["value"]
    target = spec["target"]

    # 读取填充色
    fill = cell.fill
    fg_color = fill.fgColor.rgb if fill.fgColor else "00000000"
    pattern = fill.patternType

    # 判定颜色含义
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

    # 对比值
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

# 额外: 检查日列达标判定是否正确
print("\n达标判定核对(日列5行):")
daily_rows = [r for r in results if r["target"] is not None]
for r in daily_rows:
    expected_color = "黄(达标)" if r["computed"] >= r["target"] else "红(未达标)"
    actual_color = r["color"]
    color_ok = expected_color == actual_color
    print(f"  {r['name']}: 值={r['computed']} 目标={r['target']} → 期望={expected_color} 实际={actual_color} {'OK' if color_ok else 'COLOR_DIFF'}")

wb.close()
