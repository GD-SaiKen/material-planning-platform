# -*- coding: utf-8 -*-
"""采购欠料回复：平台入口。只做参数翻译与结果整形，不重写业务规则。

2026-11-26 起对齐 D 盘「采购每日回复更新」2026-11-25 口径：
  · 预计产量扣 MES 累计投产（11-16）
  · 涂装/印刷回复写入 AY/AZ + BA 明细，齐套=是 一律记 OK（11-16）
  · 不欠料工单附表扣减后衔接进欠料表（11-16）
  · 外购件待检在欠料明细格内标注，待检满足改回复为当天（11-17）
  · 已不欠料且已完成全部投料的工单从报告剔除（11-18）
"""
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


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _dict(value):
    return value if isinstance(value, dict) else {}


def _input_rows(summary):
    """四个可选出参/入参的处理情况，给页面一张「本次用到了什么」表。"""
    rows = []

    y = _dict(summary.get("预计产量(MES扣减)"))
    rows.append({
        "item": "预计产量扣减",
        "status": "已处理" if y.get("可用") else "未处理",
        "detail": (f"{y.get('MES文件') or 'MES'}：改动 {y.get('改动行数', 0)} 行，"
                   f"有 MES 记录 {y.get('有MES记录', 0)} 单")
                  if y.get("可用") else y.get("原因", ""),
    })

    t = _dict(summary.get("涂装印刷回复"))
    rows.append({
        "item": "涂装 / 印刷回复",
        "status": "已处理" if t.get("可用") else "未处理",
        "detail": (f"{t.get('源文件') or '涂装印刷回复表'}：涂装非空 {t.get('涂装回复非空', 0)}，"
                   f"印刷非空 {t.get('印刷回复非空', 0)}，齐套=是强制 OK {t.get('齐套=是强制OK改动', 0)}")
                  if t.get("可用") else t.get("原因", ""),
    })

    f = _dict(summary.get("不欠料工单衔接"))
    rows.append({
        "item": "不欠料工单衔接",
        "status": "已处理" if f.get("可用") else "未处理",
        "detail": (f"{f.get('附表文件') or '附表'}：衔接 {f.get('衔接新行', 0)} 单，"
                   f"跳过已完成 {f.get('已完成投料跳过', 0)} 单，"
                   f"合计 {f.get('原合计')} → {f.get('衔接后合计')}")
                  if f.get("可用") else f.get("原因", ""),
    })

    d = _dict(summary.get("外购件待检"))
    rows.append({
        "item": "外购件待检",
        "status": "已处理" if d.get("可用") else "未处理",
        "detail": (f"{d.get('源文件') or '待检明细'}：标注 {d.get('标注格位', 0)} 格 / "
                   f"{d.get('标注品号数', 0)} 个品号，未匹配 {d.get('未匹配品号数', 0)} 个")
                  if d.get("可用") else d.get("原因", ""),
    })

    x = _dict(summary.get("已完成投料剔除"))
    rows.append({
        "item": "已完成投料剔除",
        "status": "已处理" if x.get("可用") else "未处理",
        "detail": (f"主表剔除 {x.get('主表剔除单数', 0)} 单，衔接环节同口径跳过 "
                   f"{x.get('衔接环节同口径跳过', 0)} 单")
                  if x.get("可用") else x.get("原因", ""),
    })
    return rows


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
    for key, flag in (("mes", "--mes"), ("tuyin", "--tuyin"),
                      ("no_shortage", "--fu"), ("pending_inspection", "--dq")):
        if files.get(key):
            vendor_argv += [flag, files[key]]
    if args["options"].get("date"):
        vendor_argv += ["--date", args["options"]["date"]]
    if args["options"].get("mark_ok"):
        vendor_argv.append("--mark-ok")
    if args["options"].get("keep_done"):
        vendor_argv.append("--keep-done")
    if args["options"].get("write_unpaired"):
        vendor_argv.append("--write-unpaired")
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
    unpaired = summary.get("未配对留空")
    unpaired = unpaired if isinstance(unpaired, dict) else {}
    columns = summary.get("识别列块") or {}
    rows = [{"person": person, "replyColumn": columns.get(person, ""),
             "written": written.get(person, 0), "unpaired": unpaired.get(person, 0)}
            for person in sorted(written)]

    y = _dict(summary.get("预计产量(MES扣减)"))
    t = _dict(summary.get("涂装印刷回复"))
    f = _dict(summary.get("不欠料工单衔接"))
    d = _dict(summary.get("外购件待检"))
    x = _dict(summary.get("已完成投料剔除"))

    out_file = summary.get("输出文件")
    fu_file = f.get("附表产物")
    outputs = []
    for path in (out_file, fu_file):
        if path and os.path.isfile(path):
            outputs.append(lib_result.output(path))

    return {
        "ok": True,
        "engine": "reply",
        "kpis": [
            {"label": "来源订单", "value": summary.get("来源订单数")},
            {"label": "匹配订单", "value": summary.get("匹配订单")},
            {"label": "写入单元格", "value": summary.get("写入单元格"), "tone": "success"},
            {"label": "预计产量扣减", "value": y.get("改动行数") if y.get("可用") else 0},
            {"label": "涂印回复写入", "value": (t.get("涂装回复非空", 0) + t.get("印刷回复非空", 0))
             if t.get("可用") else 0},
            {"label": "剔除已完成单", "value": x.get("主表剔除单数") if x.get("可用") else 0},
        ],
        "facts": {
            "unmatched": summary.get("来源订单未匹配") or 0,
            "unpaired": summary.get("目标欠料信息为空却有回复") or 0,
            "written": summary.get("写入单元格") or 0,
            "blocks": len(columns),
            "bridged": f.get("衔接新行") if f.get("可用") else 0,
            "pending": d.get("标注格位") if d.get("可用") else 0,
            "dropped": x.get("主表剔除单数") if x.get("可用") else 0,
            "ruleViolations": summary.get("铁律违规(A/B空但回复非空)") or 0,
        },
        "tables": [
            lib_result.table(
                "by_person", "按采购员写入",
                [{"key": "person", "label": "采购员"},
                 {"key": "replyColumn", "label": "回复确认列"},
                 {"key": "written", "label": "写入格数", "type": "int"},
                 {"key": "unpaired", "label": "未配对格数", "type": "int"}],
                rows,
                note="罗萍 / 刘七妹 / 刘七妹(精机M68) 三块永不写入，不在本表。"),
            lib_result.table(
                "inputs", "本次处理了什么",
                [{"key": "item", "label": "环节"},
                 {"key": "status", "label": "状态"},
                 {"key": "detail", "label": "明细"}],
                _input_rows(summary),
                note="可选项没有文件时保持底稿原值，不阻断主流程。"),
        ],
        "warnings": [lib_result.warning(t2) for t2 in (summary.get("警告") or [])],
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
