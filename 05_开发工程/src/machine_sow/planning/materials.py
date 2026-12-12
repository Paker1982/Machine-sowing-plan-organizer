from __future__ import annotations

import csv
import re
from contextlib import ExitStack, closing
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from .material_matching import index_targets, match_number, validate_mapping
from .models import Project, Region
from .store import checksum


def _excel_text(cell, title: str) -> str:
    if cell.data_type == "f":
        raise ValueError(f"{title}!{cell.coordinate} 是公式，请先提供值副本，避免读取过期计算结果。")
    if cell.data_type == "e":
        raise ValueError(f"{title}!{cell.coordinate} 含有 Excel 错误值 {cell.value}，请先修正。")
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        fmt = cell.number_format
        if re.fullmatch(r"0+", fmt) and float(value).is_integer():
            return str(int(value)).zfill(len(fmt))
        if "0" in fmt and fmt not in ("General", "0", "0.0", "0.00"):
            raise ValueError(f"{title}!{cell.coordinate} 数字格式含糊（{fmt}），请将标识符转为文本。")
    return str(value)


def _csv_rows(stream):
    reader = csv.reader(stream, strict=True)
    try:
        yield from reader
    except csv.Error as exc:
        raise ValueError(f"CSV 第 {reader.line_num} 行附近格式错误，请检查引号与分隔符。") from exc


def read_source(path: str | Path, sheet: str | None = None) -> tuple[list[str], list[dict], dict]:
    path = Path(path)
    if path.suffix.lower() not in {".csv", ".xlsx"}:
        raise ValueError("材料文件支持 .xlsx 和 UTF-8 CSV。")
    digest = checksum(path)
    with ExitStack() as files:
        if path.suffix.lower() == ".csv":
            title = "CSV"
            table = _csv_rows(files.enter_context(path.open(encoding="utf-8-sig", newline="")))
        else:
            from openpyxl import load_workbook

            wb = files.enter_context(closing(load_workbook(path, read_only=True, data_only=False)))
            ws = wb[sheet] if sheet else wb.active
            title = ws.title
            # Some spreadsheet writers under-report the used range. Read all
            # rows, including unadvertised trailing materials and formulas.
            ws.reset_dimensions()
            table = ([_excel_text(cell, title) for cell in row] for row in ws.iter_rows())

        header = next(table, None)
        if header is None:
            raise ValueError("材料文件为空。")
        columns = [v.strip() for v in header]
        while columns and not columns[-1]:
            columns.pop()
        if not columns or any(not c for c in columns) or len(set(columns)) != len(columns):
            raise ValueError("表头不能为空或重复，请检查首行字段。")
        source_uid = str(uuid4())
        rows = []
        for number, values in enumerate(table, start=2):
            if not any(v.strip() for v in values):
                continue
            if any(v.strip() for v in values[len(columns) :]):
                raise ValueError(f"第 {number} 行超出表头列数。")
            fields = {key: values[i] if i < len(values) else "" for i, key in enumerate(columns)}
            rows.append(
                {"entry_uid": str(uuid4()), "source_uid": source_uid, "source_row": number, "fields": fields}
            )
    if not rows:
        raise ValueError("材料文件没有数据行。")
    if checksum(path) != digest:
        raise ValueError("读取期间材料文件已改变，请重新导入。")
    source = {
        "uid": source_uid,
        "path": str(path.resolve()),
        "sha256": digest,
        "sheet": title,
        "columns": columns,
        "rows": rows,
    }
    return columns, rows, source


_MATCH_REASONS = {
    "invalid_field_id": "非法或缺失小区编号",
    "missing_field_id": "非法或缺失小区编号",
    "field_id_out_of_range": "小区编号不在当前分区",
    "duplicate_field_id": "重复小区编号",
}


def _target_region(project: Project, region_uid: str) -> tuple[Region, dict[int, str]]:
    region = next((r for r in project.regions if r.uid == region_uid), None)
    if region is None:
        raise ValueError("材料分配的目标分区不存在。")
    if region.stale or not region.plots:
        raise ValueError("请先生成当前分区的小区布局。")
    return region, index_targets((p.number, p.uid) for p in region.plots)


