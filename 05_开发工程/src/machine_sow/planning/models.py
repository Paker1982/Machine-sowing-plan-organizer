from __future__ import annotations

from dataclasses import asdict, dataclass, field
from uuid import uuid4
import copy
import math


def uid() -> str:
    return str(uuid4())


@dataclass
class LayoutParameters:
    row_length: float = 0.0
    row_spacing: float = 0.0
    rows_per_plot: int = 2
    end_gap: float = 0.0
    side_gap: float = 0.0
    margin: float = 0.0
    angle: float = 0.0  # counter-clockwise from project +X
    offset_x: float = 0.0  # in the rotated grid frame
    offset_y: float = 0.0

    @property
    def plot_width(self) -> float:
        return self.rows_per_plot * self.row_spacing

    def validate(self) -> None:
        if not all(math.isfinite(float(v)) for v in asdict(self).values()):
            raise ValueError("布局参数必须为有限数值。")
        if self.row_length <= 0 or self.row_spacing <= 0:
            raise ValueError("请填写大于 0 的行长和行距。")
        if self.rows_per_plot < 1 or int(self.rows_per_plot) != self.rows_per_plot:
            raise ValueError("每小区行数必须为正整数。")
        if min(self.end_gap, self.side_gap, self.margin) < 0:
            raise ValueError("走道和边距不能为负数。")


@dataclass
class Plot:
    uid: str
    region_uid: str
    geometry: str
    grid_row: int
    grid_col: int
    row_lines: list[list[list[float]]]
    block: int = 0
    number: int = 0
    material: dict | None = None


@dataclass
class Region:
    name: str
    boundary: str
    uid: str = field(default_factory=uid)
    parameters: LayoutParameters = field(default_factory=LayoutParameters)
    plots: list[Plot] = field(default_factory=list)
    locked: bool = False
    stale: bool = True
    port_count: int = 2
    machine_spacing: float = 0.0
    machine_start: str = "左上"
    block_starts: dict[str, str] = field(default_factory=dict)
    field_start: str = "左上"
    field_mode: str = "serpentine"


@dataclass
class Project:
    name: str = "未命名项目"
    uid: str = field(default_factory=uid)
    schema_version: int = 1
    revision: int = 1
    boundary: str = ""
    exclusions: list[dict] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    image: dict | None = None
    coordinate_source: str = "手工米制"
    crs: str | None = None
    scale_ready: bool = True
    sources: list[dict] = field(default_factory=list)
    unassigned: list[dict] = field(default_factory=list)
    import_state: str = "not_requested"
    import_errors: list[str] = field(default_factory=list)
    templates: dict[str, dict] = field(default_factory=dict)
    history: list[dict] = field(default_factory=list)
    published: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    def clone(self) -> Project:
        return copy.deepcopy(self)

    @classmethod
    def from_dict(cls, data: dict) -> Project:
        data = copy.deepcopy(data)
        if data.get("schema_version") != 1:
            raise ValueError("项目格式版本不受支持，请使用匹配的软件版本。")
        regions = []
        for item in data.pop("regions", []):
            item["parameters"] = LayoutParameters(**item["parameters"])
            item["plots"] = [Plot(**p) for p in item.get("plots", [])]
            regions.append(Region(**item))
        return cls(**data, regions=regions)

    def begin_edit(self) -> None:
        if self.published:
            self.revision += 1
            self.published = False

    def all_plots(self) -> list[Plot]:
        return [p for r in self.regions for p in r.plots]
