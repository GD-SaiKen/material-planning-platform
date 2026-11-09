# -*- coding: utf-8 -*-
"""月计划回填：平台入口。保留 XML 直改，不换 openpyxl 保存。"""
import os
import shutil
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

DETAIL_COLUMNS = [
    {"key": "wo", "label": "工单号"},
    {"key": "kind", "label": "类型", "type": "status"},
    {"key": "date", "label": "日期"},
    {"key": "sheetValue", "label": "表内值", "type": "int"},
    {"key": "mesValue", "label": "MES 值", "type": "int"},
    {"key": "note", "label": "说明"},
]


def _side(sheet):
    name = str(sheet).upper()
    if name.startswith("LP"):
        return "LP"
    if name.startswith("BC"):
        return "BC"
    return ""


def _blank():
    return {"prod": 0, "recv": 0, "no_mes": 0,
            "conflicts": [], "dropped": [], "over": [], "outputs": []}


def _rows(bucket):
    rows = []
    for item in bucket["conflicts"]:
        try:
            rows.append({"wo": item[1], "kind": "冲突", "date": item[3],
                         "sheetValue": item[4], "mesValue": item[5],
                         "note": ("投产" if item[2] == "prod" else "入库")
                                 + "：同一天两边数量不一致，已取 MES"})
        except IndexError:
            continue
    for item in bucket["dropped"]:
        try:
            rows.append({"wo": item[1], "kind": "丢弃", "date": item[3],
                         "sheetValue": None, "mesValue": None,
                         "note": ("投产" if item[2] == "prod" else "入库")
                                 + "：MES 里没有这个日期，已丢弃手填"})
        except IndexError:
            continue
    for item in bucket["over"]:
        try:
            rows.append({"wo": item[1], "kind": "超量", "date": "",
                         "sheetValue": item[2], "mesValue": item[3],
                         "note": "入库数 > 订单数量，未入库会算成负数"})
        except IndexError:
            continue
    return rows


def build(argv):
    args = lib_args.parse(argv)
    files = args["files"]
    mes, lp, bc = files.get("mes"), files.get("lp_plan"), files.get("bc_plan")
    if not (mes and lp and bc):
        raise SystemExit("缺少 MES 报表或 LP / BC 月计划表")

    vendor_argv = ["--mes", mes, "--plan", lp, bc, "--outdir", args["outdir"]]
    if args["options"].get("ym"):
        vendor_argv += ["--ym", args["options"]["ym"]]
    if args["options"].get("year"):
        vendor_argv += ["--year", str(args["options"]["year"])]
    if args["options"].get("skip_summary"):
        vendor_argv.append("--skip-summary")
    if args["dry_run"]:
        vendor_argv.append("--dry-run")

    import run_all
    code, text = lib_vendor.call_main(run_all, vendor_argv)
    objects = lib_vendor.parse_all(text)
    if not objects:
        sys.stderr.write(text[-4000:])
        raise SystemExit("原脚本没有输出可解析的 JSON（退出码 %s）" % code)

    detail = {"BC": _blank(), "LP": _blank()}
    summary = {"BC": {"changes": 0, "warnings": 0}, "LP": {"changes": 0, "warnings": 0}}
    errors = []

    for obj in objects:
        block = obj.get("明细页")
        if isinstance(block, dict):
            if block.get("error"):
                errors.append("%s：%s" % (obj.get("file", ""), block["error"]))
            for sheet, st in block.items():
                if not isinstance(st, dict):
                    continue
                if st.get("error"):
                    errors.append("%s：%s" % (sheet, st["error"]))
                    continue
                key = _side(sheet)
                if not key:
                    continue
                d = detail[key]
                d["prod"] += int(st.get("chg_prod") or 0)
                d["recv"] += int(st.get("chg_recv") or 0)
                d["no_mes"] += int(st.get("no_mes") or 0)
                d["conflicts"] += list(st.get("conflicts") or [])
                d["dropped"] += list(st.get("dropped") or [])
                d["over"] += list(st.get("over") or [])
                if st.get("output"):
                    d["outputs"].append(st["output"])

        block = obj.get("达成汇总")
        if isinstance(block, dict):
            if block.get("error"):
                errors.append("%s：%s" % (obj.get("file", ""), block["error"]))
            for sheet, st in block.items():
                if not isinstance(st, dict) or st.get("error"):
                    continue
                key = _side(sheet)
                if not key:
                    continue
                summary[key]["changes"] += len(st.get("changes") or [])
                summary[key]["warnings"] += len(st.get("total_warnings") or [])

    # 同一天重复运行不能静默覆盖：文件名追加运行时刻
    outputs, seen = [], set()
    if not args["dry_run"]:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for key in ("BC", "LP"):
            for path in detail[key]["outputs"]:
                if not path or path in seen or not os.path.isfile(path):
                    continue
                seen.add(path)
                stem, ext = os.path.splitext(path)
                dst = "%s_%s%s" % (stem, stamp, ext)
                shutil.move(path, dst)
                outputs.append(lib_result.output(dst))

    conflicts = len(detail["BC"]["conflicts"]) + len(detail["LP"]["conflicts"])
    dropped = len(detail["BC"]["dropped"]) + len(detail["LP"]["dropped"])
    over = len(detail["BC"]["over"]) + len(detail["LP"]["over"])

    return {
        "ok": not errors or bool(outputs),
        "engine": "month_plan",
        "kpis": [
            {"label": "BC 投产改动", "value": detail["BC"]["prod"]},
            {"label": "BC 入库改动", "value": detail["BC"]["recv"]},
            {"label": "LP 投产改动", "value": detail["LP"]["prod"]},
            {"label": "LP 入库改动", "value": detail["LP"]["recv"]},
            {"label": "冲突", "value": conflicts, "tone": "warn"},
        ],
        "facts": {
            "conflicts": conflicts,
            "dropped": dropped,
            "over": over,
            "total_warnings": summary["BC"]["warnings"] + summary["LP"]["warnings"],
            "platform": sys.platform,
        },
        "tables": [
            lib_result.table("detail_bc", "BC 明细", DETAIL_COLUMNS, _rows(detail["BC"]),
                             note="只列冲突 / 丢弃手填 / 超订单三类异常；正常改动只计数。"),
            lib_result.table("detail_lp", "LP 明细", DETAIL_COLUMNS, _rows(detail["LP"]),
                             note="同 BC；LP 一般只有成品段。"),
        ],
        "warnings": [lib_result.warning(e, level="error") for e in errors],
        "outputs": outputs,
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