def allocate(
    project: Project,
    region_uid: str,
    rows: list[dict],
    source: dict,
    name_column: str,
    id_column: str = "",
    number_column: str = "",
) -> dict:
    """Preview a whole-region replacement without mutating the project."""
    region, targets = _target_region(project, region_uid)
    validate_mapping(source["columns"], name_column, id_column, number_column)
    ordered = [targets[n] for n in sorted(targets)] if not number_column else []
    assignments = {}
    unassigned = []
    errors = []
    for index, row in enumerate(rows):
        if row.get("source_uid") != source.get("uid"):
            raise ValueError("材料记录与来源文件不一致，请重新导入。")
        fields = row["fields"]
        name = fields[name_column].strip()
        identity = fields[id_column].strip() if id_column else ""
        if not name and not identity:
            errors.append(f"原始第 {row['source_row']} 行缺少材料名称和 ID；预留位置请使用明确名称。")
            if len(errors) == 20:
                break
            continue
        material = {**row, "name": name or identity, "material_id": identity}
        if number_column:
            target, reason = match_number(fields[number_column], targets, assignments)
            if reason:
                unassigned.append({**material, "reason": _MATCH_REASONS[reason]})
                continue
        elif index < len(ordered):
            target = ordered[index]
        else:
            unassigned.append({**material, "reason": "超出分区容量"})
            continue
        assignments[target] = material

    if errors:
        raise ValueError("\n".join(errors))
    if not assignments and any(p.material for p in region.plots):
        raise ValueError("没有匹配到任何小区，原材料分配已保留。请核对分区和编号列。")

    mapping = {"name": name_column, "id": id_column, "plot_number": number_column}
    source = {**source, "mapping": mapping, "target_region_uid": region_uid}
    return {"assignments": assignments, "unassigned": unassigned, "source": source, "_targets": targets}


def _pending_failures(project: Project) -> dict[str, str]:
    # Store scoped failures in the existing schema-1 history. Older readers
    # can still use the project-wide import_state and list of messages.
    if project.import_state == "failed":
        for record in reversed(project.history):
            if record.get("event") == "import_errors":
                return dict(record["by_region"])
    return {}


def _save_failures(project: Project, failures: dict[str, str]) -> None:
    project.history.append({"event": "import_errors", "by_region": failures})
    project.import_errors = list(failures.values())
    project.import_state = "failed" if failures else "loaded"


def record_import_failure(project: Project, region: Region, message: str) -> None:
    failures = _pending_failures(project)
    failures[region.uid] = f"分区 {region.name} 导入失败。{message}"
    project.begin_edit()
    _save_failures(project, failures)


def apply_allocation(project: Project, region_uid: str, allocation: dict) -> None:
    """Check that the preview still addresses the same numbered plots before committing."""
    region, targets = _target_region(project, region_uid)
    if allocation["source"]["target_region_uid"] != region_uid or allocation["_targets"] != targets:
        raise ValueError("目标分区或小区编号已变化，请重新预览材料分配。")

    # Detach source rows from both the import dialog and the editable plot data.
    source = deepcopy(allocation["source"])
    assignments = deepcopy(allocation["assignments"])
    unassigned = deepcopy(allocation["unassigned"])
    previous = {p.uid: p.material for p in region.plots if p.material}
    project.begin_edit()
    if previous:
        project.history.append(
            {"event": "replace_allocation", "region_uid": region_uid, "previous_assignments": previous}
        )
    for plot in region.plots:
        plot.material = assignments.get(plot.uid)
    project.sources.append(source)
    project.unassigned.extend(unassigned)
    failures = _pending_failures(project)
    if failures:
        failures.pop(region_uid, None)
        _save_failures(project, failures)
    else:
        project.import_state = "loaded"
        project.import_errors = []
