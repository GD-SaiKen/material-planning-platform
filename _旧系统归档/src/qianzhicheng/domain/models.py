from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional
from .enums import 回复状态


@dataclass
class 工单:
    工单号: str
    销售订单序号: str
    订单日期: Optional[date] = None
    车间: Optional[str] = None
    类别: Optional[str] = None
    客户交期: Optional[date] = None
    上线日期: Optional[date] = None
    客户: Optional[str] = None
    客户品名: Optional[str] = None
    机种: Optional[str] = None
    工单品号: Optional[str] = None
    预计产量: Optional[int] = None


@dataclass
class 欠料记录:
    工单号: str
    联络员: str
    欠料信息A: Optional[str] = None
    欠料信息B: Optional[str] = None
    原文回复: Optional[str] = None
    回复状态: 回复状态 = 回复状态.未回复
    承诺交期: Optional[date] = None
    解析备注: Optional[str] = None


@dataclass
class 产出记录:
    部门: str
    日期: date
    产出套数: int
    原始颜色: Optional[str] = None
    原始颜色RGB: Optional[str] = None


@dataclass
class 日考核格子:
    部门: str
    日期: date
    产出套数: Optional[int]
    目标套数: Optional[int]
    原始颜色RGB: Optional[str] = None
    系统判定达标: Optional[bool] = None
    是否差异: bool = False


@dataclass
class 目标配置:
    部门: str
    生效周起始: date
    每日目标套数: int


@dataclass
class 涂印记录:
    日期: date
    涂装齐套数: Optional[int] = None
    印刷齐套数: Optional[int] = None
    含铝线轮: bool = False
