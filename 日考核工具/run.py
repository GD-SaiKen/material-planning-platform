# -*- coding: utf-8 -*-
"""PyInstaller 打包入口:启动后端服务并自动打开浏览器。

双击生成的 exe 即等价于运行 启动.bat:起服务 -> 打开 http://127.0.0.1:8760。
传 app 对象(而非 "server.main:app" 字符串),确保 PyInstaller 能静态分析到依赖。
"""
import threading
import webbrowser

import uvicorn

from server.main import app


def _open_browser():
    webbrowser.open("http://127.0.0.1:8760")


if __name__ == "__main__":
    threading.Timer(1.5, _open_browser).start()
    uvicorn.run(app, host="127.0.0.1", port=8760, log_level="info")
