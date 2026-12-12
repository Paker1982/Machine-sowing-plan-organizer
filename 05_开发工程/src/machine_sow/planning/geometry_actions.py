"""Map geometry, imagery and calibration commands for the main window."""

from __future__ import annotations

import logging
import math
from pathlib import Path

from affine import Affine
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)
from shapely import affinity, from_wkt
from shapely.geometry import box

from .geometry import Cancelled, polygon, record_layout_change, validate_regions
from .imagery import (
    calibrate_control_points,
    calibrate_distance,
    inspect_image,
    parse_control_points,
    read_preview,
)
from .models import Region, uid
from .store import checksum


class TileSignals(QObject):
    finished = Signal(object)


class TileRead(QRunnable):
    def __init__(self, reference, bounds, key, generation):
        super().__init__()
        self.reference = dict(reference, transform=tuple(reference["transform"]))
        self.bounds = bounds
        self.key = key
        self.generation = generation
        self.signals = TileSignals()

    def run(self):
        result = None
        try:
            result = read_preview(self.reference, self.bounds, max_size=1600)
        except (ValueError, OSError):
            pass
        except Exception:
            logging.getLogger(__name__).exception("Failed to decode the map viewport")
        self.signals.finished.emit(result)


class GeometryActionsMixin:
    """Commands that create or edit field, region, exclusion and image geometry."""

    def draw(self, mode):
        if mode != "field" and not self.project.boundary:
            self.error("请先画田界或建立矩形田块。")
            return
        self.tabs.setCurrentIndex(0)
        self.canvas.set_mode(mode)
        self.canvas.setFocus()

    def back_point(self):
        if self.canvas.points:
            self.canvas.points.pop()
            self.canvas.draw_preview()

    def _commit_geometry(self, candidate, *, selection=None):
        validate_regions(candidate)
        self.checkpoint()
        candidate.revision = self.project.revision
        candidate.published = False
        self.project = candidate
        if selection is not None:
            self.selected_uid = selection
        self.refresh()

    def accept_polygon(self, mode, points):
        try:
            wkt = polygon(points)
            selection = None
            candidate = self.project.clone()
            if mode == "field":
                if any(r.locked for r in candidate.regions):
                    raise ValueError("修改田界前请解锁相关分区。")
                candidate.boundary = wkt
                for r in candidate.regions:
                    r.stale = True
            elif mode == "region":
                name, ok = QInputDialog.getText(
                    self,
                    "新建分区",
                    "分区名称",
                    text=chr(65 + len(candidate.regions))
                    if len(candidate.regions) < 26
                    else f"区{len(candidate.regions) + 1}",
                )
                if not ok:
                    return
                if not name.strip() or any(r.name == name.strip() for r in candidate.regions):
                    raise ValueError("分区名称不能为空或重复。")
                region = Region(name.strip(), wkt)
                selection = region.uid
                candidate.regions.append(region)
                if self.pending:
                    # Reject bad geometry before committing the current form.
                    validate_regions(candidate)
                    if not self.apply_parameters():
                        return
                    candidate = self.project.clone()
                    candidate.regions.append(region)
            else:
                affected = [r for r in candidate.regions if from_wkt(r.boundary).intersects(from_wkt(wkt))]
                if any(r.locked for r in affected):
                    raise ValueError("预留区影响已锁定分区，请先解锁。")
                candidate.exclusions.append({"uid": uid(), "kind": mode, "geometry": wkt})
                for r in affected:
                    r.stale = True
            self._commit_geometry(candidate, selection=selection)
        except Exception as exc:
            self.error(exc)

    def rectangle(self):
        if self.project.boundary:
            self.error("当前已有田界。可编辑节点；需要另一块田时请新建项目。")
            return
        length, ok = QInputDialog.getDouble(self, "矩形田块", "沿 +X 长度（米）", 20, 0.01, 100000, 3)
        if not ok:
            return
        width, ok = QInputDialog.getDouble(self, "矩形田块", "沿 +Y 宽度（米）", 10, 0.01, 100000, 3)
        if not ok:
            return
        if self.project.image and not self.project.scale_ready:
            self.error("底图尚未标定，请先标定或新建无图项目。")
            return
        x, y = 0, 0
        if self.project.image:
            from .imagery import image_polygon

            x, y, _, _ = image_polygon(self.project.image).bounds
        self.checkpoint()
        self.project.boundary = box(x, y, x + length, y + width).wkt
        self.refresh(True)

    def region_from_field(self):
        if not self.project.boundary:
            self.error("请先创建田块。")
            return
        self.accept_polygon("region", list(from_wkt(self.project.boundary).exterior.coords))

    def rename_region(self):
        r = self.region()
        if not r:
            return
        name, ok = QInputDialog.getText(self, "重命名", "分区名称", text=r.name)
        if ok and name.strip():
            if any(q.uid != r.uid and q.name == name.strip() for q in self.project.regions):
                self.error("分区名称重复。")
                return
            self.checkpoint()
            r.name = name.strip()
            self.refresh(layout_changed=False, appearance_region=r)

    def delete_region(self):
        r = self.region()
        if not r:
            return
        if r.locked:
            self.error("请先解锁。")
            return
        if (
            QMessageBox.question(
                self,
                "删除分区",
                f"删除 {r.name} 的 {len(r.plots)} 个小区？已分配材料会转到未安排列表，可撤销。",
            )
            != QMessageBox.Yes
        ):
            return
        self.checkpoint()
        record_layout_change(self.project, r.uid, added=0, removed=len(r.plots))
        self.project.unassigned.extend(
            {**p.material, "reason": "删除分区", "removed_plot_uid": p.uid, "removed_plot_number": p.number}
            for p in r.plots
            if p.material
        )
        self.project.regions.remove(r)
        self.refresh()

    def lock_region(self, locked):
        if self.loading or not self.region():
            return
        if locked and self.pending and not self.apply_parameters():
            self.loading = True
            self.locked.setChecked(False)
            self.loading = False
            return
        self.checkpoint()
        self.region().locked = locked
        self.refresh(layout_changed=False)

    def edit_nodes(self):
        r = self.region()
        if r:
            if r.locked:
                self.error("请先解锁。")
                return
            self.canvas.edit_polygon(r.uid, r.boundary)
        elif self.project.boundary:
            self.canvas.edit_polygon("field", self.project.boundary)

    def edit_field(self):
        if any(r.locked for r in self.project.regions):
            self.error("修改田界前请解锁分区。")
            return
        if self.project.boundary:
            self.canvas.edit_polygon("field", self.project.boundary)

    def edit_exclusion(self):
        index = self.exclusions.currentRow()
        if index >= 0:
            e = self.project.exclusions[index]
            self.tabs.setCurrentWidget(self.canvas)
            self.canvas.edit_polygon(e["uid"], e["geometry"])
            self.canvas.setFocus()

    def accept_edit(self, key, points):
        try:
            candidate = self.project.clone()
            wkt = polygon(points)
            if key == "field":
                if any(r.locked for r in candidate.regions):
                    raise ValueError("请先解锁分区。")
                candidate.boundary = wkt
                for r in candidate.regions:
                    r.stale = True
            else:
                region = next((r for r in candidate.regions if r.uid == key), None)
                if region:
                    if region.locked:
                        raise ValueError("请先解锁。")
                    region.boundary = wkt
                    region.stale = True
                else:
                    e = next(e for e in candidate.exclusions if e["uid"] == key)
                    for r in candidate.regions:
                        if from_wkt(r.boundary).intersects(from_wkt(e["geometry"])) or from_wkt(
                            r.boundary
                        ).intersects(from_wkt(wkt)):
                            if r.locked:
                                raise ValueError("此编辑影响锁定分区，请先解锁。")
                            r.stale = True
                    e["geometry"] = wkt
            self._commit_geometry(candidate)
        except Exception as exc:
            self.error(exc)
            self.refresh()

    def delete_exclusion(self):
        index = self.exclusions.currentRow()
        if index < 0:
            return
        e = self.project.exclusions[index]
        affected = [
            r for r in self.project.regions if from_wkt(r.boundary).intersects(from_wkt(e["geometry"]))
        ]
        if any(r.locked for r in affected):
            self.error("请先解锁受影响的分区。")
            return
        self.checkpoint()
        self.project.exclusions.pop(index)
        for r in affected:
            r.stale = True
        self.refresh()

    def load_image(self):
        if self.project.boundary:
            self.error("请在绘制田界前载入底图；已有项目可使用“重新定位缺失底图”。")
            return
        path, _ = QFileDialog.getOpenFileName(self, "载入影像", "", "影像 (*.tif *.tiff *.jpg *.jpeg *.png)")
        if not path:
            return

        def work(stop):
            ref = inspect_image(path)
            pixels, t = read_preview(ref)
            if stop():
                raise Cancelled("载入已取消。")
            return ref, pixels, t

        def done(result):
            ref, pixels, t = result
            self.checkpoint()
            self.project.image = ref
            self.project.crs = ref["working_crs"]
            self.project.scale_ready = bool(ref["source_crs"])
            self.project.coordinate_source = ref["calibration"] or "普通图片，尺度未标定"
            self.canvas.set_image(pixels, t)
            self.refresh(True)

        self.run_task("读取影像元数据与缩略图…", work, done)

    def schedule_tile(self):
        self._tile_generation += 1
        self.tile_timer.start()

    def _tile_key(self):
        ref = self.project.image
        if not ref:
            return None
        rect = self.canvas.mapToScene(self.canvas.viewport().rect()).boundingRect()
        bounds = (rect.left(), rect.top(), rect.right(), rect.bottom())
        # Saving rehydrates this descriptor and can relocate byte-identical attachments.
        source = ("sha256", ref["sha256"]) if ref.get("sha256") else ("path", ref["path"])
        return (
            self.project.uid,
            source,
            ref.get("source_crs"),
            ref.get("working_crs"),
            tuple(ref["transform"]),
            bounds,
        )

    def reload_tile(self):
        if self.thread or not self.project.image:
            return
        if self._tile_request is not None:
            self._tile_queued = True
            return
        key = self._tile_key()
        if self.canvas.tile is not None and key == self._last_tile:
            return
        task = TileRead(self.project.image, key[-1], key, self._tile_generation)
        task.signals.finished.connect(self.tile_read_finished, Qt.QueuedConnection)
        self._tile_request = task
        QThreadPool.globalInstance().start(task)

    @Slot(object)
    def tile_read_finished(self, result):
        task = self._tile_request
        self._tile_request = None
        queued = self._tile_queued
        if task.generation == self._tile_generation:
            current = self._tile_key()
            if current is not None and current[0] == task.key[0]:
                if current != task.key:
                    # A legacy image can acquire its first checksum during save.
                    # A changed calibration or bounds also needs fresh pixels.
                    queued = True
                elif result is not None:
                    self.canvas.set_image(*result, tile=True)
                    self._last_tile = current
                elif self.project.image["path"] != task.reference["path"]:
                    queued = True
        self._tile_queued = False
        if queued and not self.tile_timer.isActive():
            self.reload_tile()

    def accept_pair(self, mode, points):
        a, b = points
        distance = math.dist(a, b)
        if mode == "measure":
            QMessageBox.information(
                self,
                "测距",
                f"{distance:.3f} {'米' if self.project.scale_ready else '像素参照单位（未标定）'}",
            )
            return
        if mode == "direction":
            if not self.editable_region():
                return
            if distance == 0:
                self.error("设置方向的两个点不能重合。")
                return
            self.inputs["angle"].setValue(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
            return
        if not self.project.image:
            self.error("请先载入普通图片。")
            return
        if self.project.image.get("source_crs"):
            self.error("当前 GeoTIFF 已有地理参照；不要用两点估算覆盖其坐标。")
            return
        real, ok = QInputDialog.getDouble(self, "实际距离", "两点之间实测距离（米）", 0, 0.001, 100000, 3)
        if not ok:
            return
        angle, ok = QInputDialog.getDouble(
            self, "方向", "两点连线相对项目 +X 方向的角度（度，逆时针）", 0, -360, 360, 3
        )
        if not ok:
            return
        inverse = ~Affine(*self.project.image["transform"])
        try:
            self.apply_reference(
                calibrate_distance(self.project.image, inverse * tuple(a), inverse * tuple(b), real, angle)
            )
        except Exception as exc:
            self.error(exc)

    def control_points(self):
        if not self.project.image:
            self.error("请先载入图片。")
            return
        if self.project.image.get("source_crs"):
            self.error("GeoTIFF 已带地理参照；控制点配准用于无地理参照的图片。")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("控制点仿射配准")
        dialog.resize(650, 450)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            QLabel(
                "每行：原图像素 x,y,目标 X,Y（逗号分隔）。至少三个非共线点。\n经纬度时 X=经度、Y=纬度；空坐标系表示目标值已是局部米。"
            )
        )
        crs = QLineEdit()
        crs.setPlaceholderText("例如 EPSG:4326 或 EPSG:32650；局部米制留空")
        layout.addWidget(crs)
        editor = QPlainTextEdit()
        editor.setPlaceholderText("0,0,0,20\n1000,0,20,20\n0,1000,0,0")
        layout.addWidget(editor)
        button = QPushButton("导入控制点 CSV（可带一行表头）")
        layout.addWidget(button)

        def read_csv():
            path, _ = QFileDialog.getOpenFileName(dialog, "选择控制点", "", "CSV (*.csv)")
            if path:
                try:
                    editor.setPlainText(Path(path).read_text(encoding="utf-8-sig"))
                except Exception as exc:
                    self.error(exc)

        button.clicked.connect(read_csv)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        try:
            points = parse_control_points(editor.toPlainText())
            ref = calibrate_control_points(self.project.image, points, crs.text().strip() or None)
            message = (
                f"拟合 RMSE：{ref['rmse_m']:.6f} 米\n各点残差："
                + ", ".join(f"{v:.4f}" for v in ref["residuals_m"])
                + "\n"
                + ref["calibration"]
                + "\n是否应用？"
            )
            if QMessageBox.question(self, "配准检查", message) == QMessageBox.Yes:
                self.apply_reference(ref)
        except Exception as exc:
            self.error(exc)

    def apply_reference(self, reference):
        if any(r.locked for r in self.project.regions):
            raise ValueError("改变尺度前请解锁分区。")
        if self.project.all_plots():
            if (
                QMessageBox.question(
                    self, "尺度变化", "尺度变化后所有分区须重算，原小区及材料保留到确认重算时。是否继续？"
                )
                != QMessageBox.Yes
            ):
                return
        old = Affine(*self.project.image["transform"])
        new = Affine(*reference["transform"])
        mapping = new * (~old)
        coeff = [mapping.a, mapping.b, mapping.d, mapping.e, mapping.c, mapping.f]
        candidate = self.project.clone()
        if candidate.boundary:
            candidate.boundary = affinity.affine_transform(from_wkt(candidate.boundary), coeff).wkt
        for r in candidate.regions:
            r.boundary = affinity.affine_transform(from_wkt(r.boundary), coeff).wkt
            r.stale = True
            # Keep old plot geometry until recalculation so changed physical positions get new IDs.
        for e in candidate.exclusions:
            e["geometry"] = affinity.affine_transform(from_wkt(e["geometry"]), coeff).wkt
        candidate.image = reference
        candidate.crs = reference.get("working_crs")
        candidate.scale_ready = True
        candidate.coordinate_source = reference["calibration"]
        pixels, t = read_preview(reference)
        self.checkpoint()
        candidate.revision = self.project.revision
        candidate.published = False
        self.project = candidate
        if self.canvas.tile:
            self.canvas.scene().removeItem(self.canvas.tile)
            self.canvas.tile = None
        self.canvas.set_image(pixels, t)
        self.refresh(True)

    def relocate_image(self):
        if not self.project.image:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "定位同一底图", "", "影像 (*.tif *.tiff *.jpg *.jpeg *.png)"
        )
        if not path:
            return
        try:
            old = self.project.image
            expected = old.get("sha256")
            if not expected and Path(old["path"]).exists():
                expected = checksum(Path(old["path"]))
            if expected and checksum(Path(path)) != expected:
                raise ValueError("此文件与原始底图校验值不同，不能直接替换。请在新项目重新标定。")
            reference = {**old, "path": path}
            pixels, t = read_preview(reference)
            self.checkpoint()
            self.project.image = reference
            self.canvas.set_image(pixels, t)
            self.refresh(True)
        except Exception as exc:
            self.error(exc)
