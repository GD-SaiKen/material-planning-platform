# -*- coding: utf-8 -*-
"""月计划回填：引擎结果 -> 统一视图。"""
from __future__ import annotations

from . import common


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def build(result, elapsed=0.0, log=""):
    view = common.normalize(result, elapsed, module="month-plan",
                            title="月计划回填", log=log)
    facts = result.get("facts") or {}

    if str(facts.get("platform", "")).startswith("linux"):
        view["warnings"].append({
            "level": "info",
            "text": "服务端没有 Excel：产物里的「未投产 / 未入库」公式缓存为空，"
                    "下载后用 Excel 或 WPS 打开会自动重算。",
        })

    if _int(facts.get("total_warnings")):
        view["warnings"].append({
            "level": "warn",
            "text": "汇总页「总计」公式与各周小计之和对不上（%d 处），确认是不是漏了一周。"
                    % _int(facts.get("total_warnings")),
        })

    if _int(facts.get("over")):
        view["warnings"].append({
            "level": "warn",
            "text": "有 %d 行入库数 > 订单数量，会算成负的「未入库」，一般是返工/多入库。"
                    % _int(facts.get("over")),
        })
    return view
