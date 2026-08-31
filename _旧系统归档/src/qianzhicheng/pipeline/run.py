"""全流程编排: 扫描 inbox → 识别 → 解析 → 计算 → 写入 → 快照。"""

from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..sources.detect import detect, FileRole
from ..sources.chanengbiao import load_master
from ..sources.qlbg_raw import load_qlbg_raw
from ..sources.tuyin_excel import load_tuyin
from ..compute.mes_rollup import rollup_by_date
from ..compute.dingdan_merge import merge as merge_dingdan
from ..compute.rikaohe_locate import locate_date_all_blocks, set_cell_lookup
from ..writer.excel_writer import generate as write_output


def preview(inbox_dir: Path, target_date: date | None = None) -> dict:
    """仅计算不写入,返回将要发生的变更预览。
    target_date 缺省时从 inbox 的 MES 投产数据自动推断(最新有数据那天)。"""
    result = _compute_all(inbox_dir, target_date)
    if not result["ok"]:
        return {"success": False, "error": result.get("error", "计算失败")}

    rw = result["rikaohe_writes"]
    return {
        "success": True,
        "preview": True,
        "target_date": result["target_date"].isoformat(),
        "steps": result.get("steps", []),
        "日考核写入": {k: v for k, v in rw.items() if v is not None},
        "合并统计": {
            "刷新": result["merge_stats"].refreshed,
            "新增": result["merge_stats"].added,
            "保留": result["merge_stats"].kept,
            "产量空白": result["merge_stats"].qty_blanks,
        },
        "手填待办": result.get("手填待办", []),
        "警告": list(result["merge_stats"].warnings),
    }


def run(inbox_dir: Path, outbox_dir: Path, archive_dir: Path, target_date: date | None = None) -> dict:
    """完整执行一次生成流程。target_date 缺省时从 inbox 的 MES 投产数据自动推断。"""
    result = _compute_all(inbox_dir, target_date)
    if not result["ok"]:
        return {"success": False, "error": result.get("error", "计算失败"), "steps": result.get("steps", [])}

    target_date = result["target_date"]
    rw = result["rikaohe_writes"]
    merged = result["merged"]
    merge_stats = result["merge_stats"]
    locate = result["locate"]

    rikaohe_col = locate.get("qianzhi", {}).get("col", 0)
    if rikaohe_col == 0:
        rikaohe_col = locate.get("zuzhuang", {}).get("col", 0)

    output_path = outbox_dir / f"中宇产能表{target_date.strftime('%Y%m%d')}_系统生成.xlsx"

    write_result = write_output(
        master_path=result["master_path"],
        output_path=output_path,
        archive_dir=archive_dir,
        dingdan_merged=merged,
        merge_stats=merge_stats,
        rikaohe_writes=rw,
        rikaohe_col=rikaohe_col,
        rikaohe_locate=locate,
        target_date=target_date,
    )

    if not write_result["success"]:
        return {
            "success": False,
            "error": write_result.get("error", "写入失败"),
            "写入详情": write_result,
            "日考核写入": {k: v for k, v in rw.items() if v is not None},
        }

    # 快照
    try:
        from ..snapshot.store import save_snapshot
        save_snapshot(
            target_date=target_date,
            rikaohe_grid=rw,
            mes_output=result.get("mes_output", {}),
            dingdan_summary={"刷新": merge_stats.refreshed, "新增": merge_stats.added, "保留": merge_stats.kept},
            qlbg_count=result.get("qlbg_count", 0),
            warnings=merge_stats.warnings,
        )
    except Exception:
        pass

    return {
        "success": True,
        "target_date": target_date.isoformat(),
        "output_path": str(output_path),
        "写入详情": write_result,
        "steps": result.get("steps", []),
        "日考核写入": {k: v for k, v in rw.items() if v is not None},
        "合并统计": {
            "刷新": merge_stats.refreshed,
            "新增": merge_stats.added,
            "保留": merge_stats.kept,
            "产量空白": merge_stats.qty_blanks,
        },
        "手填待办": result.get("手填待办", []),
        "警告": list(merge_stats.warnings),
    }


def _parse_mes_date(val) -> date | None:
    """MES 投产 A 列日期解析(与 _load_mes_rows / infer_mes_latest_date 共用)"""
    if val is None:
        return None
    if isinstance(val, str) and val.startswith("2026"):
        return datetime.strptime(val[:10], "%Y-%m-%d").date()
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    return None


def _load_mes_rows(mes_path: Path) -> list[dict]:
    """读 MES 投产 sheet, 解析为 [{日期, 工作中心, 当班完工}]。"""
    wb_mes = openpyxl.load_workbook(str(mes_path), read_only=True, data_only=True)
    it = wb_mes["投产"].iter_rows(values_only=True)
    next(it)
    rows = []
    for r in it:
        d = _parse_mes_date(r[0])
        if not d:
            continue
        rows.append({"日期": d, "工作中心": str(r[2] or ""), "当班完工": r[14] or 0})
    wb_mes.close()
    return rows


def infer_mes_latest_date(mes_path: Path) -> date | None:
    """扫 MES 投产 A 列,返回最新日期。MES 缺失/无数据时返回 None。"""
    wb_mes = openpyxl.load_workbook(str(mes_path), read_only=True, data_only=True)
    it = wb_mes["投产"].iter_rows(values_only=True)
    next(it)
    dates = set()
    for r in it:
        d = _parse_mes_date(r[0])
        if d:
            dates.add(d)
    wb_mes.close()
    return max(dates) if dates else None


