"""Map toolbar: one checked tool at a time, single-key shortcuts on the map, drawing-only commands."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import QComboBox, QLabel, QSizePolicy, QToolBar, QWidget

from .canvas import POLYGON_MODES

# (canvas mode, button text, single-key shortcut on the map, tooltip)
MODE_TOOLS=[
    ("pan","平移/选择","V","拖动平移、滚轮缩放、点击小区查看"),
    ("field","画田界","B","逐点画整块田的外边界"),
    ("region","画分区","R","在田界内画 A/B 等分区，每个分区有独立参数和材料"),
    ("禁种区","禁种区","X","画不能播种的区域"),
    ("道路","道路","D","画道路，分区排列时自动避开"),
    ("地头","地头","H","画地头掉头区"),
    ("nodes:region","编辑分区","E","拖动当前分区的节点"),
    ("nodes:field","编辑田界","",""),
    ("measure","测距","M","依次点击两点，显示距离"),
]


class MapToolbar(QToolBar):
    """Builds the map tools for a main window and keeps the checked tool in sync with the canvas."""

    def __init__(self,window):
        super().__init__("地图工具");self.window=window;canvas=window.canvas
        self.setObjectName("mapToolbar");self.setMovable(False);self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setStyleSheet("QToolBar#mapToolbar QToolButton{padding:4px 8px;margin:1px;border-radius:4px;}"
                           "QToolBar#mapToolbar QToolButton:checked{background:#cfe5da;color:#0f3f35;font-weight:bold;border:1px solid #6fa892;}")
        self.load_action=self._command("载入底图",window.load_image,"载入 GeoTIFF 或普通图片作为底图（须在画田界前）")
        self.rectangle_action=self._command("矩形田块",window.rectangle,"无底图时按长、宽直接建立米制矩形田块")
        self.addSeparator()
        self.group=QActionGroup(self);self.group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self.mode_actions={}
        for key,title,shortcut,tip in MODE_TOOLS:
            action=QAction(title,self);action.setCheckable(True);action.setData(key)
            if shortcut:
                action.setShortcut(QKeySequence(shortcut))
                # Single letters must only fire while the map has focus, never while typing a number.
                action.setShortcutContext(Qt.WidgetWithChildrenShortcut);canvas.addAction(action)
            action.setToolTip(f"{tip}（{shortcut}）" if shortcut and tip else (tip or title))
            action.triggered.connect(lambda checked,k=key:self._choose(k,checked))
            self.group.addAction(action);self.addAction(action);self.mode_actions[key]=action
            if key in ("pan","地头","nodes:field"):self.addSeparator()
        self.finish_action=self._command("完成绘制",lambda:canvas.finish(),"右键或 Enter 也可完成")
        self.back_action=self._command("退一点",window.back_point,"退格键也可退一点")
        self.addSeparator()
        self.fit_action=self._command("适应全图",lambda:canvas.fit_all(),"显示整个田块（F）",shortcut="F",canvas=canvas)
        spacer=QWidget();spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred);self.addWidget(spacer)
        self.addWidget(QLabel("地图标签 "))
        self.label_choice=QComboBox();self.label_choice.addItems(["编号","材料"]);self.addWidget(self.label_choice)
        canvas.modeChanged.connect(self.sync)
        self.sync(canvas.mode)

    def _command(self,title,callback,tip,shortcut=None,canvas=None):
        action=QAction(title,self);action.setToolTip(tip);action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut));action.setShortcutContext(Qt.WidgetWithChildrenShortcut);canvas.addAction(action)
        self.addAction(action);return action

    def _choose(self,key,checked):
        canvas=self.window.canvas
        if key=="pan":canvas.set_mode("pan");return
        if not checked:
            # Re-selecting the active tool (often by its key) must not throw away points already drawn.
            self.sync(canvas.mode);return
        if key=="nodes:region":self.window.edit_nodes()
        elif key=="nodes:field":self.window.edit_field()
        elif key=="measure":canvas.set_mode("measure")
        else:self.window.draw(key)
        # The command may have refused (for example no field yet); show what is really active.
        self.sync(canvas.mode)
        canvas.setFocus()

    def sync(self,mode):
        """Check the action that matches the canvas mode; enable drawing-only commands while drawing."""
        canvas=self.window.canvas
        key=mode
        if mode=="nodes":
            region=self.window.region()
            key="nodes:field" if canvas.edit_key=="field" else ("nodes:region" if region and canvas.edit_key==region.uid else None)
        for action_key,action in self.mode_actions.items():
            action.blockSignals(True);action.setChecked(action_key==key);action.blockSignals(False)
        drawing=mode in POLYGON_MODES
        self.finish_action.setEnabled(drawing or mode=="nodes");self.back_action.setEnabled(drawing)
