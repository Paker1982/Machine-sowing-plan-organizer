"""Native desktop entry point; no web runtime or network listener."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="启动原生田间机播规划桌面客户端。")
    parser.add_argument("project", nargs="?", help="要打开的 .sqlite 工程")
    parser.add_argument("--self-test", metavar="DIRECTORY", help="执行原生窗口与空间模块验收并保存证据")
    if sys.version_info < (3, 11):
        parser.exit(2, "需要 Python 3.11+。\n")
    args = parser.parse_args()
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication

        from machine_sow.planning.app import MainWindow
        from machine_sow.planning.platform_ui import ui_font
    except (ImportError, OSError) as exc:
        parser.exit(2, f"桌面依赖加载失败，请检查隔离环境：{exc}\n")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("田间机播规划")
    app.setOrganizationName("MachineSow")
    app.setFont(ui_font(10))
    app.setStyle("Fusion")
    window = MainWindow()
    if args.self_test:
        target = Path(args.self_test).resolve()
        target.mkdir(parents=True, exist_ok=True)

        def run():
            try:
                report = smoke_test(window, target)
                report["result"] = "PASS"
                (target / "self-test.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                app.exit(0)
            except Exception:
                import traceback

                (target / "self-test-error.txt").write_text(traceback.format_exc(), encoding="utf-8")
                app.exit(1)

        window.setAttribute(Qt.WA_DontShowOnScreen)
        window.show()
        app.processEvents()
        QTimer.singleShot(100, run)
    else:
        window.show()
        if args.project:
            window.open_path(args.project)
    return app.exec()


def smoke_test(window, target):
    import time

    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from shapely.geometry import box

    from machine_sow import __version__
    from machine_sow.planning.export import export_workbook
    from machine_sow.planning.geometry import apply_layout, generate_layout
    from machine_sow.planning.imagery import inspect_image, read_preview
    from machine_sow.planning.models import LayoutParameters, Project, Region
    from machine_sow.planning.sowing import generate_plan_from_layout
    from machine_sow.planning.store import ProjectStore

    for arrow in ("up", "down"):
        assert not QIcon(f"sowicons:{arrow}.svg").pixmap(10, 7).isNull()
    assert window.pages.currentWidget() is window.start_panel
    window.grab().save(str(target / "welcome.png"))
    window.start_panel.example_button.click()
    assert window.pages.currentWidget() is window.editor
    assert window.table.rowCount() == 40 and window.store is None
    # The stacked editor is laid out after the welcome page is replaced.
    # Wait for its layout and deferred map fit before measuring or capturing it.
    QApplication.processEvents()
    QApplication.processEvents()
    assert window.project_bar.values[0].text() == "40"

    image = target / "synthetic-georeferenced.tif"
    with rasterio.open(
        image,
        "w",
        driver="GTiff",
        width=100,
        height=100,
        count=3,
        dtype="uint8",
        crs="EPSG:32650",
        transform=from_origin(500000, 4000000, 1, 1),
    ) as ds:
        ds.write(np.full((3, 100, 100), 150, dtype="uint8"))
    ref = inspect_image(str(image))
    preview, transform = read_preview(ref, max_size=50)
    assert preview.shape == (50, 50, 4)
    p = Project(name="原生桌面验收 · A/B 分区", boundary=box(0, 0, 50, 20).wkt)
    a = Region("A 双行区", box(0, 0, 20, 10).wkt, parameters=LayoutParameters(5, 0.5, 2), machine_spacing=0.5)
    b = Region(
        "B 四行区",
        box(25, 0, 50, 20).wkt,
        parameters=LayoutParameters(4, 0.6, 4, 1, 0.5, 1, 0),
        machine_spacing=0.6,
        port_count=4,
    )
    p.regions = [a, b]
    for r in list(p.regions):
        new, changes = generate_layout(p, r.uid)
        apply_layout(p, new, changes)
    assert len(p.regions[0].plots) == 40
    for r in p.regions:
        for plot in r.plots:
            plot.material = {
                "entry_uid": plot.uid,
                "name": f"材料 {plot.number:04}",
                "material_id": f"{plot.number:06}",
                "fields": {"自定义": "保留"},
            }
    events = generate_plan_from_layout(p)
    path = target / "roundtrip.sqlite"
    with ProjectStore(path) as store:
        store.save(p)
        assert store.load().to_dict() == p.to_dict()
    export_workbook(p, target / "native-sowing.xlsx")
    window.project = p
    window.selected_uid = p.regions[0].uid
    window.refresh(True)
    window.render_map(target / "layout.png", target / "layout.pdf")
    QApplication.processEvents()
    QApplication.processEvents()
    if window.project_bar.metrics.isVisible():
        for value in window.project_bar.values:
            assert value.width() >= value.fontMetrics().horizontalAdvance(value.text())
    window.grab().save(str(target / "native-window.png"))
    large = Project(boundary=box(0, 0, 100, 100).wkt)
    large.regions = [
        Region("性能", large.boundary, parameters=LayoutParameters(5, 0.5, 2), machine_spacing=0.5)
    ]
    started = time.perf_counter()
    new, changes = generate_layout(large, large.regions[0].uid)
    apply_layout(large, new, changes)
    elapsed = time.perf_counter() - started
    assert len(large.all_plots()) == 2000
    started = time.perf_counter()
    window.project = large
    window.refresh(True)
    refresh_elapsed = time.perf_counter() - started
    started = time.perf_counter()
    export_workbook(large, target / "2000-plots.xlsx")
    export_elapsed = time.perf_counter() - started
    # Exercise the optional rectangular path in the actual frozen application.
    # A successful map export alone says nothing about pandas availability.
    from contextlib import closing

    from openpyxl import load_workbook

    from machine_sow.excel_io import save_workbook
    from machine_sow.materials import read_material_file
    from machine_sow.plan import generate_plan

    material_file = target / "materials.csv"
    material_file.write_text("田间编号,材料名称\n2,=001\n1,0001\n", encoding="utf-8-sig")
    rectangular = generate_plan(
        length=1,
        width=2,
        field_start="左上",
        machine_start="左上",
        material_df=read_material_file(material_file),
        material_mode="by_field_id",
        material_name_col="材料名称",
        field_id_col="田间编号",
    )
    legacy = save_workbook(rectangular, target / "rectangular.xlsx")
    with closing(load_workbook(legacy, read_only=True)) as workbook:
        sheet = workbook["材料地图"]
        if (len(workbook.sheetnames), sheet["B2"].value, sheet["C2"].value, sheet["C2"].data_type) != (
            9,
            "0001",
            "=001",
            "s",
        ):
            raise ValueError("矩形机播材料文本或工作表校验失败。")
    # Verify the new dialogs, comparison engine, design and exported plot links
    # together in the packaged runtime without touching the standard examples.
    from machine_sow.planning.layout_dialog import LayoutComparisonDialog
    from machine_sow.planning.layout_options import compare_layouts
    from machine_sow.planning.trial_dialog import TrialDesignDialog

    window.project = p
    window.selected_uid = a.uid
    window.refresh()
    comparison = compare_layouts(p, a.uid)
    choices = LayoutComparisonDialog(p, comparison, window)
    assert choices.selected_option.plots >= 40
    choices.reject()
    trial_file = target / "trial.csv"
    trial_file.write_text("材料编号,材料名称\nCK,对照\n001,示例甲\n002,示例乙\n", encoding="utf-8-sig")
    dialog = TrialDesignDialog(window)
    dialog.load_source(trial_file)
    dialog.set_site(a.uid, "甲点")
    dialog.set_site(b.uid, "乙点")
    dialog.set_control(2, 1)
    dialog.set_missing(b.uid, 4)
    if not dialog.preview():
        raise ValueError(dialog.status.text())
    designed = dialog.plan.project
    dialog.reject()
    export_workbook(designed, target / "trial.xlsx")
    with closing(load_workbook(target / "trial.xlsx", read_only=True)) as workbook:
        sheet = workbook["田间试验设计"]
        records = sheet.values
        columns = next(records)
        rows = [dict(zip(columns, record)) for record in records]
        assert len(workbook.sheetnames) == 10 and len(rows) == 12
        assert sum(r["安排状态"] == "缺种预留" for r in rows) == 2
        assert sum(r["区组内位置"] == 1 and r["对照"] == "是" for r in rows) == 4
    return {
        "layout_candidates_tested": comparison.tested,
        "trial_positions": len(rows),
        "rectangular_workbook_verified": True,
        "version": __version__,
        "welcome_example_plots": 40,
        "frozen": bool(getattr(sys, "frozen", False)),
        "A_plots": 40,
        "A_planting_rows": 80,
        "AB_sowing_events": len(events),
        "geotiff_preview_shape": list(preview.shape),
        "performance_plots": 2000,
        "layout_seconds": elapsed,
        "native_refresh_seconds": refresh_elapsed,
        "export_seconds": export_elapsed,
        "network_required": False,
        "clean_machine_test": False,
        "real_imagery_accuracy_verified": False,
    }


if __name__ == "__main__":
    raise SystemExit(main())
