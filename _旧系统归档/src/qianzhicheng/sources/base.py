from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")


@dataclass
class ParseError:
    file: str
    sheet: str
    row: int | None
    message: str


@dataclass
class LoadResult(Generic[T]):
    data: list[T] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)
    row_count: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


class DataSource:
    """所有数据源的抽象接口。返回领域对象列表,不含业务逻辑。"""

    def load(self) -> LoadResult:
        raise NotImplementedError
