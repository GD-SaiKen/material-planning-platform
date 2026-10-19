# -*- coding: utf-8 -*-
"""FastAPI 入口:静态托管前端 + API(源盘点/日期推断/聚合/导出/上传)。"""
import os
import shutil
import tempfile
import warnings
import zipfile
from datetime import date, datetime
from pathlib import Path

warnings.filterwarnings("ignore", message="Workbook contains no default style")

import openpyxl
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from . import config
from .export_guard import (
    WORKBOOK_IO_LOCK,
    ExportConflict,
    IncompleteExport,
    promote_output_atomic,
    promotion_destination,
    validate_export_date,
    validate_promotion_paths,
    validate_rows,
    validate_write_result,
)
from .kaohe import assemble_rows
from .writer import export_copy

WEB_DIR = os.path.join(config.BASE_DIR, "web")

app = FastAPI(title="日考核自动聚合工具")

# MES 文件 dimension 常为 A1:A1,行数用迭代计数(上界远大于实际 ~39509 行)
_MAX_ROWS = 5_000_000


@app.get("/api/health")
def api_health():
    return {"ok": True}


class ExportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: date
    targets: dict[str, int] | None = None


@app.get("/api/sources")
def api_sources():
    """四份源文件路径 + 最后修改时间 + 行数,供录入员确认数据新鲜度。"""
    s = config.resolve_sources()
    return {
        "dir": config.SOURCE_DIR,
        "master": _source_info(s["master"], "订单明细"),
        "mes": _source_info(s["mes"], _mes_sheet(s["mes"])),
        "mes_detect": "按内容识别(首行含 生产日期/工作中心/当班完工)",
        "tuyin": _source_info(s["tuyin"], "sheet1"),
        "qlbg": _source_info(s["qlbg"], "sheet2"),
        "overlay": config.USE_QLBG_OVERLAY,
    }


@app.get("/api/detect_date")
def api_detect_date():
    """从 inbox 最新中宇产能表文件名推断目标日期(文件名日期,8/18 起不再 −1)。"""
    d = config.filename_date()
    if d is None:
        return JSONResponse(status_code=400, content={"error": "inbox 里未找到中宇产能表或文件名无8位日期"})
    s = config.resolve_sources()
    return {"date": d.isoformat(), "source_file": os.path.basename(s["master"]) if s["master"] else None}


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


@app.get("/api/export/download")
def api_download(name: str):
    base = os.path.basename(name)
    if base != name or not base.lower().endswith(".xlsx"):
        return JSONResponse(status_code=400, content={"error": "非法文件名"})
    path = os.path.join(config.OUT_DIR, base)
    if not os.path.isfile(path):
        return JSONResponse(status_code=404, content={"error": "文件不存在"})
    return FileResponse(
        path, filename=base,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.post("/api/export")
def api_export(body: ExportBody):
    """服务端重新聚合后生成副本，校验通过才原子提升为下一日主表。"""
    output_path = None
    try:
        with WORKBOOK_IO_LOCK:
            sources = config.require_sources()
            master = sources["master"]
            validate_export_date(body.date, master)
            destination = promotion_destination(config.SOURCE_DIR, body.date)
            validate_promotion_paths(master, destination)

            rows = assemble_rows(body.date, sources)
            validate_rows(rows)
            result = export_copy(body.date, rows, sources=sources, targets=body.targets)
            output_path = result["path"]
            validate_write_result(result)
            promoted = promote_output_atomic(output_path, destination)

        result["date"] = body.date.isoformat()
        result["promoted_path"] = str(promoted)
        result["download_url"] = "/api/export/download?name=" + os.path.basename(output_path)
        return result
    except ExportConflict as exc:
        if output_path and os.path.isfile(output_path):
            os.remove(output_path)
        return JSONResponse(status_code=409, content={"error": str(exc)})
    except IncompleteExport as exc:
        if output_path and os.path.isfile(output_path):
            os.remove(output_path)
        return JSONResponse(status_code=422, content={"error": str(exc)})
    except FileNotFoundError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    except Exception as exc:
        if output_path and os.path.isfile(output_path):
            os.remove(output_path)
        return JSONResponse(status_code=500, content={"error": str(exc)})


@app.post("/api/upload")
async def api_upload(files: list[UploadFile] = File(...)):
    """接收多文件上传。整批校验通过后才原子替换；任一文件失败则不替换任何文件。"""
    saved, overwritten, rejected, errors = [], [], [], []
    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    staged = []
    try:
        for upload in files:
            name = os.path.basename(upload.filename or "")
            if not name.lower().endswith(".xlsx"):
                rejected.append(name)
                continue
            content = await upload.read()
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{name}.", suffix=".upload", dir=config.UPLOAD_DIR
            )
            os.close(fd)
            temp_path = Path(temp_name)
            temp_path.write_bytes(content)
            if not zipfile.is_zipfile(temp_path):
                errors.append({"name": name, "error": "不是有效的 xlsx 文件"})
            staged.append((name, Path(config.UPLOAD_DIR) / name, temp_path))

        if rejected or errors:
            return {"saved": [], "overwritten": [], "rejected": rejected, "errors": errors}

        with WORKBOOK_IO_LOCK:
            backups = []
            installed = []
            try:
                for name, dest, temp_path in staged:
                    existed = dest.exists()
                    if existed:
                        fd, backup_name = tempfile.mkstemp(
                            prefix=f".{name}.", suffix=".backup", dir=config.UPLOAD_DIR
                        )
                        os.close(fd)
                        backup = Path(backup_name)
                        shutil.copy2(dest, backup)
                        backups.append((dest, backup))
                    os.replace(temp_path, dest)
                    installed.append(dest)
                    (overwritten if existed else saved).append(name)
            except OSError:
                for dest in installed:
                    dest.unlink(missing_ok=True)
                for dest, backup in backups:
                    os.replace(backup, dest)
                raise
            finally:
                for _dest, backup in backups:
                    backup.unlink(missing_ok=True)
    except OSError as exc:
        saved.clear()
        overwritten.clear()
        errors.append({"name": "上传批次", "error": str(exc)})
    finally:
        for _name, _dest, temp_path in staged:
            temp_path.unlink(missing_ok=True)
    return {"saved": saved, "overwritten": overwritten, "rejected": rejected, "errors": errors}


def _mes_sheet(path):
    """返回 MES 里含「当班完工」列的 sheet 名(兼容 Sheet0/投产)。找不到返回 None。"""
    if not path:
        return None
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for name in wb.sheetnames:
            ws = wb[name]
            for row in ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=18, values_only=True):
                hdr = [str(v).strip() if v is not None else "" for v in row]
                if "当班完工" in hdr:
                    wb.close()
                    return name
        wb.close()
    except Exception:
        pass
    return None


def _source_info(path, sheet):
    """文件路径、修改时间、该 sheet 数据行数(迭代计数,兼容 MES 破损 dimension)。

    path 为 None 表示未找到;sheet 为 None 时取首 sheet。
    """
    if not path:
        return {"path": None, "exists": False, "mtime": None, "rows": None}
    info = {"path": path, "exists": os.path.exists(path), "mtime": None, "rows": None}
    if not os.path.exists(path):
        return info
    info["mtime"] = datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
            info["rows"] = sum(1 for _ in ws.iter_rows(min_row=1, max_row=_MAX_ROWS, values_only=True))
        finally:
            wb.close()
    except Exception:
        pass
    return info


# 静态托管前端(挂载在最后,避免覆盖 /api/*)
app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="static")
