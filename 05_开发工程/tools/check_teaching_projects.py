"""Recalculate both shipped teaching fixtures in memory and fingerprint their outputs.

Run with QT_QPA_PLATFORM=offscreen and PYTHONPATH=src, passing the practice
directory. Reads closed, self-contained SQLite projects without taking a lock
in the example directory. Only anonymous counts and digests go to stdout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections import Counter
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook
from PySide6.QtWidgets import QApplication

from machine_sow.planning.export import export_coordinates, export_workbook
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.map_render import render_map
from machine_sow.planning.models import Project
from machine_sow.planning.platform_ui import ui_font
from machine_sow.planning.sowing import generate_plan_from_layout
from machine_sow.planning.store import checksum


def digest(values):
    return hashlib.sha256(
        json.dumps(values, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def verify(path, capacity, event_count, output):
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        saved = json.loads(db.execute("SELECT data FROM project WHERE id=1").fetchone()[0])
    project = Project.from_dict(saved)
    if project.image:
        image = path.parent / project.image["path"].replace("\\", "/")
        if not image.resolve().is_relative_to(path.parent.resolve()) or not image.is_file():
            raise ValueError("教学底图不在练习目录内。")
        project.image["path"] = str(image)
    # Keep source path spelling from the legacy fixture when comparing workbook values.
    before = {p.uid: asdict(p) for p in project.all_plots()}
    events = generate_plan_from_layout(project)
    if len(before) != capacity or len(events) != event_count:
        raise AssertionError("Unexpected fixture size")
    working = project.clone()
    retained = []
    for region in project.regions:
        updated, change = generate_layout(working, region.uid)
        apply_layout(working, updated, change)
        retained.append(change["retained"])
    if sum(retained) != capacity or {p.uid: asdict(p) for p in working.all_plots()} != before:
        raise AssertionError("Plot identity, geometry, rows or materials changed")
    if working.unassigned != project.unassigned:
        raise AssertionError("Unassigned entries changed")
    # Recalculation intentionally opens a draft; compare all other event fields.
    recalculated = generate_plan_from_layout(working)
    if [dict(e, 布局版本=project.revision) for e in recalculated] != events:
        raise AssertionError("Event order or contents changed")

    workbook = export_workbook(project, output / "plan.xlsx")
    with closing(load_workbook(workbook, read_only=True)) as wb:
        sheets = {ws.title: digest(list(ws.values)) for ws in wb}
        if len(sheets) != 9 or wb["机播装种顺序"].max_row != len(events) + 1:
            raise AssertionError("Workbook shape differs")
    export_coordinates(project, output / "plots.csv")
    render_map(project, output / "plan.png", output / "plan.pdf")
    if not (output / "plan.pdf").read_bytes().rstrip().endswith(b"%%EOF"):
        raise AssertionError("Incomplete PDF")
    return dict(
        plots=capacity,
        retained=retained,
        events=len(events),
        status=Counter(e["状态"] for e in events),
        unassigned=len(project.unassigned),
        plot_digest=digest(before),
        event_digest=digest(events),
        csv=checksum(output / "plots.csv"),
        png=checksum(output / "plan.png"),
        sheets=sheets,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--compare", type=Path, help="Earlier JSON output to compare against")
    args = parser.parse_args()
    app = QApplication.instance() or QApplication([])
    app.setFont(ui_font(10))
    with TemporaryDirectory() as folder:
        results = {
            str(n): verify(args.directory / name, n, events, Path(folder))
            for name, n, events in [
                ("入门练习_40小区.sqlite", 40, 80),
                ("真实地图_514小区_教学工程.sqlite", 514, 1514),
            ]
        }
    print(json.dumps(results, ensure_ascii=False, indent=2))
    if args.compare and results != json.loads(args.compare.read_text(encoding="utf-8")):
        raise SystemExit("Teaching outputs differ from the supplied baseline")


if __name__ == "__main__":
    main()
