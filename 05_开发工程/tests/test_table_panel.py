"""Navigation never filters the model or changes the order used to load seed."""

import pytest
from PySide6.QtCore import Qt

from machine_sow.planning.app import MainWindow
from machine_sow.planning.sowing import generate_plan_from_layout
from machine_sow.planning.start_panel import example_project


@pytest.fixture
def window(qtbot):
    host = MainWindow()
    qtbot.addWidget(host)
    host.project = example_project()
    for i in (2, 7):
        plot = host.project.regions[0].plots[i]
        plot.material = {"name": f"Seed-{i}", "material_id": f"00{i}", "entry_uid": plot.uid}
    host.refresh()
    host.resize(1280, 800)
    host.show()
    host.tabs.setCurrentWidget(host.plot_panel)
    return host


def visible(table):
    return {name for i, name in enumerate(table.rows.columns) if not table.isColumnHidden(i)}


def test_search_wraps_and_keeps_source_order_and_map_selection(window, qtbot):
    panel = window.plot_panel
    table = window.table
    rows = table.rows.records
    original = window.project.clone()
    uids = [row["小区ID"] for row in rows]
    panel.search.setText(" seed- ")
    assert panel.matches == [2, 7]
    qtbot.keyClick(panel.search, Qt.Key_Return)
    assert table.currentRow() == 2 and panel.counter.text() == "1 / 2"
    assert window.canvas.plot_items[uids[2]].isSelected()
    panel.next_button.click()
    assert table.currentRow() == 7
    qtbot.keyClick(panel.search, Qt.Key_Return)
    assert table.currentRow() == 2
    panel.previous_button.click()
    assert table.currentRow() == 7
    panel.search.clear()
    qtbot.keyClick(panel.search, Qt.Key_Return)
    assert table.currentRow() == 7 and not panel.next_button.isEnabled()
    panel.search.setText("不存在的名称")
    assert panel.counter.text() == "无匹配" and not panel.previous_button.isEnabled()
    assert table.currentRow() == 7 and table.rows.records is rows
    assert [row["小区ID"] for row in rows] == uids
    assert window.project == original and not window.dirty and not window.undo_stack


def test_columns_search_and_site_labels_follow_current_model(window, qtbot):
    panel, table = window.plot_panel, window.table
    original = table.rows
    assert "小区ID" not in visible(table)
    panel.search.setText("002")
    assert panel.matches == [2] and "材料ID" in visible(table)
    panel.search.setText("#1")
    assert len(panel.matches) == 1
    panel.details.setChecked(True)
    assert visible(table) == set(table.rows.columns)
    panel.details.setChecked(False)
    panel.search.setText("济南")
    assert len(panel.matches) == 20
    updated = [
        {**row, "地点": "东站", "重复": 1, "区组内位置": i + 1, "对照": "否", "安排状态": "缺种预留"}
        for i, row in enumerate(original.records[:4])
    ]
    table.replace(updated)
    assert not panel.matches and not panel.next_button.isEnabled()
    assert {"地点", "重复", "区组内位置", "对照", "安排状态"} <= visible(table)
    panel.search.setText("东站")
    assert len(panel.matches) == 4
    assert table.model() is original and table.rows.records == updated
    qtbot.waitUntil(lambda: table.horizontalScrollBar().maximum() == 0)
    window.preview_events()
    window.event_panel.search.setText("东站")
    assert len(window.event_panel.matches) == 8  # two planting rows per plot


def test_preview_action_event_search_and_invalidation(window, qtbot):
    panel, table = window.event_panel, window.events
    window.tabs.setCurrentWidget(panel)
    assert panel.empty.isVisible() and not table.isVisible()
    assert "生成" in panel.action.text()
    expected = generate_plan_from_layout(window.project)
    panel.action.click()
    assert not panel.empty.isVisible() and table.isVisible()
    assert {"本趟序号", "趟数", "投种口", "状态", "材料"} <= visible(table)
    assert not {"项目ID", "起点X_m", "分区ID"} & visible(table)
    qtbot.waitUntil(lambda: table.horizontalScrollBar().maximum() == 0)
    panel.search.setText("002")
    assert len(panel.matches) == 2
    panel.next_button.click()
    assert table.rows.records[table.currentRow()]["材料ID"] == "002"
    panel.details.setChecked(True)
    assert visible(table) == set(expected[0])
    assert table.rows.records == expected
    window.refresh(layout_changed=False)
    assert panel.empty.isVisible() and not panel.matches and not table.rowCount()
    assert table.rows.columns == list(expected[0])
    panel.action.click()
    assert len(panel.matches) == 2 and visible(table) == set(expected[0])
    assert table.rows.records == expected and not window.dirty


@pytest.mark.parametrize("events", [False, True])
def test_double_click_locates_actual_plot_and_ignores_empty_ports(window, events):
    panel = window.plot_panel
    if events:
        window.preview_events()
        panel = window.event_panel
        empty = next(i for i, row in enumerate(window.events.rows.records) if not row["小区ID"])
        window.events.doubleClicked.emit(window.events.rows.index(empty, 3))
        assert window.tabs.currentWidget() is panel
    table = panel.table
    row = next(i for i, record in enumerate(table.rows.records) if record["材料"] == "Seed-7")
    uid = table.rows.records[row]["小区ID"]
    table.doubleClicked.emit(table.rows.index(row, table.rows.columns.index("材料")))
    assert window.tabs.currentWidget() is window.canvas
    assert window.canvas.plot_items[uid].isSelected()
    assert window.table.rows.records[window.table.currentRow()]["小区ID"] == uid


def test_empty_project_has_route_to_map_before_preview(window):
    window.project.regions.clear()
    window.refresh()
    for panel in (window.plot_panel, window.event_panel):
        window.tabs.setCurrentWidget(panel)
        assert panel.empty.isVisible() and "地图" in panel.action.text()
        panel.action.click()
        assert window.tabs.currentWidget() is window.canvas


def test_reserved_planting_can_be_found_without_assigning_seed(window):
    data = window.table.rows.records
    reserved = data[1]
    uid = reserved["小区ID"]
    rows = [{**row, "地点": "东站", "计划材料编号": "", "计划材料": "", "安排状态": ""} for row in data]
    rows[1].update({"计划材料编号": "X08", "计划材料": "缺样08", "安排状态": "缺种预留"})
    window.table.replace(rows)
    window.plot_panel.search.setText("x08")
    assert window.plot_panel.matches == [1]
    window.preview_events()
    for term in ("X08", "缺样08", "缺种预留"):
        window.event_panel.search.setText(term)
        matches = [window.events.rows.records[i] for i in window.event_panel.matches]
        assert len(matches) == 2 and all(row["小区ID"] == uid and not row["材料ID"] for row in matches)
