# -*- coding: utf-8 -*-
"""模块注册表。

一个 MODULES 字典驱动：侧栏导航、数据源槽位、参数表单、引擎调度、下载范围。
新增页面 = 加一条注册 + 一个引擎 + 一个 module_views 适配器，前端不再复制逻辑。

约定：
  · slot 有 patterns 时按文件名正则识别；
  · slot 没有 patterns（"others"）时取“没有被任何已声明 patterns 认领”的工作簿，
    用于 MES 这类文件名随机、只能靠内容确认的导出；
  · engine_installed() 决定页面能不能给“开始运行”按钮，缺引擎时只显示未就绪。
"""
from __future__ import annotations

import os
import re

from . import config, sources

# ---------------------------------------------------------------- 注册表

MODULES = {
    "daily": {
        "label": "每日产能更新",
        "group": "计划",
        "route": "#/daily",
        "icon": "chart",
        "engine": "daily",
        "output_dir": "",
        "adapter": "daily",
        "slots": [
            {"key": "master", "label": "中宇产能表", "note": "底稿 · 决定写入哪一天",
             "patterns": (r"^中宇产能表",)},
            {"key": "qlbg", "label": "QLBG 欠料", "note": "欠料 · 覆盖订单明细",
             "patterns": (r"^QLBG",)},
            {"key": "tuyin", "label": "齐套涂印 V2", "note": "涂装 / 印刷齐套数",
             "patterns": (r"^齐套涂印",)},
            {"key": "mes", "label": "MES 投产", "note": "当班完工 · 按内容识别"},
        ],
        "options": [
            {"key": "force", "type": "checkbox", "label": "强制重算", "default": False},
            {"key": "recalc", "type": "checkbox", "label": "调用 Excel 重算", "default": True},
            {"key": "catchup", "type": "checkbox", "label": "追平断档", "default": True,
             "hint": "底稿落后时，自动逐日补到昨天"},
            {"key": "schedule", "type": "select", "label": "排班", "default": "double",
             "choices": [("double", "双休"), ("single", "单休")]},
        ],
        "preview": False,
    },
    "month-plan": {
        "label": "月计划回填",
        "group": "计划",
        "route": "#/month-plan",
        "icon": "calendar",
        "engine": "month_plan",
        "output_dir": "month-plan",
        "adapter": "month_plan",
        "slots": [
            {"key": "mes", "label": "MES 报表", "note": "投产 / 入库 · 按内容识别"},
            {"key": "lp_plan", "label": "LP 月计划", "note": "明细页 + 达成汇总",
             "patterns": (r"^LP.*计划",)},
            {"key": "bc_plan", "label": "BC 月计划", "note": "明细页 + 达成汇总",
             "patterns": (r"^BC.*计划",)},
        ],
        "options": [
            {"key": "ym", "type": "month", "label": "年月",
             "hint": "默认取运行当月；跨月补录请显式选择"},
            {"key": "year", "type": "number", "label": "年份", "hint": "明细页 M-D 归属年份"},
            {"key": "skip_summary", "type": "checkbox", "label": "只更新明细", "default": False},
        ],
        "preview": False,
    },
    "shortage": {
        "label": "前车间欠料分析",
        "group": "欠料",
        "route": "#/shortage",
        "icon": "package",
        "engine": "shortage",
        "output_dir": "shortage",
        "adapter": "shortage",
        "slots": [
            {"key": "injection_shortage", "label": "注塑件欠料跟进",
             "note": "欠料明细 / 毛胚明细 / 排产明细",
             "patterns": (r"^注塑件欠料跟进",)},
        ],
        "options": [
            {"key": "date", "type": "date", "label": "统计日期",
             "hint": "默认取文件名 8 位日期"},
            {"key": "prev_note", "type": "text", "label": "上一版备注",
             "hint": "可选，写入结论第 7 条"},
        ],
        "preview": False,
    },
    "reply": {
        "label": "采购欠料回复",
        "group": "欠料",
        "route": "#/reply",
        "icon": "reply",
        "engine": "reply",
        "output_dir": "reply",
        "adapter": "reply",
        "slots": [
            {"key": "purchase_ledger", "label": "采购欠料日回复",
             "note": "取「齐套回复NEW」",
             "patterns": (r"^采购欠料日回复",)},
            {"key": "qlbg_base", "label": "QLBG 欠料底稿",
             "note": "第 2 行人员名、第 3 行表头",
             "patterns": (r"^QLBG按人员RENA",)},
            {"key": "mes", "label": "MES 投产",
             "note": "预计产量扣减 · 按内容识别", "required": False},
            {"key": "tuyin", "label": "涂装印刷欠料回复",
             "note": "AY/AZ 涂装 / 印刷回复、BA 明细",
             "patterns": (r"^涂装印刷",), "required": False},
            {"key": "no_shortage", "label": "不欠料工单附表",
             "note": "扣减后衔接进欠料表",
             "patterns": (r"^QLBG按人员不欠料",), "required": False},
            {"key": "pending_inspection", "label": "到货待检明细",
             "note": "外购件待检在欠料格内标注",
             "patterns": (r"待检明细",), "required": False},
        ],
        "options": [
            {"key": "date", "type": "date", "label": "更新日期",
             "hint": "默认取台账文件名日期"},
            {"key": "mark_ok", "type": "checkbox", "label": "无欠料写 OK（旧口径）",
             "default": False},
            {"key": "keep_done", "type": "checkbox", "label": "保留已完成投料单",
             "default": False},
            {"key": "write_unpaired", "type": "checkbox", "label": "未配对也照写",
             "default": False},
        ],
        "preview": False,
    },
    "kanban": {
        "label": "日欠料看板",
        "group": "欠料",
        "route": "#/kanban",
        "icon": "chart",
        "engine": "kanban",
        "output_dir": "kanban",
        "adapter": "kanban",
        "slots": [
            {"key": "qlbg", "label": "QLBG 欠料表",
             "note": "采购回复后的最新 RENA 欠料表",
             "patterns": (r"^QLBG按人员RENA",)},
        ],
        "options": [
            {"key": "date", "type": "date", "label": "看板日期",
             "hint": "默认今天；决定看板的 TODAY（齐套/交期按它算）"},
            {"key": "force", "type": "checkbox", "label": "强制重写",
             "default": False},
        ],
        "preview": False,
    },
}

