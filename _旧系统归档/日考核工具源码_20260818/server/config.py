# -*- coding: utf-8 -*-
"""集中配置:源目录、提前期常量、部门映射、源文件自动解析。

自包含:工具目录 = 日考核工具/。录入员把当天最新三份源文件丢进 inbox/,
本模块按文件名里的日期自动选最新,不要求改任何代码。
"""
import glob
import os
import re
import sys


def _base_dir():
    """工具目录 = 日考核工具/。

    PyInstaller 打包后 __file__ 指向运行时临时解压目录,改用 exe 所在目录;
    源码运行(启动.bat)时仍用本文件位置(日考核工具/server/ 的上一级)。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE_DIR = _base_dir()

# 录入员把源文件丢进这里
SOURCE_DIR = os.path.join(BASE_DIR, "inbox")

# 导出目录(生成的总表副本放这里,绝不改原表)
OUT_DIR = os.path.join(BASE_DIR, "输出")

# 备料提前期(天):精机 5,其余前工序 10
LEADTIME_JINGJI = 5
LEADTIME_OTHER = 10

# 日考核 11 行的规范定义:(行名, 类型, 数据源, 确定度)
# 类型: output=产出块  ready=齐料块
# 确定度: exact=实算(6 前工序行已用三规则口径验数 0% 误差)
ROWS = [
    # 齐料块 8 行(顺序与日考核 block 内一致)
    {"name": "注塑",             "kind": "ready",  "source": "orders", "cert": "exact"},
    {"name": "注塑（涂装）",      "kind": "ready",  "source": "orders", "cert": "exact"},
    {"name": "注塑（组装）",      "kind": "ready",  "source": "orders", "cert": "exact"},
    {"name": "五金（压铸，冲压）", "kind": "ready", "source": "orders", "cert": "exact"},
    {"name": "精机",             "kind": "ready",  "source": "orders", "cert": "exact"},
    {"name": "外采",             "kind": "ready",  "source": "orders", "cert": "exact"},
    {"name": "涂装",             "kind": "ready",  "source": "tuyin",  "cert": "exact"},
    {"name": "印刷",             "kind": "ready",  "source": "tuyin",  "cert": "exact"},
    # 产出块 3 行
    {"name": "SP组装", "kind": "output", "source": "mes", "cert": "exact", "line": "SP"},
    {"name": "BC组装", "kind": "output", "source": "mes", "cert": "exact", "line": "BC"},
    {"name": "LP组装", "kind": "output", "source": "mes", "cert": "exact", "line": "LP"},
]

# 源文件名匹配(在 SOURCE_DIR 里找,取文件名日期最新的)
_MASTER_GLOB = "中宇产能表*.xlsx"
_MES_GLOB = "MES*.xlsx"
_TUYIN_GLOB = "齐套涂印V2*.xlsx"

# 达标色(黄)/未达标色(红),与总表原有颜色一致
FILL_OK = "FFFFFF00"
FILL_BAD = "FFFF0000"


def _latest(pattern):
    """在 SOURCE_DIR 里找匹配 pattern 的最新文件。按文件名 8 位日期优先,mtime 兜底。"""
    files = glob.glob(os.path.join(SOURCE_DIR, pattern))
    if not files:
        return None

    def _key(p):
        m = re.search(r"(\d{8})", os.path.basename(p))
        date_part = m.group(1) if m else ""
        return (date_part, os.path.getmtime(p))

    return max(files, key=_key)


def resolve_sources():
    """解析三份源文件,返回 {master, mes, tuyin} 绝对路径(找不到为 None)。"""
    return {
        "master": _latest(_MASTER_GLOB),
        "mes": _latest(_MES_GLOB),
        "tuyin": _latest(_TUYIN_GLOB),
    }


def require_sources():
    """解析并校验三份源文件齐全;缺哪个抛 FileNotFoundError(中文提示)。"""
    s = resolve_sources()
    names = {"master": "中宇产能表*.xlsx", "mes": "MES.xlsx", "tuyin": "齐套涂印V2*.xlsx"}
    missing = [names[k] for k, v in s.items() if not v]
    if missing:
        raise FileNotFoundError(
            f"inbox 目录缺少源文件：{'、'.join(missing)}。请把当天最新的三份文件放进 {SOURCE_DIR}"
        )
    return s
