# -*- coding: utf-8 -*-
"""每日欠回复：平台入口。状态文件放 data/state，产物另存可下载副本。"""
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


def _drop(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def build(argv):
    args = lib_args.parse(argv)
    source = args["files"].get("purchase_ledger")
    if not source:
        raise SystemExit("缺少采购欠料日回复台账")

    out_dir = args["outdir"]
    state_root = os.environ.get("HLH_STATE_DIR") or os.path.join(
        os.path.dirname(os.path.dirname(out_dir)), "state")
    state_dir = os.path.join(state_root, "no_reply")
    state_path = os.path.join(state_dir, "欠回复跟进表.xlsx")
    os.makedirs(state_dir, exist_ok=True)

    staging = os.path.join(state_dir, ".staging-%d.xlsx" % os.getpid())
    if os.path.isfile(state_path):
        shutil.copy2(state_path, staging)
    else:
        _drop(staging)

    vendor_argv = ["--inbox", args["inbox"], "--source", source, "--out", staging]
    if args["options"].get("date"):
        vendor_argv += ["--date", args["options"]["date"]]
    if args["dry_run"]:
        vendor_argv.append("--dry-run")

    import update_no_reply
    try:
        code, text = lib_vendor.call_main(update_no_reply, vendor_argv)
    except Exception:
        _drop(staging)
        raise

    objects = lib_vendor.parse_all(text)
    summary = objects[-1] if objects else None
    if not isinstance(summary, dict):
        _drop(staging)
        sys.stderr.write(text[-4000:])
        raise SystemExit("原脚本没有输出可解析的 JSON（退出码 %s）" % code)
    if code != 0 or not summary.get("ok"):
        _drop(staging)
        raise SystemExit(summary.get("reason") or "原脚本运行失败（退出码 %s）" % code)

    outputs = []
    if args["dry_run"]:
        _drop(staging)
    else:
        if not os.path.isfile(staging):
            raise SystemExit("原脚本没有生成欠回复跟进表")
        os.replace(staging, state_path)          # 状态文件原子替换
        stamp = str(summary.get("统计日期") or "unknown").replace("-", "")
        copy_path = os.path.join(out_dir, "欠回复跟进表_%s_%s.xlsx"
                                 % (stamp, time.strftime("%H%M%S")))
        shutil.copyfile(state_path, copy_path)
        outputs.append(lib_result.output(copy_path))

    rate = summary.get("回复率")
    payload = {
        "ok": True,
        "engine": "no_reply",
        "kpis": [
            {"label": "欠料款数", "value": summary.get("欠料款数")},
            {"label": "已回复", "value": summary.get("已回复"), "tone": "success"},
            {"label": "未复", "value": summary.get("未复"), "tone": "warn"},
            {"label": "逾期", "value": summary.get("逾期"), "tone": "danger"},
            {"label": "欠回复合计", "value": summary.get("欠回复合计"), "tone": "danger"},
            {"label": "回复率",
             "value": round(rate * 100, 1) if isinstance(rate, (int, float)) else None,
             "type": "pct"},
        ],
        "facts": {
            "total": summary.get("欠料款数") or 0,
            "no_reply": summary.get("欠回复合计") or 0,
            "abn": summary.get("未复") or 0,
            "over": summary.get("逾期") or 0,
            "detail_rows": len(summary.get("明细") or []),
        },
        "tables": [
            lib_result.table(
                "detail", "欠回复明细",
                [{"key": "采购员", "label": "采购员"},
                 {"key": "品号", "label": "品号"},
                 {"key": "客户", "label": "客户"},
                 {"key": "累计欠料", "label": "累计欠料", "type": "int"},
                 {"key": "交期回复", "label": "交期回复"},
                 {"key": "回复状态", "label": "回复状态", "type": "status"},
                 {"key": "逾期天数", "label": "逾期天数", "type": "int"},
                 {"key": "距上线天数", "label": "距上线天数", "type": "int"}],
                summary.get("明细") or [],
                note="排序：逾期 → 回复异常 → 未回复；同状态内逾期天数大的在前。"),
            lib_result.table(
                "by_person", "按人汇总",
                [{"key": "采购员", "label": "采购员"},
                 {"key": "欠料款数", "label": "欠料款数", "type": "int"},
                 {"key": "已回复", "label": "已回复", "type": "int"},
                 {"key": "未复", "label": "未复", "type": "int"},
                 {"key": "逾期", "label": "逾期", "type": "int"},
                 {"key": "欠回复", "label": "欠回复合计", "type": "int"}],
                summary.get("按人明细") or []),
        ],
        "warnings": [],
        "outputs": outputs,
    }
    return payload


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
