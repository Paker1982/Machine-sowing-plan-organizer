"""Contextual map controls. Letter shortcuts belong to the focused map only."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QComboBox, QLabel, QMenu, QSizePolicy, QToolBar, QToolButton, QWidget

from .canvas import POLYGON_MODES
from .tool_icons import tool_icon

# (canvas mode, button text, single-key shortcut on the map, tooltip)
MODE_TOOLS = [
    ("pan", "平移/选择", "V", "拖动平移、滚轮缩放、点击小区查看"),
    ("field", "画田界", "B", "逐点画整块田的外边界"),
    ("region", "画分区", "R", "在田界内画 A/B 等分区，每个分区有独立参数和材料"),
    ("禁种区", "禁种区", "X", "画不能播种的区域"),
    ("道路", "道路", "D", "画道路，分区排列时自动避开"),
    ("地头", "地头", "H", "画地头掉头区"),
    ("nodes:region", "编辑分区", "E", "拖动当前分区的节点"),
    ("nodes:field", "编辑田界", "", "拖动田界的节点"),
    ("measure", "测距", "M", "依次点击两点，显示距离"),
]

_STYLE = """
QToolBar#mapToolbar {
    background: white; border: 1px solid #d6e2dd; border-radius: 8px;
    padding: 2px 8px; spacing: 2px;
}
QToolBar#mapToolbar::separator { background: #d6e2dd; width: 1px; margin: 6px; }
QToolBar#mapToolbar QToolButton {
    font-size: 13px; color: #173b34; background: transparent;
    border: 1px solid transparent; border-radius: 6px; padding: 4px 4px;
}
QToolBar#mapToolbar QToolButton:has-menu { padding-right: 14px; }
QToolBar#mapToolbar QToolButton::menu-indicator {
    subcontrol-position: right center; right: 5px; width: 9px; height: 9px;
}
QToolBar#mapToolbar QToolButton:hover { background: #f0f6f3; }
QToolBar#mapToolbar QToolButton:checked, QToolBar#mapToolbar QToolButton:pressed {
    background: #e5f3ed; color: #106b58; border-color: #b7dbcb;
}
QToolBar#mapToolbar QToolButton:focus { border-color: #106b58; }
QToolBar#mapToolbar QLabel { font-size: 13px; color: #49665e; padding: 0 4px; }
QToolBar#mapToolbar QComboBox {
    font-size: 13px; color: #173b34; background: white; padding: 0 8px;
    border: 1px solid #d6e2dd; border-radius: 6px;
}
QToolBar#mapToolbar QComboBox::drop-down { border: none; width: 22px; background: transparent; }
QToolBar#mapToolbar QComboBox:hover, QToolBar#mapToolbar QComboBox:focus { border-color: #106b58; }
"""


class MapToolbar(QToolBar):
    """Keep the selected tool and the drawing controls in sync with the canvas."""

    def __init__(self, window):
        super().__init__("地图工具")
        self.window = window
        canvas = window.canvas
        self.setObjectName("mapToolbar")
        self.setMovable(False)
        self.setFixedHeight(46)
        self.setIconSize(QSize(18, 18))
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.setStyleSheet(_STYLE)

        self.load_action = self._command(
            "image", "载入底图", window.load_image, "载入 GeoTIFF 或普通图片作为底图（须在画田界前）"
        )
        self.rectangle_action = self._command(
            "rectangle", "矩形田块", window.rectangle, "无底图时按长、宽直接建立米制矩形田块"
        )
        self.finish_action = self._command("finish", "完成绘制", canvas.finish, "右键或 Enter 也可完成")
        self.back_action = self._command("back", "退一点", window.back_point, "退格键也可退一点")
        self.cancel_action = self._command(
            "cancel", "取消", self._cancel, "取消当前操作，回到平移/选择（Esc）"
        )
        self.addSeparator()

        self.group = QActionGroup(self)
        self.group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self.mode_actions = {}
        for key, title, shortcut, tip in MODE_TOOLS:
            icon = "edit" if key.startswith("nodes:") else key
            action = QAction(tool_icon(icon), title, self)
            action.setCheckable(True)
            action.setData(key)
            if shortcut:
                self._map_shortcut(action, shortcut)
            action.setToolTip(f"{tip}（{shortcut}）" if shortcut else tip)
            action.triggered.connect(lambda checked, k=key: self._choose(k, checked))
            self.group.addAction(action)
            self.mode_actions[key] = action

        for key in ("pan", "field", "region"):
            self.addAction(self.mode_actions[key])
        self.reserve_button = self._menu(
            "预留区", ("禁种区", "道路", "地头"), "画禁种区（X）、道路（D）或地头（H）"
        )
        self.edit_button = self._menu("编辑", ("nodes:region", "nodes:field"), "编辑分区（E）或田界节点")
        self.addAction(self.mode_actions["measure"])

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.addWidget(spacer)
        self.fit_action = self._command("fit", "适应全图", self._fit, "显示整个田块（F）")
        self._map_shortcut(self.fit_action, "F")
        self.addSeparator()
        self.addWidget(QLabel("地图标签"))
        self.label_choice = QComboBox()
        self.label_choice.setAccessibleName("地图标签")
        self.label_choice.setToolTip("在小区编号与材料名称之间切换")
        self.label_choice.addItems(["编号", "材料"])
        self.label_choice.setFixedSize(78, 30)
        self.addWidget(self.label_choice)
        canvas.modeChanged.connect(self.sync)
        self.sync(canvas.mode)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Keep the label selector reachable even in a narrow split desktop.
        width = event.size().width()
        for action in self.actions():
            button = self.widgetForAction(action)
            if not isinstance(button, QToolButton) or button.menu():
                continue
            if action in (self.mode_actions["pan"], self.mode_actions["measure"], self.fit_action):
                threshold = 1060
            elif action in (self.mode_actions["region"], self.mode_actions["field"], self.cancel_action):
                threshold = 770
            else:
                threshold = 900
            button.setToolButtonStyle(
                Qt.ToolButtonIconOnly if width < threshold else self.toolButtonStyle()
            )

    def _map_shortcut(self, action, letter):
        action.setShortcut(QKeySequence(letter))
        action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        self.window.canvas.addAction(action)

    def _command(self, icon, title, callback, tip):
        action = QAction(tool_icon(icon), title, self)
        action.setToolTip(tip)
        action.triggered.connect(callback)
        self.addAction(action)
        return action

    def _menu(self, title, keys, tip):
        button = QToolButton(self)
        button.setText(title)
        button.setToolTip(tip)
        button.setCheckable(True)
        button.setPopupMode(QToolButton.InstantPopup)
        button.setToolButtonStyle(self.toolButtonStyle())
        button.setIconSize(self.iconSize())
        menu = QMenu(button)
        menu.setToolTipsVisible(True)
        for key in keys:
            menu.addAction(self.mode_actions[key])
        button.setMenu(menu)
        self.addWidget(button)
        return button

    def _fit(self):
        self.window.tabs.setCurrentWidget(self.window.canvas)
        self.window.canvas.fit_all()
        self.window.canvas.setFocus()

    def _cancel(self):
        self.window.canvas.set_mode("pan")
        self.window.canvas.setFocus()

    def _choose(self, key, checked):
        canvas = self.window.canvas
        self.window.tabs.setCurrentWidget(canvas)
        if key == "pan":
            self._cancel()
            return
        if not checked:
            # Re-selecting the same tool must not clear the unfinished polygon.
            self.sync(canvas.mode)
            return
        if key == "nodes:region":
            self.window.edit_nodes()
        elif key == "nodes:field":
            self.window.edit_field()
        elif key == "measure":
            canvas.set_mode("measure")
        else:
            self.window.draw(key)
        # A refused command leaves the previous tool active.
        self.sync(canvas.mode)
        canvas.setFocus()

    def sync(self, mode):
        key = mode
        if mode == "nodes":
            region = self.window.region()
            target = self.window.canvas.edit_key
            key = None
            if target == "field":
                key = "nodes:field"
            elif region and target == region.uid:
                key = "nodes:region"
        for action_key, action in self.mode_actions.items():
            action.setChecked(action_key == key)

        for button, default in ((self.reserve_button, "预留区"), (self.edit_button, "编辑")):
            actions = button.menu().actions()
            active = next((a for a in actions if a.isChecked()), None)
            button.setText(active.text() if active else default)
            button.setIcon((active or actions[0]).icon())
            button.setChecked(active is not None)
        if mode == "nodes" and key is None:
            self.edit_button.setText("编辑节点")
            self.edit_button.setChecked(True)

        # Use the setup area for drawing commands to keep the label switch visible.
        drawing = mode in POLYGON_MODES
        for action in (self.load_action, self.rectangle_action):
            action.setVisible(mode == "pan")
        for action, visible in (
            (self.finish_action, drawing or mode == "nodes"),
            (self.back_action, drawing),
            (self.cancel_action, mode != "pan"),
        ):
            action.setVisible(visible)
            action.setEnabled(visible)
