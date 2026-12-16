# -*- coding: utf-8 -*-
"""HTTP 接口用例层。

约定：
  · 接口函数签名统一为 (cfg, query, body) -> Response / FileResponse；
  · 参数错误抛 ApiError，由 http.py 统一转成 {ok:false,error}；
  · 这里不直接写 socket，方便用单元测试覆盖；
  · 所有文件访问都限制在工作目录 / 输出目录内（见 paths.within）。

2.0 兼容策略：
  · 缺 module 或 module=daily 时，state/scan/run/download 全部走 1.3.0 老路径与老响应；
  · 其余模块走注册表 + 子进程引擎 + 统一视图。
"""
from __future__ import annotations

import hashlib
import json
import os

from . import (adapters, config, modules, module_views, runner, runlock,
               runs, sources, workbench)
from .paths import within

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ApiError(Exception):
    """带 HTTP 状态码的接口错误。"""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


class Response(object):
    def __init__(self, status=200, body=b"", content_type="application/json; charset=utf-8",
                 cache="no-store", headers=None):
        self.status = status
        self.body = body
        self.content_type = content_type
        self.cache = cache
        self.headers = headers or {}

    @classmethod
    def json(cls, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        return cls(status=status, body=body, content_type="application/json; charset=utf-8")


class FileResponse(object):
    def __init__(self, path, filename=None, content_type=XLSX_MIME):
        self.status = 200
        self.path = path
        self.filename = filename or os.path.basename(path)
        self.content_type = content_type


def _safe_filename(name):
    """上传文件名消毒：只留 basename，去掉 Windows 非法字符与扩展名黑名单。"""
    name = os.path.basename(str(name or "").replace("\\", "/"))
    for ch in '<>:"|?*':
        name = name.replace(ch, "")
    name = "".join(ch for ch in name if ord(ch) >= 32).strip()
    if not name.lower().endswith(config.ALLOWED_EXT):
        return ""
    if len(name) <= 5:  # 只有 ".xlsx" / ".xlsm"
        return ""
    return name


def _module_or_400(key):
    spec = modules.get(key)
    if spec is None:
        raise ApiError("未知模块：%s" % key, 400)
    return spec


# ------------------------------------------------------------------ 状态


def _state(cfg):
    """1.3.0 的 daily 状态（响应结构不变）。"""
    data = sources.scan(cfg["workdir"])
    return {
        "ok": True,
        "dir": data["dir"],
        "outdir": cfg["outdir"],
        "candidates": data["candidates"],
        "picked": data["picked"],
        "slots": data["slots"],
        "masterDate": data["masterDate"],
        "outputName": data["outputName"],
        "readyCount": data["readyCount"],
        "readyTotal": data["readyTotal"],
    }


def _module_state(cfg, key):
    spec = _module_or_400(key)
    data = modules.resolve(key, cfg["workdir"])
    return {
        "ok": True,
        "module": key,
        "label": spec["label"],
        "group": spec["group"],
        "route": spec["route"],
        "dir": cfg["workdir"],
        "outdir": modules.output_dir(cfg, spec),
        "slots": data["slots"],
        "candidates": data["candidates"],
        "picked": data["picked"],
        "ready": data["ready"],
        "readyCount": data["readyCount"],
        "readyTotal": data["readyTotal"],
        "engineReady": modules.engine_installed(spec),
        "preview": bool(spec.get("preview")),
        "options": spec["options"],
    }


def _log_run(module, view, elapsed, files):
    """写一条运行记录。记录不是关键路径：任何异常都吞掉，不能把成功响应变成 500。"""
    outputs = [o["name"] for o in view.get("outputs") or []]
    if not outputs:
        name = (view.get("meta") or {}).get("outputName")
        if name:
            outputs = [name]
    try:
        runs.append(runs.make_entry(
            module=module, ok=view.get("ok"), elapsed=elapsed,
            files=[value for value in files.values() if value],
            outputs=outputs,
            error=view.get("error", ""), warnings=view.get("warnings", [])))
    except Exception:  # noqa: BLE001 - 记录失败不影响业务
        pass


# ------------------------------------------------------------------ GET


def health(cfg, query, body):
    # 容器里是 Linux：没有 Excel COM，也不能“打开文件夹”。
    return Response.json({
        "ok": True,
        "name": config.APP_NAME,
        "version": config.VERSION,
        "platform": os.name,
        "canOpenFolder": os.name == "nt",
        "canRecalcExcel": os.name == "nt",
    })


def modules_index(cfg, query, body):
    return Response.json({
        "ok": True,
        "name": config.APP_NAME,
        "version": config.VERSION,
        "modules": modules.public_list(),
    })


def state(cfg, query, body):
    key = (query.get("module") or "daily").strip()
    if key == "daily":
        return Response.json(_state(cfg))
    return Response.json(_module_state(cfg, key))


def scan(cfg, query, body):
    folder = (query.get("dir") or cfg["workdir"] or "").strip()
    folder = os.path.abspath(os.path.expanduser(folder))
    if not os.path.isdir(folder):
        raise ApiError("目录不存在：%s" % folder)
    cfg["workdir"] = folder
    config.save_config(cfg)
    key = (query.get("module") or "daily").strip()
    if key == "daily":
        return Response.json(_state(cfg))
    return Response.json(_module_state(cfg, key))


def checkmes(cfg, query, body):
    path = os.path.abspath((query.get("path") or "").strip())
    if not path or not within(cfg["workdir"], path):
        raise ApiError("文件不在工作目录内", 403)
    return Response.json({"ok": True, "isMes": sources.is_mes_file(path)})


def sources_index(cfg, query, body):
    return Response.json({
        "ok": True,
        "dir": cfg["workdir"],
        "outdir": cfg["outdir"],
        "files": modules.usage(cfg["workdir"]),
        "modules": modules.public_list(),
    })


def download(cfg, query, body):
    raw = (query.get("name") or query.get("path") or "").strip()
    if not raw:
        raise ApiError("缺少文件名")
    key = (query.get("module") or "daily").strip()
    spec = _module_or_400(key)

    base = modules.output_dir(cfg, spec)
    path = raw if os.path.isabs(raw) else os.path.join(base, raw)
    path = os.path.abspath(path)
    if not within(base, path):
        raise ApiError("只能下载该模块输出目录里的文件", 403)
    if not os.path.isfile(path):
        raise ApiError("文件不存在：%s" % os.path.basename(path), 404)
    # 看板产物是单文件 HTML，其余模块仍只允许下载 Excel
    if key == "kanban" and path.lower().endswith(".html"):
        return FileResponse(path, content_type="text/html; charset=utf-8")
    if not path.lower().endswith(config.ALLOWED_EXT):
        raise ApiError("只允许下载 Excel 文件", 403)
    return FileResponse(path)


def open_folder(cfg, query, body):
    key = (query.get("module") or "daily").strip()
    spec = _module_or_400(key)
    base = modules.output_dir(cfg, spec)

    raw = (query.get("path") or "").strip()
    if raw:
        path = os.path.abspath(raw)
    else:
        name = (query.get("name") or "").strip()
        if not name:
            raise ApiError("缺少文件名")
        path = os.path.abspath(os.path.join(base, name))

    if not within(base, path):
        raise ApiError("只能打开该模块输出目录", 403)
    if not os.path.isfile(path):
        raise ApiError("文件不存在", 404)
    if os.name != "nt":
        raise ApiError("当前系统不支持自动打开文件夹", 501)
    try:
        os.startfile(os.path.dirname(path))  # noqa: S606 - 本机工具，路径已限制在输出目录
    except OSError as exc:
        raise ApiError("打开文件夹失败：%s" % exc)
    return Response.json({"ok": True})


def runs_index(cfg, query, body):
    key = (query.get("module") or "").strip() or None
    try:
        limit = int(query.get("limit") or 50)
    except (TypeError, ValueError):
        limit = 50
    return Response.json({
        "ok": True,
        "runs": runs.read(module=key, limit=max(1, min(limit, 500))),
    })


# ------------------------------------------------------------------ POST


def uploads_index(cfg, query, body):
    try:
        limit = int(query.get("limit") or 100)
    except (TypeError, ValueError):
        limit = 100
    return Response.json({
        "ok": True,
        "uploads": runs.read_uploads(limit=max(1, min(limit, 500))),
    })


def upload(cfg, query, body, client=""):
    name = _safe_filename(query.get("name"))
    if not name:
        raise ApiError("只接受 .xlsx / .xlsm 文件")
    key = (query.get("module") or "").strip()
    if key:
        _module_or_400(key)
    if not body:
        raise ApiError("文件为空")

    target_dir = os.path.abspath(os.path.expanduser(query.get("dir") or cfg["workdir"]))
    if not os.path.isdir(target_dir):
        raise ApiError("目录不存在：%s" % target_dir)

    target = os.path.join(target_dir, name)
    tmp = target + ".uploading"
    try:
        with open(tmp, "wb") as f:
            f.write(body)
        os.replace(tmp, target)
    except OSError as exc:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise ApiError("保存失败：%s（文件可能正被 Excel 打开，请关闭后重试）" % exc)

    digest = hashlib.sha256(body).hexdigest()
    try:
        runs.append_upload(name, len(body), digest, target_dir, client=client, module=key)
    except (IOError, OSError):
        # 审计失败不阻断上传
        pass

    return Response.json({"ok": True, "path": target, "name": name, "size": len(body),
                          "sha256": digest})


def _run_daily(cfg, payload):
    files = payload.get("files") or {}
    options = payload.get("options") or {}
    if not isinstance(files, dict) or not isinstance(options, dict):
        raise ApiError("请求格式错误：files / options 必须是对象")
    if options.get("master"):
        files["master"] = options["master"]

    if os.name != "nt":
        options = dict(options)
        options["recalc"] = False

    try:
        with runlock.hold(cfg):
            engine_payload, log_text, elapsed = runner.run(cfg, files, options)
            view = adapters.build_view(engine_payload, elapsed, log_text)
            if not view["ok"]:
                view["error"] = view["error"] or view["reason"] or "生成失败"
            _log_run("daily", view, elapsed, files)
    except runlock.Busy as exc:
        raise ApiError(str(exc), 409)
    return Response.json(view)


def _run_module(cfg, key, payload, preview):
    spec = _module_or_400(key)
    if not modules.engine_installed(spec):
        raise ApiError("该模块引擎尚未安装，暂时不能运行", 501)
    if preview and not spec.get("preview"):
        raise ApiError("该模块暂不支持试算，请直接正式运行", 501)

    files = payload.get("files") or {}
    if not isinstance(files, dict):
        raise ApiError("请求格式错误：files 必须是对象")
    options, error = modules.validate_options(key, payload.get("options"))
    if error:
        raise ApiError(error, 400)

    try:
        with runlock.hold(cfg):
            result, log_text, elapsed = runner.run_module(
                cfg, spec, files, options, preview=preview)
            view = module_views.build(key, result, elapsed, log_text)
            view["title"] = view.get("title") or spec["label"]
            if not preview:
                _log_run(key, view, elapsed, files)
    except runlock.Busy as exc:
        raise ApiError(str(exc), 409)
    return Response.json(view)


def run(cfg, query, body):
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        raise ApiError("请求格式错误：需要 JSON")
    if not isinstance(payload, dict):
        raise ApiError("请求格式错误：需要一个对象")

    key = (payload.get("module") or "daily").strip()
    if key == "daily":
        return _run_daily(cfg, payload)
    return _run_module(cfg, key, payload, preview=False)


def preview(cfg, query, body):
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        raise ApiError("请求格式错误：需要 JSON")
    if not isinstance(payload, dict):
        raise ApiError("请求格式错误：需要一个对象")
    key = (payload.get("module") or "").strip()
    if not key or key == "daily":
        raise ApiError("daily 模块没有试算模式", 501)
    return _run_module(cfg, key, payload, preview=True)


def workbench_state(cfg, query, body):
    if "order" in query:
        return Response.json({"ok": True, "history": workbench.history(query["order"])})
    return Response.json(dict(ok=True, **workbench.snapshot(cfg)))


def workbench_feedback(cfg, query, body):
    if len(body) > 16384:
        raise ApiError("跟进记录过长", 413)
    try:
        workbench.append(cfg, json.loads(body.decode("utf-8")))
    except ValueError as exc:
        raise ApiError(str(exc))
    return Response.json({"ok": True})


ROUTES = {
    ("GET", "/api/workbench"): workbench_state,
    ("POST", "/api/workbench/feedback"): workbench_feedback,
    ("GET", "/api/health"): health,
    ("GET", "/api/modules"): modules_index,
    ("GET", "/api/state"): state,
    ("GET", "/api/scan"): scan,
    ("GET", "/api/checkmes"): checkmes,
    ("GET", "/api/sources"): sources_index,
    ("GET", "/api/download"): download,
    ("GET", "/api/open"): open_folder,
    ("GET", "/api/runs"): runs_index,
    ("GET", "/api/uploads"): uploads_index,
    ("POST", "/api/upload"): upload,
    ("POST", "/api/run"): run,
    ("POST", "/api/preview"): preview,
}


def dispatch(cfg, method, path, query, body, client=""):
    handler = ROUTES.get((method, path))
    if handler is None:
        raise ApiError("未找到接口：%s" % path, 404)
    if handler is upload:
        return handler(cfg, query, body, client)
    return handler(cfg, query, body)
