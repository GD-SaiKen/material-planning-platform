# -*- coding: utf-8 -*-
"""路径、版本、常量与 config.json 的读写。

网页版目录约定（源码直接运行，不做打包）：

    源码/
      app/            代码
      data/inbox/     源表
      data/output/    产物
      data/config.json 记住上次选的工作目录
      启动.bat        双击启动服务

兼容约束：Python 3.8+，只用标准库。
"""
from __future__ import annotations

import json
import os

APP_NAME = "物控计划平台"
VERSION = "2.1.2"

# 一次上传允许的最大体积（MES 导出约 24 MB，留足余量）
MAX_UPLOAD_BYTES = 512 * 1024 * 1024
ALLOWED_EXT = (".xlsx", ".xlsm")
RUN_TIMEOUT = 1800  # 秒；生成 + Excel 重算在慢机器上可能接近 15 分钟

PORT_BASE = 8760
PORT_TRIES = 20


def _base_dir():
    """项目根目录：app/server/config.py -> 源码/"""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


BASE_DIR = _base_dir()
WEB_DIR = os.path.join(BASE_DIR, "app", "web")
DATA_DIR = os.path.join(BASE_DIR, "data")
# 配置也放进 data/：Docker 只挂载 /app/data 一个目录，配置就能一起持久化
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DEFAULT_WORKDIR = os.path.join(DATA_DIR, "inbox")
DEFAULT_OUTDIR = os.path.join(DATA_DIR, "output")

# 2.0：跨模块共享的状态与审计目录
STATE_DIR = os.path.join(DATA_DIR, "state")
RUNS_PATH = os.path.join(DATA_DIR, "runs.jsonl")
MODULE_ROOT = os.path.join(BASE_DIR, "app", "engines")
MAX_RUNS = 500
# 上传审计：时间/文件名/大小/sha256/目录/客户端；只存元数据，不存工作簿内容
UPLOADS_PATH = os.path.join(DATA_DIR, "uploads.jsonl")
MAX_UPLOADS = 1000

# 日欠料看板：模板随程序走，同步后的看板落 output/kanban/QLBG看板.html
KANBAN_TEMPLATE = os.path.join(BASE_DIR, "app", "engines", "kanban", "template.html")
KANBAN_BOARD_NAME = "QLBG看板.html"

DEFAULTS = {
    "workdir": DEFAULT_WORKDIR,
    "outdir": DEFAULT_OUTDIR,
    "last_master_choice": "",
}


def load_config(path=None):
    """读取配置；文件缺失或损坏时回退到默认值，永远返回可用字典。

    Docker 与源码运行共用 data/config.json，路径可能来自另一种环境：
    · 相对路径按项目根解析；
    · 绝对路径在当前机器不存在时退回默认目录，避免把 /app 路径带到 Windows。
    """
    cfg = dict(DEFAULTS)
    config_path = path or CONFIG_PATH
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update({k: v for k, v in data.items() if v})
    except (IOError, OSError, ValueError):
        pass

    for key in ("workdir", "outdir"):
        value = cfg.get(key)
        if not isinstance(value, str) or not value.strip():
            cfg[key] = DEFAULTS[key]
            continue
        value = os.path.expanduser(value.strip())
        if not os.path.isabs(value):
            value = os.path.join(BASE_DIR, value)
        value = os.path.abspath(value)
        if not os.path.isdir(value) and os.path.isdir(DEFAULTS[key]):
            value = DEFAULTS[key]
        cfg[key] = value
    return cfg


def _store_path(value):
    """能相对项目根表示就存相对路径，Docker / 源码切换时不打架。"""
    try:
        rel = os.path.relpath(value, BASE_DIR)
    except (ValueError, TypeError):
        return value
    if rel == "." or rel.startswith(".."):
        return value
    return rel.replace(os.sep, "/")


def save_config(cfg, path=None):
    """原子写入，避免断电/占用时留下半个 JSON。失败不抛错（配置不是关键路径）。"""
    config_path = path or CONFIG_PATH
    data = dict(cfg)
    for key in ("workdir", "outdir"):
        if data.get(key):
            data[key] = _store_path(data[key])
    tmp = config_path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path)
    except (IOError, OSError):
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass


def ensure_dirs(cfg):
    """确保工作目录、输出目录与状态目录存在（失败交给后续步骤报错）。"""
    for path in (cfg["workdir"], cfg["outdir"], STATE_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except (IOError, OSError):
            pass
