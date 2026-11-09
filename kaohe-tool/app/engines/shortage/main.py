# -*- coding: utf-8 -*-
"""前车间欠料分析：平台入口。只补结果契约，不重写口径。"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(HERE))
for path in (os.path.join(HERE, "vendor"), os.path.join(APP, "engines")):
    if path not in sys.path:
        sys.path.insert(0, path)

from _lib import args as lib_args        # noqa: E402
from _lib import result as lib_result    # noqa: E402
from _lib import vendor as lib_vendor    # noqa: E402

TEMPLATE = os.path.join(HERE, "vendor", "assets", "模板_欠料分析_涂装与组装分开.xlsx")

COLUMNS = [
    {"key": "rank", "label": "#", "type": "int"},
    {"key": "mat", "label": "料号"},
    {"key": "name", "label": "物料名称"},
    {"key": "times", "label": "欠料次数", "type": "int"},
    {"key": "need", "label": "累计欠料量", "type": "int"},
    {"key": "cat", "label": "处理方案", "type": "status"},
    {"key": "text", "label": "方案说明"},
    {"key": "stock", "label": "毛胚结存", "type": "int"},
    {"key": "sch", "label": "排产情况"},
    {"key": "gap", "label": "缺口", "type": "int"},
    {"key": "orders", "label": "涉及工单"},
    {"key": "customers", "label": "涉及客户"},
    {"key": "range", "label": "记录值区间（按机种）"},
    {"key": "note", "label": "备注"},
]


def build(argv):
    args = lib_args.parse(argv)
    src = args["files"].get("injection_shortage")
    if not src:
        raise SystemExit("缺少注塑件欠料跟进表")

    date = args["options"].get("date") or ""
    if not date:
        match = re.search(r"(20\d{6})", os.path.basename(src))
        if not match:
            raise SystemExit("文件名里没有 8 位日期，请显式选统计日期")
        raw = match.group(1)
        date = "%s-%s-%s" % (raw[:4], raw[4:6], raw[6:8])

    out_path = os.path.join(args["outdir"], "欠料分析_涂装与组装分开_%s_%s.xlsx"
                            % (date.replace("-", ""), time.strftime("%H%M%S")))
    vendor_argv = ["--src", src, "--out", out_path, "--template", TEMPLATE, "--date", date]
    if args["options"].get("prev_note"):
        vendor_argv += ["--prev-note", args["options"]["prev_note"]]

    import analyze_shortage
    code, text = lib_vendor.call_main_argv(analyze_shortage, vendor_argv)
    objects = lib_vendor.parse_all(text)
    summary = objects[-1] if objects else None
    if not isinstance(summary, dict):
        sys.stderr.write(text[-4000:])
        raise SystemExit("原脚本没有输出可解析的 JSON（退出码 %s）" % code)
    if not summary.get("ok"):
        raise SystemExit(summary.get("reason") or "原脚本报告失败")

    rows = summary.get("rows") or {}
    counts = summary.get("分类") or {}
    need = summary.get("累计欠料") or {}
    failed = summary.get("解析失败数") or 0

    def bucket(kind, name):
        value = (counts.get(kind) or {}).get(name)
        return len(value) if isinstance(value, list) else int(value or 0)

    return {
        "ok": True,
        "engine": "shortage",
        "kpis": [
            {"label": "涂装料号", "value": (summary.get("料号数") or {}).get("涂装")},
            {"label": "组装料号", "value": (summary.get("料号数") or {}).get("组装")},
            {"label": "涂装累计欠料", "value": need.get("涂装")},
            {"label": "组装累计欠料", "value": need.get("组装")},
            {"label": "解析失败", "value": failed,
             "tone": "danger" if failed else "success"},
        ],
        "facts": {
            "paint": (summary.get("料号数") or {}).get("涂装") or 0,
            "assembly": (summary.get("料号数") or {}).get("组装") or 0,
            "overlap": len(summary.get("重叠料号") or []),
            "failed": failed,
            "no_source": bucket("涂装", "无来源") + bucket("组装", "无来源"),
        },
        "tables": [
            lib_result.table("paint", "欠涂装毛胚", COLUMNS, rows.get("涂装") or [],
                             note="来自欠料信息 A 列；同一料号跨工单取最大值，不累加。"),
            lib_result.table("assembly", "欠组装毛胚", COLUMNS, rows.get("组装") or [],
                             note="来自欠料信息 B 列；两边都出现的料号不合并。"),
        ],
        "warnings": ([lib_result.warning("有 %d 条欠料单元格解析失败，先看原文再交付" % failed,
                                         level="error")] if failed else []),
        "outputs": ([lib_result.output(out_path)] if os.path.isfile(out_path) else []),
    }


def main():
    args = lib_args.parse(sys.argv[1:])
    try:
        payload = build(sys.argv[1:])
    except SystemExit as exc:
        payload = {"ok": False, "error": str(exc)}
    except Exception as exc:
        payload = {"ok": False, "error": "引擎异常：%s" % exc}
    if args["result_json"]:
        lib_result.write(args["result_json"], payload)
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
