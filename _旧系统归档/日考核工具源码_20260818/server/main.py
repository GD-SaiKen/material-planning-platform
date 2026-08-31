# -*- coding: utf-8 -*-
"""FastAPI 入口:静态托管前端 + 三个 API。"""
import os
import re
import warnings
from datetime import date, datetime, timedelta

warnings.filterwarnings("ignore", message="Workbook contains no default style")

import openpyxl
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config
from .kaohe import assemble_rows
from .writer import export_copy

WEB_DIR = os.path.join(config.BASE_DIR, "web")

app = FastAPI(title="日考核自动聚合工具")


class ExportBody(BaseModel):
    date: date
    rows: list | None = None


@app.get("/api/sources")
def api_sources():
    """三份源文件路径 + 最后修改时间 + 行数,供录入员确认数据新鲜度。"""
    s = config.resolve_sources()
    return {
        "dir": config.SOURCE_DIR,
        "master": _source_info(s["master"], "订单明细"),
        "mes": _source_info(s["mes"], "投产"),
        "tuyin": _source_info(s["tuyin"], "sheet1"),
    }


@app.get("/api/detect_date")
def api_detect_date():
    """从 inbox 最新中宇产能表文件名推断数据日期(文件名日期 − 1 天)。"""
    s = config.resolve_sources()
    if not s["master"]:
        return JSONResponse(status_code=400, content={"error": "inbox 里未找到中宇产能表"})
    fname = os.path.basename(s["master"])
    m = re.search(r"(\d{8})", fname)
    if not m:
        return JSONResponse(status_code=400, content={"error": f"文件名 {fname} 中未找到8位日期"})
    file_date = datetime.strptime(m.group(1), "%Y%m%d").date()
    data_date = file_date - timedelta(days=1)
    return {"date": data_date.isoformat(), "source_file": fname}


@app.get("/api/aggregate")
def api_aggregate(date: date):
    """聚合指定日期的 11 行日考核结果。"""
    try:
        rows = assemble_rows(date)
        return {"date": date.isoformat(), "rows": rows}
    except FileNotFoundError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/export")
def api_export(body: ExportBody):
    """生成填好的总表副本,返回路径 + 写入记录。"""
    try:
        rows = body.rows or assemble_rows(body.date)
        result = export_copy(body.date, rows)
        result["date"] = body.date.isoformat()
        return result
    except FileNotFoundError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


def _source_info(path, sheet):
    """文件路径、修改时间、该 sheet 数据行数。path 为 None 表示未找到。"""
    if not path:
        return {"path": None, "exists": False, "mtime": None, "rows": None}
    info = {"path": path, "exists": os.path.exists(path), "mtime": None, "rows": None}
    if not os.path.exists(path):
        return info
    info["mtime"] = datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
    try:
        read_only = path.endswith("MES.xlsx")
        wb = openpyxl.load_workbook(path, read_only=read_only, data_only=True)
        ws = wb[sheet]
        info["rows"] = ws.max_row
        wb.close()
    except Exception:
        pass
    return info


# 静态托管前端(挂载在最后,避免覆盖 /api/*)
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="static")
