# -*- coding: utf-8 -*-
"""每日产能更新HLH —— 网页版入口。

用法：
  python app/main.py                      本机启动，并自动打开浏览器
  python app/main.py --no-browser         本机启动，不弹浏览器（服务器/开发用）
  python app/main.py --host 0.0.0.0 --port 8082 --no-browser
                                          内网访问（无登录，仅限可信内网）
  python app/main.py --cli ...            命令行生成（透传给 build_capacity）
  python app/main.py -v                   版本

入口只做分发，不含业务逻辑；HTTP 在 server/http.py，接口在 server/api.py，
计算引擎仍是 build_capacity.py（可完全脱离界面单独跑）。
"""
from __future__ import annotations

import os
import sys

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from server import config  # noqa: E402  (需要先把 app/ 放进 sys.path)

USAGE = """每日产能更新 HLH · 网页版

用法：
  python app/main.py                          本机启动，自动打开浏览器
  python app/main.py --no-browser             本机启动，不弹浏览器
  python app/main.py --host 0.0.0.0 --port 8082 --no-browser
                                              内网访问（无登录，仅限可信内网）
  python app/main.py --cli ...                命令行生成（透传给引擎）
  python app/main.py -v                       打印版本
"""


def _parse_port(text):
    try:
        port = int(str(text).strip())
    except (TypeError, ValueError):
        raise ValueError("端口必须是数字：%s" % text)
    if port < 1 or port > 65535:
        raise ValueError("端口必须在 1–65535 之间：%s" % text)
    return port


def parse_options(argv):
    """解析网页版启动参数。返回 (host, port, no_browser)。"""
    host = "127.0.0.1"
    port = config.PORT_BASE
    no_browser = False

    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--no-browser":
            no_browser = True
        elif arg in ("--host", "--port"):
            if index + 1 >= len(argv):
                raise ValueError("%s 后面需要一个值" % arg)
            value = argv[index + 1]
            index += 1
            if arg == "--host":
                host = value
            else:
                port = _parse_port(value)
        elif arg.startswith("--host="):
            host = arg.split("=", 1)[1]
        elif arg.startswith("--port="):
            port = _parse_port(arg.split("=", 1)[1])
        else:
            raise ValueError("未知参数：%s" % arg)
        index += 1

    if not host:
        raise ValueError("--host 不能为空")
    return host, port, no_browser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    if argv and argv[0] == "--cli":
        import build_capacity

        sys.argv = [sys.argv[0]] + argv[1:]
        return build_capacity.main()

    if argv and argv[0] in ("-v", "--version"):
        print("%s %s" % (config.APP_NAME, config.VERSION))
        return 0

    if argv and argv[0] in ("-h", "--help"):
        print(USAGE)
        return 0

    try:
        host, port, no_browser = parse_options(argv)
    except ValueError as exc:
        print("参数错误：%s" % exc)
        print(USAGE)
        return 2

    from server import http as http_server

    try:
        http_server.serve(host=host, port=port, open_browser=not no_browser)
    except OSError as exc:
        print("启动失败：%s" % exc)
        print("请检查端口 %d 是否被占用，或换一个 --port。" % port)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