# 所有已声明的文件名规则，用于 "others" 槽位排他
_ALL_PATTERNS = tuple(
    p
    for spec in MODULES.values()
    for slot in spec["slots"]
    for p in (slot.get("patterns") or ())
)


def get(key):
    """按 key 取模块；未知 key 返回 None（由 api 层转 400）。"""
    return MODULES.get(key)


def public_list():
    """给 /api/modules 的清单，只暴露前端需要的字段。"""
    out = []
    for key, spec in MODULES.items():
        out.append({
            "key": key,
            "label": spec["label"],
            "group": spec["group"],
            "route": spec["route"],
            "icon": spec["icon"],
            "slots": [
                {"key": s["key"], "label": s["label"], "note": s["note"],
                 "required": s.get("required", True)}
                for s in spec["slots"]
            ],
            "options": spec["options"],
            "ready": engine_installed(spec),
            "preview": bool(spec.get("preview")),
            "outputDir": spec["output_dir"],
        })
    return out


# ---------------------------------------------------------------- 引擎

def engine_installed(spec):
    """daily 走 app/main.py，不查引擎目录；其余模块要求 <engine>/main.py 存在。"""
    if spec["engine"] == "daily":
        return True
    return os.path.isfile(os.path.join(config.MODULE_ROOT, spec["engine"], "main.py"))


def output_dir(cfg, spec):
    """模块产物的绝对目录（daily 仍是 cfg['outdir'] 根目录，保持旧下载路径）。"""
    if not spec["output_dir"]:
        return cfg["outdir"]
    return os.path.join(cfg["outdir"], spec["output_dir"])


# ---------------------------------------------------------------- 槽位

