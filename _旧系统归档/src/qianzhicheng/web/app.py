"""原型:前制程排产齐套跟踪 仅本地单机只读"""

import sys
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from src.qianzhicheng.sources.rikaohe_excel import 日考核解析器
from src.qianzhicheng.sources.dingdan_excel import 订单明细解析器
from src.qianzhicheng.sources.qlbg_excel import QLBG解析器
from src.qianzhicheng.sources.tuyin_excel import 齐套涂印解析器
from src.qianzhicheng.sources.mes_excel import MES解析器
from src.qianzhicheng.compute.reconcile import 比对
from src.qianzhicheng.compute.reply_parser import 解析回复
from src.qianzhicheng.compute.urgency import 剩余天数
from src.qianzhicheng.config.targets import load_targets
from src.qianzhicheng.domain.models import 日考核格子

DATA_DIR = Path(__file__).resolve().parent.parent.parent.parent
OBS_DATE = date.today()

app = FastAPI(title="前制程原型")
TPL_DIR = Path(__file__).parent / "templates"
jinja_env = Environment(loader=FileSystemLoader(str(TPL_DIR)))


def _render(name: str, ctx: dict) -> HTMLResponse:
    tpl = jinja_env.get_template(name)
    return HTMLResponse(tpl.render(**ctx))


def _load_all():
    ri = 日考核解析器(DATA_DIR / "中宇产能表20260730.xlsx")
    ri_res = ri.load()
    reconcile = 比对(ri_res.data)

    dd = 订单明细解析器(DATA_DIR / "中宇产能表20260730.xlsx")
    dd_res = dd.load()

    ql = QLBG解析器(DATA_DIR / "QLBG按人员RENA (57).xlsx")
    ql_res = ql.load()

    ty = 齐套涂印解析器(DATA_DIR / "齐套涂印V2 - 邮件.xlsx")
    ty_res = ty.load()

    mes = MES解析器(DATA_DIR / "MES.xlsx")
    mes_res = mes.load()

    ql_set = {g.工单号 for g in ql_res.data}
    dd_set = {rec.工单号 for rec in dd_res.data}

    return {
        "rikaohe_cells": ri_res.data,
        "reconcile": reconcile,
        "dingdan_records": dd_res.data,
        "qlbg_count": ql_res.row_count,
        "qlbg_plans": ql_res.extra.get("plan_codes", {}),
        "tuyin_data": ty_res.data,
        "tuyin_count": ty_res.row_count,
        "mes_count": mes_res.row_count,
        "ql_only": ql_set - dd_set,
        "dd_only": dd_set - ql_set,
        "liaisons": sorted({r.联络员 for r in dd_res.data}),
    }


_state = _load_all()


@app.on_event("startup")
def startup():
    global _state
    _state = _load_all()


@app.get("/", response_class=HTMLResponse)
def index_page(request: Request):
    cells: list[日考核格子] = _state["rikaohe_cells"]
    diff = _state["reconcile"]
    diff_map = {(d["部门"], d["日期"]): d for d in diff.diffs}

    weeks: dict[str, list[dict]] = {}
    for c in cells:
        if c.原始颜色RGB not in ("FFFFFF00", "FFFF0000", "FF00FF99"):
            continue
        key = (
            c.日期.isoformat()[:7]
            + "-W"
            + str(c.日期.isocalendar()[1]).zfill(2)
            if c.日期
            else "other"
        )
        weeks.setdefault(key, [])
        weeks[key].append(c)

    sorted_weeks = sorted(weeks.items())

    return _render(
        "rikaohe.html",
        {
            "request": request,
            "weeks": sorted_weeks,
            "total_colored": diff.total_colored,
            "match": diff.match,
            "mismatch": diff.mismatch,
            "diff_map": diff_map,
        },
    )


@app.get("/cuiliao", response_class=HTMLResponse)
def cuiliao_page(
    request: Request,
    liaisons: str = Query(default="", alias="联络员"),
):
    records = _state["dingdan_records"]

    items: list[dict] = []
    for rec in records:
        if rec.原文回复:
            status, commit_date, note = 解析回复(rec.原文回复, OBS_DATE)
        else:
            status = None
            commit_date = None
            note = None

        items.append(
            {
                "工单号": rec.工单号,
                "联络员": rec.联络员,
                "欠料信息A": rec.欠料信息A or "",
                "欠料信息B": rec.欠料信息B or "",
                "原文回复": rec.原文回复 or "",
                "状态": status.value if status else "未回复",
                "承诺交期": commit_date.isoformat() if commit_date else "",
                "解析备注": note or "",
            }
        )

    if liaisons:
        items = [
            i for i in items if i["联络员"] in liaisons.split(",")
        ]

    items.sort(key=lambda x: x["状态"] != "未回复")

    return _render(
        "cuiliao.html",
        {
            "request": request,
            "items": items,
            "all_liaisons": _state["liaisons"],
            "filter_liaisons": liaisons.split(",") if liaisons else [],
        },
    )


@app.get("/status", response_class=HTMLResponse)
def status_page(request: Request):
    return _render(
        "status.html",
        {
            "request": request,
            "qlbg_count": _state["qlbg_count"],
            "qlbg_plans": _state["qlbg_plans"],
            "tuyin_count": _state["tuyin_count"],
            "tuyin_rows": len(_state["tuyin_data"]),
            "mes_count": _state["mes_count"],
            "ql_only": sorted(_state["ql_only"]),
            "dd_only": sorted(_state["dd_only"]),
            "reconcile": _state["reconcile"],
        },
    )
