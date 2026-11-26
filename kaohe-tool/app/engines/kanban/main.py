# -*- coding: utf-8 -*-
"""日欠料看板：把最新 QLBG 欠料表灌进单文件看板（平台入口）。

看板模板 `template.html` 自带浏览器导入引擎（xlsx.js + parseWorkbook）。
本入口不复制任何解析规则，调用 vendor/sync_dashboard.py 现场抽取模板里的引擎，
用 Node 离线跑出与浏览器导入完全相同的 D（工单级）/ S（欠料条目级），再注回模板。

产物：<outdir>/QLBG看板.html（平台「日欠料看板」页直接内嵌这个文件）。
"""
import io
import json
import os
import shutil
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(os.path.dirname(HERE))
for path in (os.path.join(HERE, "vendor"), os.path.join(APP, "engines")):
    if path not in sys.path:
        sys.path.insert(0, path)

from _lib import args as lib_args        # noqa: E402
from _lib import result as lib_result    # noqa: E402

BOARD_NAME = "QLBG看板.html"


def _node():
    return shutil.which("node") or shutil.which("nodejs") or ""


def _run_sync(argv):
    """调用 sync_dashboard.main()，返回它打印的最后一段 JSON。"""
    import sync_dashboard

    old = sys.argv
    sys.argv = ["sync_dashboard.py"] + [str(a) for a in argv]
    buf = io.StringIO()
    try:
        with redirect_stdout(buf):
            try:
                sync_dashboard.main()
            except SystemExit:
                pass
    finally:
        sys.argv = old

    text = buf.getvalue()
    decoder = json.JSONDecoder()
    found = []
    pos = 0
    while True:
        start = text.find("{", pos)
        if start == -1:
            break
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            pos = start + 1
            continue
        if isinstance(obj, dict):
            found.append(obj)
        pos = end
    return (found[-1] if found else None), text


def build(argv):
    args = lib_args.parse(argv)
    files = args["files"]
    excel = files.get("qlbg")
    if not excel:
        raise SystemExit("缺少 QLBG 欠料表")

    node = _node()
    if not node:
        raise SystemExit(
            "服务器未安装 Node.js，无法离线同步看板。"
            "可改为在浏览器里打开看板页直接点「导入」选择欠料表；"
            "或在服务器/Docker 镜像里安装 nodejs 后重试。")

    template = os.path.join(HERE, "template.html")
    if not os.path.isfile(template):
        raise SystemExit("看板模板缺失：%s" % template)

    out_path = os.path.join(args["outdir"], BOARD_NAME)
    sync_argv = ["--excel", excel, "--template", template, "--out", out_path,
                 "--no-backup"]
    if args["options"].get("date"):
        sync_argv += ["--date", args["options"]["date"]]
    if args["options"].get("force"):
        sync_argv.append("--force")
    if args["dry_run"]:
        sync_argv.append("--dry-run")

    report, text = _run_sync(sync_argv)
    if not isinstance(report, dict):
        sys.stderr.write(text[-4000:])
        raise SystemExit("看板同步脚本没有返回可解析的 JSON")
    if report.get("error"):
        raise SystemExit(report["error"])

    stat = report.get("统计") or {}
    dist = stat.get("齐套状态分布") or {}
    rows = [
        {"item": "工单数", "value": stat.get("工单数")},
        {"item": "欠料条数", "value": stat.get("欠料条数")},
        {"item": "预计齐套非空", "value": stat.get("预计齐套非空")},
        {"item": "回复异常单", "value": stat.get("回复异常单")},
        {"item": "有未回复的单", "value": stat.get("有未回复的单")},
        {"item": "产量合计", "value": stat.get("产量合计")},
        {"item": "齐套状态分布", "value": "；".join(
            "%s %s" % (k, v) for k, v in dist.items()) if dist else ""},
    ]

    # 数据已一致时同步脚本不写文件；把模板落一份到产物目录，
    # 保证「看板页」始终有一个稳定路径可读，也便于下载。
    if not args["dry_run"] and report.get("ok") and not os.path.isfile(out_path):
        try:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            shutil.copy2(template, out_path)
        except (IOError, OSError):
            pass

    outputs = []
    if os.path.isfile(out_path) and not args["dry_run"]:
        outputs.append(lib_result.output(out_path))

    return {
        "ok": True,
        "engine": "kanban",
        "kpis": [
            {"label": "工单数", "value": stat.get("工单数"), "tone": "success"},
            {"label": "欠料条数", "value": stat.get("欠料条数")},
            {"label": "预计齐套非空", "value": stat.get("预计齐套非空")},
            {"label": "回复异常单", "value": stat.get("回复异常单"), "tone": "warn"},
            {"label": "有未回复的单", "value": stat.get("有未回复的单")},
            {"label": "产量合计", "value": stat.get("产量合计")},
        ],
        "facts": {
            "orders": stat.get("工单数") or 0,
            "lines": stat.get("欠料条数") or 0,
            "kit": stat.get("预计齐套非空") or 0,
            "abnormal": stat.get("回复异常单") or 0,
            "silent": stat.get("有未回复的单") or 0,
            "qty": stat.get("产量合计") or 0,
            "message": report.get("message") or "",
            "already": bool((report.get("steps") or {}).get("already_synced")),
            "dataDate": args["options"].get("date") or "",
        },
        "tables": [lib_result.table(
            "summary", "看板数据概览",
            [{"key": "item", "label": "项目"},
             {"key": "value", "label": "数值"}],
            rows,
            note="数据口径与看板浏览器「导入」完全同源；工单数/欠料条数应与欠料表一致。")],
        "warnings": [lib_result.warning(t2) for t2 in (report.get("warnings") or [])],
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