def _workbooks(workdir):
    try:
        names = os.listdir(workdir)
    except (IOError, OSError):
        return []
    items = []
    for name in names:
        if name.startswith("~$"):
            continue
        if not name.lower().endswith((".xlsx", ".xlsm")):
            continue
        path = os.path.join(workdir, name)
        if not os.path.isfile(path):
            continue
        items.append(sources.file_info(path))
    return items


def _matches(item, slot):
    patterns = slot.get("patterns") or ()
    return any(re.search(p, item["name"], re.IGNORECASE) for p in patterns)


def _claimed(item):
    return any(re.search(p, item["name"], re.IGNORECASE) for p in _ALL_PATTERNS)


def resolve(key, workdir):
    """解析某模块的槽位状态。

    返回 {"slots", "candidates", "picked", "ready", "readyCount", "readyTotal"}。
    排序与 1.3.0 的 sources.list_candidates 一致：日期新 -> 修改时间新。
    """
    spec = MODULES[key]
    items = _workbooks(workdir)

    candidates, picked, slots = {}, {}, []
    for slot in spec["slots"]:
        if slot.get("patterns"):
            found = [x for x in items if _matches(x, slot)]
        else:
            found = [x for x in items if not _claimed(x)]
        found.sort(key=lambda x: (x["date"], x["mtime"]), reverse=True)
        candidates[slot["key"]] = found
        chosen = found[0]["path"] if found else ""
        picked[slot["key"]] = chosen
        slots.append({
            "key": slot["key"],
            "label": slot["label"],
            "note": slot["note"],
            "required": slot.get("required", True),
            "ready": bool(chosen),
            "file": chosen,
        })

    required = [s for s in slots if s["required"]]
    ready = bool(required) and all(s["ready"] for s in required)
    return {
        "slots": slots,
        "candidates": candidates,
        "picked": picked,
        "ready": ready,
        "readyCount": sum(1 for s in required if s["ready"]),
        "readyTotal": len(required),
    }


def usage(workdir):
    """列出工作目录里的工作簿，并标注每个文件会被哪些模块的哪个槽位用到。"""
    rows = []
    for item in _workbooks(workdir):
        used = []
        for key, spec in MODULES.items():
            for slot in spec["slots"]:
                if slot.get("patterns"):
                    hit = _matches(item, slot)
                else:
                    hit = not _claimed(item)
                if hit:
                    used.append({"module": key, "slot": slot["key"],
                                 "label": spec["label"]})
        row = dict(item)
        row["usedBy"] = used
        rows.append(row)
    rows.sort(key=lambda x: (x["date"], x["mtime"]), reverse=True)
    return rows


# ---------------------------------------------------------------- 参数

_MONTH_RE = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")
_DATE_RE = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


def validate_options(key, raw):
    """校验并清洗参数。返回 (cleaned, error)；error 为 None 表示通过。"""
    spec = MODULES[key]
    raw = raw if isinstance(raw, dict) else {}
    allowed = {o["key"]: o for o in spec["options"]}

    for name in raw:
        if name not in allowed:
            return None, "不支持的参数：%s" % name

    cleaned = {}
    for name, opt in allowed.items():
        value = raw.get(name, opt.get("default"))
        kind = opt["type"]
        if kind == "checkbox":
            cleaned[name] = bool(value)
        elif kind == "select":
            choices = {c[0] for c in opt.get("choices", [])}
            value = value if value in choices else opt.get("default")
            cleaned[name] = value
        elif kind == "number":
            if value in (None, ""):
                cleaned[name] = None
                continue
            try:
                cleaned[name] = int(value)
            except (TypeError, ValueError):
                return None, "%s 必须是数字" % opt["label"]
        elif kind == "month":
            if not value:
                cleaned[name] = ""
                continue
            text = str(value).strip()
            if not _MONTH_RE.match(text):
                return None, "%s 格式应为 YYYY-MM" % opt["label"]
            cleaned[name] = text
        elif kind == "date":
            if not value:
                cleaned[name] = ""
                continue
            text = str(value).strip()
            if not _DATE_RE.match(text):
                return None, "%s 格式应为 YYYY-MM-DD" % opt["label"]
            cleaned[name] = text
        else:
            cleaned[name] = "" if value is None else str(value).strip()
    return cleaned, None
