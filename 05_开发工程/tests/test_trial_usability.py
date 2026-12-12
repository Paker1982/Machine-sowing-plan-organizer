"""Visible guidance and feedback during field trial editing."""

import pytest
from PySide6.QtCore import Qt
from shapely.geometry import box

from machine_sow.planning.app import MainWindow
from machine_sow.planning.geometry import apply_layout, generate_layout
from machine_sow.planning.models import LayoutParameters, Project, Region
from machine_sow.planning.trial_dialog import TrialDesignDialog


@pytest.fixture
def trial(qtbot, tmp_path):
    project = Project(boundary=box(0, 0, 20, 10).wkt)
    for i, name in enumerate(("鹤壁", "济南")):
        region = Region(
            name,
            box(10 * i, 0, 10 * (i + 1), 10).wkt,
            parameters=LayoutParameters(5, 0.5, 2),
            machine_spacing=0.5,
        )
        project.regions.append(region)
        apply_layout(project, *generate_layout(project, region.uid))
    path = tmp_path / "试验.csv"
    path.write_text("材料名称,材料编号\n" + "".join(f"材料{i},{i:03}\n" for i in range(1, 9)))
    window = MainWindow()
    qtbot.addWidget(window)
    window.project = project
    window.refresh()
    dialog = TrialDesignDialog(window)
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, path, project.regions


def test_trial_steps_and_editing_invalidate_preview(trial):
    dialog, path, (a, b) = trial
    assert dialog.empty.isVisible() and not dialog.materials.isVisible()
    assert "选择材料" in dialog.step.text()
    assert not dialog.preview_button.isEnabled() and not dialog.tabs.isTabEnabled(1)
    dialog.load_source(path)
    dialog.set_site(a.uid, a.name, False)
    dialog.set_site(b.uid, b.name, False)
    assert "选择地点" in dialog.step.text() and not dialog.preview_button.isEnabled()
    dialog.set_site(b.uid, b.name)
    assert dialog.materials.isVisible() and not dialog.empty.isVisible()
    assert dialog.preview_button.isEnabled() and dialog.preview()
    assert dialog.tabs.isTabEnabled(1) and dialog.apply_button.isEnabled()
    assert "确认预览" in dialog.step.text()
    dialog.set_site(b.uid, "济南北")
    assert "核对设置" in dialog.step.text()
    assert not dialog.tabs.isTabEnabled(1) and not dialog.apply_button.isEnabled()
    assert not dialog.table.rowCount() and dialog.plan is None


def test_capacity_warning_and_textual_control_and_reservation_labels(trial):
    dialog, path, (a, b) = trial
    dialog.load_source(path)
    dialog.set_site(a.uid, a.name)
    dialog.set_site(b.uid, b.name)
    dialog.set_control(2, 1)
    dialog.set_missing(b.uid, 5)
    assert "对照" in dialog.model.index(0, 3).data()
    assert dialog.model.index(0, 3).data(Qt.EditRole) == "1"
    assert dialog.model.index(1, 3).data() == "随机"
    assert dialog.model.index(3, 5).data() == "缺种预留"
    assert not dialog.model.index(3, 4).data()
    assert "余 4 区" in dialog.sites.item(1, 3).text()
    assert "缺种预留 2 区" in dialog.status.text()
    dialog.replicates.setValue(3)
    assert "不足 4 区" in dialog.sites.item(1, 3).text()
    assert "容量不足" in dialog.status.text()
    assert not dialog.preview()
    dialog.replicates.setValue(2)
    assert dialog.preview()
    assert "缺种预留 2 区" in dialog.status.text()
    dialog.set_site(b.uid, b.name, False)
    assert "缺种预留 0 区" in dialog.status.text()
    dialog.set_site(b.uid, b.name)
    assert "缺种预留 2 区" in dialog.status.text()


@pytest.mark.parametrize("width,height", [(880, 620), (1080, 720)])
def test_two_sites_keep_controls_visible_at_compact_and_desktop_sizes(trial, qtbot, width, height):
    dialog, path, regions = trial
    dialog.resize(width, height)
    dialog.load_source(path)
    for region in regions:
        dialog.set_site(region.uid, region.name)
    qtbot.waitUntil(lambda: dialog.materials.viewport().height() >= dialog.materials.rowHeight(0))
    assert dialog.width() <= width and dialog.height() <= height
    assert not dialog.sites.verticalScrollBar().isVisible()
    assert not dialog.materials.horizontalScrollBar().isVisible()
    assert dialog.preview()
    qtbot.waitUntil(lambda: dialog.table.viewport().height() >= dialog.table.rowHeight(0))
    assert dialog.rect().contains(dialog.apply_button.geometry())
    if width >= 1080:
        assert not dialog.table.horizontalScrollBar().isVisible()
