"""FastAPI 接口: 扫描 / 预览 / 生成。"""

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, HTMLResponse

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from src.qianzhicheng.pipeline.run import run as run_pipeline
from src.qianzhicheng.sources.detect import detect as detect_files, FileRole

app = FastAPI(title="中宇产能表生成器")

INBOX = Path(__file__).parent.parent.parent.parent / "inbox"
OUTBOX = Path(__file__).parent.parent.parent.parent / "outbox"
ARCHIVE = Path(__file__).parent.parent.parent.parent / "archive"

for d in [INBOX, OUTBOX, ARCHIVE]:
    d.mkdir(parents=True, exist_ok=True)

STATIC = Path(__file__).parent / "static"


@app.get("/", response_class=HTMLResponse)
async def index():
    """首页, 强制不缓存确保每次加载最新版本。"""
    content = (STATIC / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        content=content,
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/scan")
def api_scan():
    """扫描 inbox 并报告识别结果。"""
    files = sorted(
        [f for f in INBOX.iterdir() if f.is_file() and not f.name.startswith(("~", "."))],
        key=lambda f: f.name,
    )
    if not files:
        return {"ok": False, "error": "inbox 目录为空"}

    try:
        detected = detect_files(files)
    except FileNotFoundError as e:
        return {"ok": False, "error": str(e)}

    # 从 MES 推断目标日期
    inferred = None
    for d in detected:
        if d.role == FileRole.MES:
            from src.qianzhicheng.pipeline.run import infer_mes_latest_date
            dt = infer_mes_latest_date(d.path)
            if dt:
                inferred = dt.isoformat()
            break

    return {
        "ok": True,
        "inferred_target_date": inferred,
        "files": [
            {
                "name": d.path.name,
                "role": d.role.name,
                "label": d.label,
                "size": d.path.stat().st_size,
            }
            for d in detected
        ],
        "missing": _check_missing(detected),
    }


@app.post("/api/preview")
def api_preview(target: str = Query(default=None)):
    """预览: 计算但不写入,返回将要发生的变更。target 缺省时从 inbox 推断。"""
    td = datetime.strptime(target, "%Y-%m-%d").date() if target else None

    from src.qianzhicheng.pipeline.run import preview
    result = preview(INBOX, td)
    result.pop("output_path", None)
    result.pop("写入详情", None)
    return result


@app.post("/api/generate")
def api_generate(target: str = Query(default=None)):
    """生成: 扫描→计算→写入→自检,返回完整报告。target 缺省时从 inbox 推断。"""
    td = datetime.strptime(target, "%Y-%m-%d").date() if target else None

    result = run_pipeline(INBOX, OUTBOX, ARCHIVE, td)
    return result


@app.get("/api/report/{filename}")
def api_report(filename: str):
    """获取已生成的变更报告或产出文件。"""
    filepath = OUTBOX / filename
    if not filepath.exists():
        return {"ok": False, "error": "文件不存在"}
    if filename.endswith(".xlsx"):
        return FileResponse(str(filepath), filename=filename)
    return FileResponse(str(filepath))


@app.get("/api/reports")
def api_reports():
    """列出已产出的文件。"""
    items = []
    for f in sorted(OUTBOX.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if f.is_file():
            items.append({
                "name": f.name,
                "size": f.stat().st_size,
                "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
            })
    return {"ok": True, "files": items}


def _check_missing(detected) -> list[str]:
    roles = {d.role for d in detected}
    missing = []
    for role, label in [
        (FileRole.MASTER, "基准总表(中宇产能表)"),
        (FileRole.QLBG, "QLBG按人员RENA"),
        (FileRole.MES, "MES投产导出"),
    ]:
        if role not in roles:
            missing.append(label)
    return missing
