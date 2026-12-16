# -*- coding: utf-8 -*-
"""HTTP 协议层：路由分发、静态资源、安全头、错误兜底。

这一层只做“把字节搬进搬出”，不写业务判断；接口用例在 api.py。
"""
from __future__ import annotations

import logging
import os
import shutil
import sys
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
    # 强制 IE11 使用当前安装的最高文档模式，避免内网站点兼容性视图降级。
    "X-UA-Compatible": "IE=edge",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}

def _download_disposition(filename):
    """同时提供旧版浏览器可用的 ASCII 名和 RFC 5987 UTF-8 名。"""
    name = os.path.basename(filename or "download")
    stem, ext = os.path.splitext(name)
    ascii_stem = "".join(ch if ch.isascii() and (ch.isalnum() or ch in "-_. ") else "_"
                         for ch in stem).strip(" ._")
    ascii_ext = "".join(ch for ch in ext if ch.isascii() and (ch.isalnum() or ch == "."))
    fallback = (ascii_stem or "download") + ascii_ext
    fallback = fallback.replace("\\", "_").replace('"', "_")
    encoded = quote(name, safe="")
    return "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (fallback, encoded)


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

    # ---------------- 访问日志
    # 每条请求记一行（1.3.1 的加固口径）：客户端 IP + 方法 + 路径 + 状态码。
    # 只记 urlparse 后的 path，绝不带查询串 —— /api/download?name=… 里是业务文件名。
    # 正常请求 INFO、客户端错误 WARNING、服务端错误 ERROR；静态资源也照记，
    # 量不大（一次页面加载十来行），但要靠 compose 的 json-file 轮转兜底。
    def log_request(self, code="-", size="-"):
        path = urlparse(self.path).path or "/"
        status = str(code)
        if status[:1] == "5":
            level = logging.ERROR
        elif status[:1] == "4":
            level = logging.WARNING
        else:
            level = logging.INFO
        try:
            client = self.client_address[0]
        except (AttributeError, IndexError, TypeError):
            client = "-"
        log.log(level, "%s %s %s -> %s", client, self.command, path, code)

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.address_string(), fmt % args)

    # ---------------- 入口
    def do_GET(self):
        self._handle("GET")

    def do_HEAD(self):
        # HEAD 与 GET 使用相同路由和响应头，仅由发送层省略响应体。
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def _handle(self, method):
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        try:
            if method == "POST" and path == "/api/workbench/feedback":
                if self.headers.get_content_type() != "application/json":
                    self.close_connection = True
                    raise api.ApiError("跟进记录需要 JSON 格式", 415)
            body = self._read_body(path) if method == "POST" else b""
            if path.startswith("/api/"):
                try:
                    client = self.client_address[0]
                except (AttributeError, IndexError, TypeError):
                    client = ""
                response = api.dispatch(self.config, method, path, query, body, client=client)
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

    def _read_body(self, path):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = 0
        if length <= 0:
            return b""
        if path == "/api/workbench/feedback" and length > 16384:
            self.close_connection = True
            raise api.ApiError("跟进记录过长", 413)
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
        self._common_headers(response.cache, response.headers)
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
        self.send_header("Content-Disposition", _download_disposition(response.filename))
        self._common_headers("no-store")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(response.path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def _common_headers(self, cache, headers=None):
        # 看板页需要放宽 CSP / 允许同源 iframe，用 response.headers 覆盖默认安全头
        overrides = headers or {}
        for key, value in SECURITY_HEADERS.items():
            if key not in overrides:
                self.send_header(key, value)
        self.send_header("Cache-Control", cache or "no-store")

    # ---------------- 静态资源
    def _static(self, path):
        if path in ("/ui.html", "/index.htm"):
            return api.Response(302, b"", "text/plain; charset=utf-8",
                                headers={"Location": "/"})
        if path == "/favicon.ico":
            return api.Response(204, b"", "image/x-icon", cache="no-cache")
        if path in ("/kanban/board", "/kanban/board.html"):
            return self._kanban_board()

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

    def _kanban_board(self):
        """内嵌看板：优先发同步后的产物，没有产物时发随程序带的模板。

        看板是自带 xlsx.js + 内联脚本的单文件页，CSP 必须放宽到 inline/eval；
        X-Frame-Options 改成 SAMEORIGIN，平台页才能用 iframe 嵌它。
        """
        outdir = (self.config or {}).get("outdir")
        candidates = []
        if outdir:
            candidates.append(os.path.join(outdir, "kanban", config.KANBAN_BOARD_NAME))
        candidates.append(config.KANBAN_TEMPLATE)
        for full in candidates:
            if not full or not os.path.isfile(full):
                continue
            try:
                with open(full, "rb") as f:
                    body = f.read()
            except OSError:
                continue
            return api.Response(
                200, body, "text/html; charset=utf-8", cache="no-cache",
                headers={
                    "Content-Security-Policy": (
                        "default-src 'self' data: blob:; "
                        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; "
                        "style-src 'self' 'unsafe-inline'; "
                        "img-src 'self' data: blob:; connect-src 'self'; "
                        "frame-ancestors 'self'"
                    ),
                    "X-Frame-Options": "SAMEORIGIN",
                })
        return self._not_found()


class Server(ThreadingHTTPServer):
    """页面刷新 / 取消下载会让客户端提前断开，这不是服务端错误。

    socketserver 默认把这类异常打到 stderr（带整段 traceback），
    开了逐请求日志后会把有用的访问日志淹掉，所以在这里吞掉。
    """

    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
            log.debug("客户端提前断开：%s", client_address)
            return
        super().handle_error(request, client_address)


def create_server(host, port, cfg):
    """绑定一个端口；返回 Server（测试里 port=0 自动分配）。"""
    handler = type("BoundHandler", (Handler,), {"config": cfg})
    httpd = Server((host, int(port)), handler)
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
