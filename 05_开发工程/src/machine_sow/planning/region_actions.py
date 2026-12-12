"""Editing the selected region, its material assignment, and the sowing preview."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import asdict, replace
from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from .dialogs import ImportDialog
from .geometry import apply_layout, block_label, generate_layout
from .materials import allocate, apply_allocation, read_source, record_import_failure
from .models import LayoutParameters
from .sowing import generate_plan_from_layout
from .trial_design import iter_trial_records


def _trial_removal_notice(project, original, candidate):
    """Reservations have no seed assignment, but still occupy trial positions."""
    removed = {
        row["plot"].uid: row["material"]["trial"]["missing"]
        for row in iter_trial_records(replace(project, regions=[original]))
    }
    if not removed:
        return ""
    for plot in candidate.plots:
        removed.pop(plot.uid, None)
    if not removed:
        return ""
    return (
        f"将移除 {len(removed)} 个试验设计位置，其中缺种预留 {sum(removed.values())} 个。"
        "请重新核对试验设计，再定稿。\n"
    )


def allocation_message(region, allocation):
    """Explain whole-region replacement before material positions are changed."""
    incoming = allocation["assignments"]
    previous = [p for p in region.plots if p.material]
    cleared = [p.number for p in previous if p.uid not in incoming]
    lines = [
        f"分区 {region.name} 共 {len(region.plots)} 个小区，本次将分配 {len(incoming)} 个。",
        f"替换已有材料 {len(previous) - len(cleared)} 个，清空原分配 {len(cleared)} 个。",
    ]
    if cleared:
        examples = "、".join(str(n) for n in sorted(cleared)[:8])
        lines.append(f"将清空的小区编号为 {examples}" + (" 等。" if len(cleared) > 8 else "。"))
    reasons = Counter(row["reason"] for row in allocation["unassigned"])
    if reasons:
        lines.append("本次未安排 " + "，".join(f"{reason} {n} 条" for reason, n in reasons.items()) + "。")
    else:
        lines.append("本次未安排 0 条。")
    lines.append("本次会替换整个分区的材料分配，旧分配保存在工程历史中。是否应用？")
    return "\n".join(lines)


class RegionActionsMixin:
    PENDING_MESSAGE = "参数已修改，尚未生效。可点“一键排列当前分区”或先“比较排布方案”。切换分区时也会先应用。地图仍是旧参数的结果。"

    def editable_region(self):
        region = self.region()
        if region is None:
            self.error("请先创建并选择分区。")
        elif region.locked:
            self.error("当前分区已锁定，请先解锁。")
        else:
            return region
        return None

    def populate_parameters(self):
        r = self.region()
        self.pending = False
        self.locked.setEnabled(r is not None)
        self.locked.setChecked(bool(r and r.locked))
        for widget in [
            *self.inputs.values(),
            self.ports,
            self.spacing,
            self.machine_start,
            self.field_start,
            self.field_mode,
        ]:
            widget.setEnabled(bool(r and not r.locked))
        params = r.parameters if r else LayoutParameters()
        for key, widget in self.inputs.items():
            widget.setValue(getattr(params, key))
        self.ports.setCurrentText(str(r.port_count) if r else "2")
        self.spacing.setValue(r.machine_spacing if r else 0.0)
        self.machine_start.setCurrentText(r.machine_start if r else "左上")
        self.field_start.setCurrentText(r.field_start if r else "左上")
        self.field_mode.setCurrentIndex(0 if not r or r.field_mode == "serpentine" else 1)
        self.width_label.setText(f"{params.plot_width:.3f} m")
        # A legacy project can contain more precision than a spin box displays.
        self._exact_values = asdict(params)
        self._displayed_values = {key: widget.value() for key, widget in self.inputs.items()}
        self._displayed_spacing = self.spacing.value()

    def select_region(self, index):
        if self.loading:
            return
        if self.pending and self.region():
            if not self.apply_parameters():
                self.loading = True
                self.regions.setCurrentRow(
                    next(i for i, r in enumerate(self.project.regions) if r.uid == self.selected_uid)
                )
                self.loading = False
                return
        self.selected_uid = self.project.regions[index].uid if index >= 0 else None
        self.loading = True
        self.regions.setCurrentRow(index)
        self.populate_parameters()
        self.loading = False
        if self.canvas.mode == "nodes":
            self.canvas.set_mode("pan")
        self.workflow.update_steps(self.project, self.region(), self.pending, self.dirty)

    def parameters_changed(self, *args):
        if self.loading or not self.region():
            return
        self.pending = True
        self.events.replace([], keep_headers=True)
        width = self.inputs["row_spacing"].value() * self.inputs["rows_per_plot"].value()
        self.width_label.setText(f"{width:.3f} m")
        self.banner.setText(self.PENDING_MESSAGE)
        self.workflow.set_pending(True)
        self.workflow.update_steps(self.project, self.region(), True, self.dirty)

    def region_from_form(self):
        """Read the pending options without editing the project or losing source precision."""
        r = self.region()
        if r is None:
            raise ValueError("请先创建并选择分区。")
        candidate = deepcopy(r)
        if self.pending:
            self._apply_form(candidate, self._read_parameters())
        candidate.parameters.validate()
        return candidate

    def _read_parameters(self):
        params = LayoutParameters(
            **{
                key: self._exact_values[key]
                if widget.value() == self._displayed_values[key]
                else widget.value()
                for key, widget in self.inputs.items()
            }
        )
        params.validate()
        return params

    def _apply_form(self, region, params):
        geometry_changed = params != region.parameters
        region.stale = region.stale or geometry_changed
        region.parameters = params
        region.port_count = int(self.ports.currentText())
        region.machine_start = self.machine_start.currentText()
        if self.spacing.value() != self._displayed_spacing:
            region.machine_spacing = self.spacing.value()
        region.field_start = self.field_start.currentText()
        region.field_mode = "serpentine" if self.field_mode.currentIndex() == 0 else "row_restart"
        return geometry_changed

    def apply_parameters(self):
        r = self.region()
        if not r:
            self.error("请先创建并选择分区。")
            return False
        if not self.pending:
            return True
        if r.locked:
            self.error("当前分区已锁定，请先解锁。")
            return False
        try:
            params = self._read_parameters()
        except ValueError as exc:
            self.error(exc)
            return False
        self.checkpoint()
        geometry_changed = self._apply_form(r, params)
        self.pending = False
        self.refresh(layout_changed=geometry_changed)
        return True

    def compare_layouts(self):
        from .layout_dialog import open_layout_comparison

        open_layout_comparison(self)

    def design_trial(self):
        from .trial_dialog import open_trial_design

        open_trial_design(self)

    def calculate(self):
        if not self.apply_parameters():
            return
        r = self.editable_region()
        if r is None:
            return
        snapshot = self.project.clone()

        def done(result):
            if self.pending or self.project != snapshot:
                self.error("排列期间工程已改变，已保留最新修改，请重新排列。")
                return
            region, changes = result
            notice = _trial_removal_notice(snapshot, r, region) if changes["removed"] else ""
            if changes["removed"] and (notice or any(p.material for p in r.plots)):
                if (
                    QMessageBox.question(
                        self,
                        "确认布局变化",
                        f"保留 {changes['retained']}，新增 {changes['added']}，删除 {changes['removed']} 个小区。\n"
                        f"{notice}{len(changes['unassigned'])} 条材料转入未安排；其余分区保持原样。是否应用？",
                    )
                    != QMessageBox.Yes
                ):
                    return
            self.checkpoint()
            apply_layout(self.project, region, changes)
            self.refresh()

        self.run_task("正在排列完整小区…", lambda stop: generate_layout(snapshot, r.uid, stop), done)

    def import_material(self):
        if not self.apply_parameters():
            return
        r = self.region()
        if r.stale or not r.plots:
            self.error("请先排列当前分区，再导入材料。")
            return
        path, _ = QFileDialog.getOpenFileName(self, "导入材料到 " + r.name, "", "材料 (*.xlsx *.csv)")
        if not path:
            return
        try:
            sheet = None
            if Path(path).suffix.lower() == ".xlsx":
                from openpyxl import load_workbook

                wb = load_workbook(path, read_only=True)
                names = wb.sheetnames
                wb.close()
                if len(names) > 1:
                    sheet, ok = QInputDialog.getItem(self, "材料工作表", "选择工作表", names, editable=False)
                    if not ok:
                        return
            columns, rows, source = read_source(path, sheet)
            dialog = ImportDialog(columns, rows, source, self)
            if dialog.exec() != QDialog.Accepted:
                return
            allocation = allocate(
                self.project,
                r.uid,
                rows,
                source,
                dialog.name.currentText(),
                dialog.identity.currentText() if dialog.identity.currentIndex() else "",
                dialog.number.currentText() if dialog.number.currentIndex() else "",
            )
            if (
                QMessageBox.question(
                    self,
                    "确认材料分配",
                    allocation_message(r, allocation),
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
            self.checkpoint()
            apply_allocation(self.project, r.uid, allocation)
            self.refresh(layout_changed=False, appearance_region=r)
        except Exception as exc:
            self.checkpoint()
            record_import_failure(self.project, r, str(exc))
            self.refresh(layout_changed=False)
            self.error(exc)

    def clear_import_failure(self):
        if self.project.import_state != "failed":
            return
        self.checkpoint()
        self.project.history.append(
            {"event": "withdraw_import_errors", "撤回失败导入": self.project.import_errors}
        )
        self.project.import_state = "loaded" if self.project.sources else "not_requested"
        self.project.import_errors = []
        self.refresh(layout_changed=False)

    def preview_events(self):
        if not self.apply_parameters():
            return
        try:
            records = generate_plan_from_layout(self.project)
            self.events.replace(records)
            counts = Counter(row["状态"] for row in records)
            self.workflow.step_export.note.setText(
                f"全工程共 {len(records)} 条装种记录，播种 {counts['播种']} 行，"
                f"缺种/预留 {counts['缺种/预留']} 行，空口 {counts['空口']} 个。"
                f"另有 {len(self.project.unassigned)} 条未安排材料。"
            )
            self.tabs.setCurrentIndex(2)
        except Exception as exc:
            self.error(exc)

    def block_start(self):
        if not self.apply_parameters():
            return
        r = self.editable_region()
        if r is None:
            return
        if r.stale:
            self.error("请先重新排列当前分区，再设置各作业块起点。")
            return
        keys = sorted({block_label(r, p) for p in r.plots})
        if not keys:
            self.error("请先生成小区。")
            return
        key, ok = QInputDialog.getItem(self, "作业块", "选择作业块", keys, editable=False)
        if not ok:
            return
        value, ok = QInputDialog.getItem(
            self,
            "作业块起点",
            "局部网格中的起点（+X 沿行长；+Y 横跨种植行）",
            ["左上", "右上", "左下", "右下"],
            editable=False,
        )
        if ok:
            self.checkpoint()
            r.block_starts[key] = value
            self.refresh(layout_changed=False)

    def save_template(self):
        if not self.apply_parameters():
            return
        name, ok = QInputDialog.getText(self, "保存模板", "模板名称")
        if ok and name.strip():
            self.checkpoint()
            self.project.templates[name.strip()] = asdict(self.region().parameters)
            self.refresh(layout_changed=False)

    def load_template(self):
        if not self.editable_region():
            return
        if not self.project.templates:
            self.error("当前项目还没有参数模板。")
            return
        name, ok = QInputDialog.getItem(
            self, "套用模板", "模板", list(self.project.templates), editable=False
        )
        if ok:
            self.loading = True
            try:
                for key, value in self.project.templates[name].items():
                    self.inputs[key].setValue(value)
                    self._exact_values[key] = value
                    self._displayed_values[key] = self.inputs[key].value()
            finally:
                self.loading = False
            self.parameters_changed()
