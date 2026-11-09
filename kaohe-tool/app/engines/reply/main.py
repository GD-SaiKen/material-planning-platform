# -*- coding: utf-8 -*-
"""采购欠料回复：平台入口。只做参数翻译与结果整形，不重写业务规则。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(HERE))
for path in (os.path.join(HERE, "vendor"), os.path.join(APP, "engines")):
    if path not in sys.path:
        sys.path.insert(0, path)

from _lib import args as lib_args        # noqa: E402
from _lib import result as lib_result    # noqa: E402
from _lib import vendor as lib_vendor    # noqa: E402


def build(argv):
    args = lib_args.parse(argv)
    files = args["files"]
    source = files.get("purchase_ledger")
    master = files.get("qlbg_base")
    if not source or not master:
        raise SystemExit("缺少采购台账或 QLBG 底稿")

    # 设计 §4.4：默认「不跳过未配对」，由适配器在页面告警
    vendor_argv = ["--inbox", args["inbox"], "--outdir", args["outdir"],
                   "--source", source, "--master", master]
    if args["options"].get("date"):
        vendor_argv += ["--date", args["options"]["date"]]
    if args["dry_run"]:
        vendor_argv.append("--dry-run")

    import update_qlbg_reply
    code, text = lib_vendor.call_main(update_qlbg_reply, vendor_argv)
    objects = lib_vendor.parse_all(text)
    summary = objects[-1] if objects else None
    if not isinstance(summary, dict):
        sys.stderr.write(text[-4000:])
        raise SystemExit("原脚本没有输出可解析的 JSON（退出码 %s）" % code)
    if not summary.get("ok"):
        raise SystemExit(summary.get("reason") or "原脚本报告失败")

    written = summary.get("按人写入") or {}
    unpaired = summary.get("按人未配对") or {}
    columns = summary.get("识别列块") or {}
    rows = [{"person": person, "replyColumn": columns.get(person, ""),
             "written": written.get(person, 0), "unpaired": unpaired.get(person, 0)}
            for person in sorted(written)]

    out_file = summary.get("输出文件")
    return {
        "ok": True,
        "engine": "reply",
        "kpis": [
            {"label": "来源订单", "value": summary.get("来源订单数")},
            {"label": "匹配订单", "value": summary.get("匹配订单")},
            {"label": "写入单元格", "value": summary.get("写入单元格"), "tone": "success"},
            {"label": "覆盖旧值", "value": summary.get("覆盖旧值")},
            {"label": "底稿欠料为空却有回复",
             "value": summary.get("目标欠料信息为空却有回复"), "tone": "warn"},
        ],
        "facts": {
            "unmatched": summary.get("来源订单未匹配") or 0,
            "unpaired": summary.get("目标欠料信息为空却有回复") or 0,
            "written": summary.get("写入单元格") or 0,
            "blocks": len(columns),
        },
        "tables": [lib_result.table(
            "by_person", "按采购员写入",
            [{"key": "person", "label": "采购员"},
             {"key": "replyColumn", "label": "回复确认列"},
             {"key": "written", "label": "写入格数", "type": "int"},
             {"key": "unpaired", "label": "未配对格数", "type": "int"}],
            rows,
            note="罗萍 / 刘七妹 / 刘七妹(精机M68) 三块永不写入，不在本表。")],
        "warnings": [lib_result.warning(t) for t in (summary.get("警告") or [])],
        "outputs": ([lib_result.output(out_file)]
                    if out_file and os.path.isfile(out_file) else []),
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
