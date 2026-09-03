# -*- coding: utf-8 -*-
"""集中配置:源目录、提前期常量、部门映射、源文件自动解析。

自包含:工具目录 = kaohe-tool/。录入员把当天最新四份源文件丢进 inbox/,
本模块按内容/文件名自动识别,不要求改任何代码。

四源分工(8/18 起):
  master = 中宇产能表(订单明细 + 日考核,目标列=文件名日期)
  mes    = MES 改版(文件名随机哈希,按首 sheet 首行三列头内容识别)
  tuyin  = 齐套涂印V2(涂装/印刷当日齐套)
  qlbg   = QLBG按人员RENA(欠料报表,A/B 覆盖订单明细;缺失时退化为订单明细原样)
"""
import glob
import os
import re
import sys
from datetime import datetime

import openpyxl


def _base_dir():
    """工具目录 = kaohe-tool/。

    PyInstaller 打包后 __file__ 指向运行时临时解压目录,改用 exe 所在目录;
    源码运行(启动.bat)时仍用本文件位置(kaohe-tool/server/ 的上一级)。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


BASE_DIR = _base_dir()

# 录入员把源文件丢进这里;上传接口也落盘到同一目录(同名覆盖)
SOURCE_DIR = os.path.join(BASE_DIR, "inbox")
UPLOAD_DIR = SOURCE_DIR

# 导出目录(生成的总表副本放这里,绝不改原表)
OUT_DIR = os.path.join(BASE_DIR, "output")

# 备料提前期(天):精机 5,其余前工序 10
LEADTIME_JINGJI = 5
LEADTIME_OTHER = 10

# QLBG A/B 覆盖开关:默认开。关闭则齐料 6 行按订单明细原样 A/B(8/17 口径)
USE_QLBG_OVERLAY = True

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
_TUYIN_GLOB = "齐套涂印V2*.xlsx"
_QLBG_GLOB = "QLBG按人员RENA*.xlsx"

# MES 不再靠文件名(新文件名为随机哈希),按内容识别:首 sheet 首行含这三列头
_MES_HEADERS = ("生产日期", "工作中心", "当班完工")

# 达标色(黄)/未达标色(红),与总表原有颜色一致; 存疑色(蓝)提醒精机欠料可能未更新
FILL_OK = "FFFFFF00"
FILL_BAD = "FFFF0000"
FILL_DOUBT = "FF00B0F0"

# 零手工闭环开关（默认开）。关闭后行为回到 8/20：不折入、不开新周、不写 D、不提升主表。
USE_QLBG_FOLD = True
USE_AUTO_WEEK = True
USE_TARGET_CARRY = True
USE_PROMOTE_OUTPUT = True

WEEK_QIANZHI_ROWS = 10   # header + 8 部门 + 小计
WEEK_ZUZHUANG_ROWS = 5   # header + SP/BC/LP + 合计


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


def _first_row_headers(path):
    """读文件首 sheet 首行前 20 列,返回 [str, ...](空值→''),供 MES 内容识别。"""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[wb.sheetnames[0]]
        for row in ws.iter_rows(min_row=1, max_row=1, min_col=1, max_col=20, values_only=True):
            return [str(v).strip() if v is not None else "" for v in row]
        return []
    finally:
        wb.close()


def _find_mes_by_content():
    """扫描 inbox/*.xlsx,首 sheet 首行含 生产日期/工作中心/当班完工 三列头即视为 MES。

    MES 改版文件名为随机哈希(无日期),只能按内容识别。多份命中取 mtime 最新。
    """
    candidates = []
    for p in glob.glob(os.path.join(SOURCE_DIR, "*.xlsx")):
        try:
            hdr = _first_row_headers(p)
        except Exception:
            continue
        if all(k in hdr for k in _MES_HEADERS):
            candidates.append(p)
    if not candidates:
        return None
    return max(candidates, key=os.path.getmtime)


def filename_date():
    """从 inbox 最新中宇产能表文件名抽 8 位日期 → 目标日(= 写回列)。

    8/18 起目标列 = 文件名日期(不再「文件名 −1」)。找不到返回 None。
    """
    master = _latest(_MASTER_GLOB)
    if not master:
        return None
    m = re.search(r"(\d{8})", os.path.basename(master))
    if not m:
        return None
    return datetime.strptime(m.group(1), "%Y%m%d").date()


def latest_snapshot():
    """齐料 6 行的 snapshot 日期 = 文件名日期(与目标日一致)。"""
    return filename_date()


def resolve_sources():
    """解析四份源文件,返回 {master, mes, tuyin, qlbg} 绝对路径(找不到为 None)。

    mes 用内容识别;qlbg 可缺失(缺失时上层退化为订单明细原样)。
    """
    return {
        "master": _latest(_MASTER_GLOB),
        "mes": _find_mes_by_content(),
        "tuyin": _latest(_TUYIN_GLOB),
        "qlbg": _latest(_QLBG_GLOB),
    }


def require_sources():
    """解析并校验必需源文件(master/mes/tuyin)齐全;缺哪个抛 FileNotFoundError(中文提示)。

    qlbg 非必需,缺失不阻塞(齐料按订单明细原样)。
    """
    s = resolve_sources()
    names = {"master": "中宇产能表*.xlsx", "mes": "MES(按内容识别)", "tuyin": "齐套涂印V2*.xlsx"}
    missing = [names[k] for k, v in s.items() if k in names and not v]
    if missing:
        raise FileNotFoundError(
            f"inbox 目录缺少源文件：{'、'.join(missing)}。请把当天最新的文件放进 {SOURCE_DIR}"
        )
    return s
