# -*- coding: utf-8 -*-
"""引擎 JSON -> 前端视图模型。

这是唯一允许出现“中文键名”的边界层。前端只认这里的英文结构；
以后引擎改字段、或换一套引擎，只需要改本文件。

数值约定：
  · 计数一律整数或 None（None 表示“源表没有这一天的数据”，前端显示 —）；
  · 比率一律百分数（0–100 的一位小数），空值 None；
  · 缺口为负数（引擎口径：已完成 − 应完成），前端按“缺 N 套”展示。
"""
from __future__ import annotations

TUYIN_NAMES = ("涂装", "印刷")


def _int(value):
    if value is None or value is True or value is False:
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def _float(value, digits=1):
    if value is None:
        return None
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _ratio_pct(value, digits=1):
    """0–1 的比率转百分数；>1 视为已经是百分数。"""
    num = _float(value, 6)
    if num is None:
        return None
    if abs(num) <= 1.0:
        num *= 100.0
    return round(num, digits)


def _text(value):
    if value is None:
        return ""
    return str(value)


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _ready_row(name, ready, lag, imp):
    return {
        "name": name,
        "today": _int(ready.get("当日")),
        "cum": _int(ready.get("累计")),
        "prev": _int(ready.get("前一日累计")),
        "lead": _int(ready.get("提前期")),
        "windowEnd": _text(ready.get("窗口至")),
        "need": _int(lag.get("应完成")),
        "behind": _int(lag.get("套数")),
        "deadline": _text(lag.get("截止")),
        "importDays": _int(imp.get("实际导入天数")),
        "dailyTarget": _int(imp.get("每日目标")),
        "importNeed": _int(imp.get("应完成(按导入天数)")),
        "importRate": _ratio_pct(imp.get("导入达成率")),
        "avgDaily": _float(imp.get("日均完成")),
    }


def _output_row(name, item):
    rate = _float(item.get("达成率"))
    return {
        "name": name,
        "done": _int(item.get("完工")),
        "plan": _int(item.get("计划")),
        "rate": rate,
        "behind": _int(item.get("落后")),
        "workdays": _int(item.get("上班天数")),
        "note": _text(item.get("备注")),
    }


def _basename(path):
    """同时兼容 Windows / POSIX 分隔符（容器测试会喂 Windows 路径）。"""
    return str(path or "").replace("\\", "/").rsplit("/", 1)[-1]


def build_view(payload, elapsed=0.0, log=""):
    """把引擎返回的 dict 整理成稳定的视图模型。"""
    payload = _dict(payload)
    skipped = bool(payload.get("skipped"))
    output_path = _text(payload.get("输出"))

    ready_map = _dict(payload.get("齐料"))
    lag_map = _dict(payload.get("累计落后"))
    tuyin_map = _dict(payload.get("涂印"))
    output_map = _dict(payload.get("产出"))
    import_map = _dict(_dict(payload.get("导入天数口径")).get("明细"))

    front_rows = []
    tuyin_rows = []
    for name in ready_map:
        ready = _dict(ready_map.get(name))
        lag = _dict(lag_map.get(name))
        imp = _dict(import_map.get(name))
        row = _ready_row(name, ready, lag, imp)
        if name in TUYIN_NAMES:
            extra = _dict(tuyin_map.get(name))
            if extra.get("当日") is not None:
                row["today"] = _int(extra.get("当日"))
            if extra.get("累计") is not None:
                row["cum"] = _int(extra.get("累计"))
            row["openOrders"] = _int(lag.get("未完成单数"))
            row["note"] = _text(extra.get("备注"))
            tuyin_rows.append(row)
        else:
            front_rows.append(row)

    # 引擎把涂装 / 印刷 单独放在「涂印」里，不在「齐料」里（齐料只有 6 个前工序）。
    # 只遍历 齐料 会让页面永远少这两行，这里按「涂印」补齐；已有则不重复。
    seen_tuyin = set(r["name"] for r in tuyin_rows)
    for name in tuyin_map:
        if name in seen_tuyin:
            continue
        extra = _dict(tuyin_map.get(name))
        lag = _dict(lag_map.get(name))
        row = _ready_row(name, _dict(ready_map.get(name)), lag,
                         _dict(import_map.get(name)))
        if extra.get("当日") is not None:
            row["today"] = _int(extra.get("当日"))
        if extra.get("累计") is not None:
            row["cum"] = _int(extra.get("累计"))
        row["openOrders"] = _int(lag.get("未完成单数"))
        row["note"] = _text(extra.get("备注"))
        tuyin_rows.append(row)

    output_rows = [_output_row(name, _dict(item)) for name, item in output_map.items()]

    output_done = sum(r["done"] or 0 for r in output_rows)
    output_plan = sum(r["plan"] or 0 for r in output_rows)
    output_rate = round(output_done * 100.0 / output_plan, 1) if output_plan else None

    front_today = sum(r["today"] or 0 for r in front_rows)
    front_cum = sum(r["cum"] or 0 for r in front_rows)
    front_behind = sum(r["behind"] or 0 for r in front_rows)

    meta = {
        "newColumnDate": _text(payload.get("新列日期")),
        "targetDate": _text(payload.get("考核日")),
        "outputPath": output_path,
        "outputName": _basename(output_path),
        "outputExists": bool(payload.get("_outExists") and output_path),
        "schedule": _text(_dict(payload.get("导入天数口径")).get("排班")),
        "scheduleLabel": _text(_dict(payload.get("导入天数口径")).get("说明")),
    }

    sync = {
        "qlbgOrders": _int(payload.get("QLBG工单数")),
        "overlayRows": _int(payload.get("覆盖欠料_有效行")),
        "overlayCells": _int(payload.get("欠料写回_格")),
        "clearedRows": _int(payload.get("欠料清空_工单数")),
        "clearedCells": _int(payload.get("欠料清空_格")),
        "appended": _int(payload.get("订单明细_新单追加")),
        "skippedOld": len(_list(payload.get("订单明细_跳过老单"))),
        "marked": _int(payload.get("组装投产_标记已投")),
        "inboundTuyin": _int(payload.get("入库日期_涂装")),
        "inboundYin": _int(payload.get("入库日期_印刷")),
        "recalc": _text(payload.get("Excel重算")),
    }

    return {
        "ok": bool(payload.get("ok")),
        "skipped": skipped,
        "error": _text(payload.get("error")),
        "reason": _text(payload.get("reason")),
        "elapsed": round(float(elapsed or 0.0), 1),
        "meta": meta,
        "summary": {
            "frontToday": front_today,
            "frontCum": front_cum,
            "frontBehind": front_behind,
            "outputDone": output_done,
            "outputPlan": output_plan,
            "outputRate": output_rate,
        },
        "ready": front_rows,
        "tuyin": tuyin_rows,
        "output": output_rows,
        "sync": sync,
        "warnings": [_text(w) for w in _list(payload.get("警告")) if w],
        "log": (log or "")[-4000:],
    }
