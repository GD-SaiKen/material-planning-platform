# -*- coding: utf-8 -*-
"""本地服务层。

分层约定（单向依赖，不允许反向 import）：

    main.py            入口：--cli 透传给计算引擎，否则启动本机服务
    server/http.py     HTTP 协议、路由分发、静态资源、错误兜底
    server/api.py      接口用例：参数校验、调用下层、组装响应
    server/adapters.py 引擎返回的中文 JSON -> 前端视图模型（唯一的字段翻译层）
    server/runner.py   以子进程调用 build_capacity.py，负责编码与超时
    server/sources.py  工作目录扫描、源文件识别、产物命名
    server/config.py   路径、版本、常量、config.json 读写

    build_capacity.py  纯计算引擎：只认识命令行与 Excel，不认识 HTTP。

这样拆分的收益：引擎可单独跑；接口可脱离浏览器测试；前端只依赖视图模型，
引擎改字段时只需要改 adapters.py 一处。
"""
