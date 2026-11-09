# -*- coding: utf-8 -*-
"""HTTP 协议层：路由分发、静态资源、安全头、错误兜底。

这一层只做“把字节搬进搬出”，不写业务判断；接口用例在 api.py。
"""
from __future__ import annotations

import logging
import os
import shutil
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import api, config
from .paths import safe_child

log = logging.getLogger("hlh.http")

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}

NOT_FOUND_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>页面不存在</title>
<style>body{margin:0;background:#FAF8F5;color:#2B2B28;font:15px/1.9 "Microsoft YaHei",sans-serif}
main{max-width:560px;margin:18vh auto;padding:0 24px}h1{font-weight:400;letter-spacing:.14em;font-size:22px}
p{color:#68665E}a{color:#5C6B4D}</style></head>
<body><main><h1>页面不存在</h1><p>地址可能已经变更，或者静态文件没有随程序一起打包。</p>
<p><a href="/">回到首页</a></p></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "CapacityUI/" + config.VERSION
    protocol_version = "HTTP/1.1"
    config = None  # 由 create_server 注入

    # ---------------- 日志：正常请求不刷屏，错误才打到黑窗口
    def log_request(self, code="-", size="-"):
        level = logging.INFO if str(code)[:1] in ("4", "5") else logging.DEBUG
        log.log(level, "%s %s -> %s", self.command, self.path, code)

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.address_string(), fmt % args)

    # ---------------- 入口
    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def _handle(self, method):
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        try:
            body = self._read_body() if method == "POST" else b""
            if path.startswith("/api/"):
                response = api.dispatch(self.config, method, path, query, body)
            else:
                response = self._static(path)
        except api.ApiError as exc:
            response = api.Response.json({"ok": False, "error": exc.message}, exc.status)
        except Exception as exc:  # 兜底：任何未预期异常都不能让服务线程默默死掉
            log.exception("处理请求失败：%s", self.path)
            response = api.Response.json({"ok": False, "error": "服务内部错误：%s" % exc}, 500)

        try:
            self._send(response)
        except (BrokenPipeError, ConnectionResetError):
            # 用户提前关页面/取消下载，不是错误
            pass

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        if length <= 0:
            return b""
        if length > config.MAX_UPLOAD_BYTES:
            raise api.ApiError(
                "文件超过 %d MB 上限" % (config.MAX_UPLOAD_BYTES // 1024 // 1024), 413
            )
        chunks = []
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(1024 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    # ---------------- 响应
    def _send(self, response):
        if isinstance(response, api.FileResponse):
            return self._send_file(response)

        self.send_response(response.status)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(len(response.body)))
        self._common_headers(response.cache)
        for key, value in (response.headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD" and response.body:
            self.wfile.write(response.body)

    def _send_file(self, response):
        try:
            size = os.path.getsize(response.path)
        except OSError:
            self._send(api.Response.json({"ok": False, "error": "文件不存在"}, 404))
            return

        self.send_response(200)
        self.send_header("Content-Type", response.content_type)
        self.send_header("Content-Length", str(size))
        self.send_header(
            "Content-Disposition",
            "attachment; filename*=UTF-8''" + quote(response.filename),
        )
        self._common_headers("no-store")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(response.path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def _common_headers(self, cache):
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        self.send_header("Cache-Control", cache or "no-store")

    # ---------------- 静态资源
    def _static(self, path):
        if path in ("/ui.html", "/index.htm"):
            return api.Response(302, b"", "text/plain; charset=utf-8",
                                headers={"Location": "/"})
        if path == "/favicon.ico":
            return api.Response(204, b"", "image/x-icon", cache="no-cache")

        rel = "index.html" if path in ("/", "") else unquote(path).lstrip("/").replace("\\", "/")
        full = safe_child(config.WEB_DIR, rel)
        if not full or not os.path.isfile(full):
            return self._not_found()

        ext = os.path.splitext(full)[1].lower()
        content_type = STATIC_TYPES.get(ext)
        if not content_type:
            return self._not_found()

        try:
            with open(full, "rb") as f:
                body = f.read()
        except OSError as exc:
            log.warning("读取静态文件失败：%s (%s)", full, exc)
            return self._not_found()

        return api.Response(200, body, content_type, cache="no-cache")

    def _not_found(self):
        return api.Response(404, NOT_FOUND_HTML.encode("utf-8"),
                            "text/html; charset=utf-8", cache="no-store")


def create_server(host, port, cfg):
    """绑定一个端口；返回 ThreadingHTTPServer（测试里 port=0 自动分配）。"""
    handler = type("BoundHandler", (Handler,), {"config": cfg})
    httpd = ThreadingHTTPServer((host, int(port)), handler)
    httpd.daemon_threads = True
    return httpd


def bind(host, cfg, prefer=None, tries=None):
    """从 prefer 起顺序尝试，占用则顺延（显式指定端口时只试一次）。"""
    prefer = prefer or config.PORT_BASE
    tries = tries or config.PORT_TRIES
    last_error = None
    for offset in range(tries):
        try:
            return create_server(host, prefer + offset, cfg)
        except OSError as exc:
            last_error = exc
    raise last_error or OSError("没有可用端口")


def serve(host="127.0.0.1", port=None, open_browser=True):
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    cfg = config.load_config()
    config.ensure_dirs(cfg)

    explicit_port = bool(port)
    httpd = bind(host, cfg, prefer=port or config.PORT_BASE,
                 tries=1 if explicit_port else config.PORT_TRIES)
    actual_port = httpd.server_address[1]

    local_host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
    url = "http://%s:%d/" % (local_host, actual_port)

    log.info("%s v%s 已启动", config.APP_NAME, config.VERSION)
    log.info("监听地址：%s:%d", host, actual_port)
    log.info("本机访问：%s", url)
    if host == "0.0.0.0":
        log.info("内网访问：http://<本机IP>:%d/ （无登录，仅限可信内网）", actual_port)
    log.info("工作目录：%s", cfg["workdir"])
    log.info("输出目录：%s", cfg["outdir"])
    log.info("关闭此窗口即停止服务。")

    if open_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
