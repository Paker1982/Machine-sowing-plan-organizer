from __future__ import annotations

from contextlib import ExitStack, closing
from pathlib import Path
import csv
import re
from uuid import uuid4

from .models import Project
from .store import checksum


def _excel_text(cell, title: str) -> str:
    if cell.data_type == "f":
        raise ValueError(f"{title}!{cell.coordinate} 是公式，请先提供值副本，避免读取过期计算结果。")
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        fmt = cell.number_format
        if re.fullmatch(r"0+", fmt) and float(value).is_integer():
            return str(int(value)).zfill(len(fmt))
        if "0" in fmt and fmt not in ("General", "0", "0.0", "0.00"):
            raise ValueError(f"{title}!{cell.coordinate} 数字格式含糊（{fmt}），请将标识符转为文本。")
    return str(value)


def read_source(path: str | Path, sheet: str | None = None) -> tuple[list[str], list[dict], dict]:
    path = Path(path)
    with ExitStack() as files:
        if path.suffix.lower() == ".csv":
            title = "CSV"
            table = csv.reader(files.enter_context(path.open(encoding="utf-8-sig", newline="")))
        elif path.suffix.lower() == ".xlsx":
            from openpyxl import load_workbook

            wb = files.enter_context(closing(load_workbook(path, read_only=True, data_only=False)))
            ws = wb[sheet] if sheet else wb.active
            title = ws.title
            table = ([_excel_text(cell, title) for cell in row] for row in ws.iter_rows())
        else:
            raise ValueError("材料文件支持 .xlsx 和 UTF-8 CSV。")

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
            if any(v.strip() for v in values[len(columns):]):
                raise ValueError(f"第 {number} 行超出表头列数。")
            fields = {key: values[i] if i < len(values) else "" for i, key in enumerate(columns)}
            rows.append({"entry_uid": str(uuid4()), "source_uid": source_uid, "source_row": number, "fields": fields})
    if not rows:
        raise ValueError("材料文件没有数据行。")
    source = {"uid": source_uid, "path": str(path.resolve()), "sha256": checksum(path),
              "sheet": title, "columns": columns, "rows": rows}
    return columns, rows, source


def allocate(project: Project, region_uid: str, rows: list[dict], source: dict, name_column: str,
             id_column: str = "", number_column: str = "") -> dict:
    """Return a transaction candidate. Never clear previous allocations on a validation failure."""
    region=next(r for r in project.regions if r.uid==region_uid)
    if region.stale or not region.plots:
        raise ValueError("请先生成当前分区的小区布局。")
    if name_column not in source["columns"] or (id_column and id_column not in source["columns"]):
        raise ValueError("请选择有效的材料列。")
    errors=[]
    plots = region.plots if number_column else sorted(region.plots, key=lambda p: p.number)
    number_map = {p.number: p for p in plots} if number_column else {}
    assignments = {}
    unassigned = []
    for index, row in enumerate(rows):
        fields=row["fields"]
        name=fields[name_column].strip()
        identity=fields.get(id_column,"").strip() if id_column else ""
        if not name and not identity:
            errors.append(f"原始第 {row['source_row']} 行缺少材料名称和 ID；预留位置请使用明确名称。")
            if len(errors) == 20:
                break
            continue
        row = {**row, "name": name or identity, "material_id": identity}
        if number_column:
            raw=row["fields"].get(number_column,"").strip()
            try:
                number=int(raw)
            except ValueError:
                unassigned.append({**row,"reason":"非法或缺失小区编号"}); continue
            p=number_map.get(number)
            if p is None:
                unassigned.append({**row,"reason":"小区编号不在当前分区"}); continue
            if p.uid in assignments:
                unassigned.append({**row,"reason":"重复小区编号"}); continue
        else:
            if index>=len(plots):
                unassigned.append({**row,"reason":"超出分区容量"}); continue
            p=plots[index]
        assignments[p.uid]=row
    if errors:
        raise ValueError("\n".join(errors))
    source={**source,"mapping":{"name":name_column,"id":id_column,"plot_number":number_column},"target_region_uid":region_uid}
    return {"assignments":assignments,"unassigned":unassigned,"source":source}


def apply_allocation(project: Project, region_uid: str, allocation: dict) -> None:
    project.begin_edit()
    region=next(r for r in project.regions if r.uid==region_uid)
    previous={p.uid:p.material for p in region.plots if p.material}
    if previous:
        project.history.append({"event":"replace_allocation","region_uid":region_uid,"previous_assignments":previous})
    for p in region.plots:
        p.material=allocation["assignments"].get(p.uid)
    project.sources.append(allocation["source"])
    project.unassigned.extend(allocation["unassigned"])
    project.import_state="loaded"
    project.import_errors=[]
