# -*- coding: utf-8 -*-
"""每日欠回复：引擎结果 -> 统一视图。"""
from __future__ import annotations

from . import common


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def build(result, elapsed=0.0, log=""):
    view = common.normalize(result, elapsed, module="no-reply",
                            title="每日欠回复", log=log)
    facts = result.get("facts") or {}
    abn = _int(facts.get("abn"))
    over = _int(facts.get("over"))
    total = _int(facts.get("no_reply"))

    if total != abn + over:
        view["warnings"].append({
            "level": "error",
            "text": "欠回复合计 %d 与「未复 %d + 逾期 %d = %d」对不上，"
                    "先核对源台账的未复笔数、再看本表。" % (total, abn, over, abn + over),
        })

    for item in view["summary"]["kpis"]:
        if item.get("label") == "回复率" and item.get("value") is not None:
            item["note"] = "已回复 ÷ 欠料款数（笔数口径）"

    view["warnings"].append({
        "level": "info",
        "text": "统计日期 ≠ 数据日期：上午 10 点前用的是前一天台账，逾期天数按统计日期算。",
    })
    return view