def _compute_all(inbox_dir: Path, target_date: date | None = None) -> dict:
    """纯计算: 扫描 inbox → 解析 → 计算。不写任何文件。
    target_date 缺省时取 MES 投产数据的最新一天。"""
    steps = []
    _pipeline_warnings = []

    # Step 1: 扫描识别
    files = sorted(
        [f for f in inbox_dir.iterdir() if f.is_file() and not f.name.startswith(("~", "."))],
        key=lambda f: f.name,
    )
    if not files:
        return {"ok": False, "error": "inbox 目录为空"}

    try:
        detected = detect(files)
    except FileNotFoundError as e:
        return {"ok": False, "error": str(e)}

    get = lambda role: next((d.path for d in detected if d.role == role), None)
    master_path = get(FileRole.MASTER)
    qlbg_path = get(FileRole.QLBG)
    mes_path = get(FileRole.MES)
    tuyin_path = get(FileRole.TUYIN)

    if not master_path:
        return {"ok": False, "error": "未找到基准总表"}
    if not qlbg_path:
        return {"ok": False, "error": "未找到 QLBG"}
    if not mes_path:
        return {"ok": False, "error": "未找到 MES"}

    # Step 2: 解析源文件
    cnb = load_master(master_path)
    steps.append({"step": "读取基准总表", "日考核周块": len(cnb.rikaohe.week_blocks), "订单明细行数": len(cnb.dingdan.rows)})

    qlbg_rows = load_qlbg_raw(qlbg_path)
    steps.append({"step": "读取QLBG", "行数": len(qlbg_rows)})

    mes_rows = _load_mes_rows(mes_path)
    steps.append({"step": "读取MES", "行数": len(mes_rows)})

    if target_date is None:
        mes_dates = sorted({r["日期"] for r in mes_rows})
        if not mes_dates:
            return {"ok": False, "error": "MES 投产无任何数据，无法推断目标日期"}
        target_date = mes_dates[-1]
        steps.append({"step": "推断目标日期", "目标日期": target_date.isoformat()})

    tuyin_data = {}
    if tuyin_path:
        tuyin_data = load_tuyin(tuyin_path)
    steps.append({"step": "读取涂印邮件表", "日期数": len(tuyin_data)})

    # Step 3: 计算
    mes_output = rollup_by_date(mes_rows, target_date)
    if not mes_output:
        mes_dates = sorted({r["日期"] for r in mes_rows})
        latest = mes_dates[-1].isoformat() if mes_dates else "无数据"
        return {"ok": False, "error":
            f"MES 无 {target_date} 的数据，最新为 {latest}。"
            f"请确认 MES 导出是否为当天，或改用 {latest} 作为目标日期。"}
    steps.append({"step": "MES汇总", "产出": mes_output})

    tz_output = None
    if target_date in tuyin_data:
        tz_output = tuyin_data[target_date].涂装齐套数
    elif tuyin_data:
        latest_ty = max(tuyin_data.keys())
        _pipeline_warnings.append(
            f"涂印邮件表无 {target_date} 数据(最新 {latest_ty}),涂装格将留空"
        )
    steps.append({"step": "涂装取数", "产出": tz_output})

    merged, merge_stats = merge_dingdan(qlbg_rows, cnb.dingdan.rows)
    merge_stats.warnings.extend(_pipeline_warnings)
    steps.append({"step": "订单明细合并", "刷新": merge_stats.refreshed, "新增": merge_stats.added, "保留": merge_stats.kept, "总计": len(merged)})

    wb_master = openpyxl.load_workbook(str(master_path), data_only=True)
    set_cell_lookup(wb_master["日考核"])
    locate = locate_date_all_blocks(cnb.rikaohe.week_blocks, target_date)
    wb_master.close()
    steps.append({"step": "日考核定位"})

    rikaohe_writes = {
        "SP组装": mes_output.get("SP组装"),
        "BC组装": mes_output.get("BC组装"),
        "LP组装": mes_output.get("LP组装"),
        "涂装": tz_output,
    }

    return {
        "ok": True,
        "target_date": target_date,
        "master_path": master_path,
        "mes_output": mes_output,
        "qlbg_count": len(qlbg_rows),
        "merged": merged,
        "merge_stats": merge_stats,
        "locate": locate,
        "rikaohe_writes": rikaohe_writes,
        "steps": steps,
        "手填待办": [
            {"区域": "日考核 R-X列", "内容": "6个部门累计完成套数",
             "数量": 6, "原因": "三份源文件无此口径(注塑累计237273 > 料件表总量205445)"},
            {"区域": "日考核 印刷行", "内容": "印刷日产出",
             "数量": 1, "原因": "涂印邮件表两区口径均对不上"},
            {"区域": "日考核 r486以下", "内容": "未来齐料预排表(SP/BC/LP 10天滚动)",
             "数量": "整块", "原因": "齐料数量算法未知,需向录入员确认来源"},
            {"区域": "订单明细 col46", "内容": "涂装状态",
             "数量": "约24处/天", "原因": "状态判断,QLBG无此列"},
            {"区域": "订单明细 col47", "内容": "印刷状态",
             "数量": "约19处/天", "原因": "同上"},
            {"区域": "订单明细 col48", "内容": "组装投产状态",
             "数量": "约58处/天", "原因": "同上"},
            {"区域": "订单明细 col51", "内容": "涂装入库日期",
             "数量": "约10处/天", "原因": "日期来源未知"},
            {"区域": "订单明细 col52", "内容": "印刷入库日期",
             "数量": "约8处/天", "原因": "同上"},
            {"区域": "订单明细 col54", "内容": "印刷排产日期",
             "数量": "约25处/天", "原因": "同上"},
        ],
    }
