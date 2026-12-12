"""Side panels of the main window: the region list on the left and the four-step workflow on the right."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QListWidget, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget)

PARAMETER_SPECS=[("row_length","行长 m",0,100000,0),("row_spacing","行距 m",0,1000,0),("rows_per_plot","每小区行数",1,100,2),
                 ("end_gap","行端走道 m",0,10000,0),("side_gap","横向附加走道 m",0,10000,0),("margin","边界退让 m",0,10000,0),
                 ("angle","方向 °（从 +X 逆时针）",-360,360,0),("offset_x","起排纵向偏移 m",-10000,10000,0),("offset_y","起排横向偏移 m",-10000,10000,0)]
CORNERS=["左上","右上","左下","右下"]
STATE_STYLE={"done":("✓","#3d7d63","#d7e8df"),"current":("●","#0f3f35","#6fa892"),"todo":("○","#7a8580","#dde3df")}
PRIMARY_STYLE=("QPushButton{background:#2f7d62;color:white;font-weight:bold;padding:9px;border-radius:5px;border:none;}"
               "QPushButton:hover{background:#286b54;}QPushButton:disabled{background:#a9bdb4;}")
PENDING_STYLE=PRIMARY_STYLE.replace("#2f7d62","#c9771f").replace("#286b54","#ad6519")


def _button(title,callback,layout=None,tip=""):
    button=QPushButton(title);button.clicked.connect(callback)
    if tip:button.setToolTip(tip)
    if layout is not None:layout.addWidget(button)
    return button


def _note():
    label=QLabel();label.setWordWrap(True);label.setTextFormat(Qt.PlainText)
    label.setStyleSheet("color:#4d5b55;");label.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred);return label


class StepSection(QFrame):
    """A numbered, collapsible workflow step whose header shows done / current / to-do."""

    def __init__(self,number,title):
        super().__init__();self.number=number;self.title=title;self.state="todo";self._user_toggled=False
        self.setObjectName("step");outer=QVBoxLayout(self);outer.setContentsMargins(8,6,8,8);outer.setSpacing(6)
        self.header=QToolButton();self.header.setCheckable(True);self.header.setChecked(True)
        self.header.setToolButtonStyle(Qt.ToolButtonTextBesideIcon);self.header.setArrowType(Qt.DownArrow)
        self.header.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed);self.header.setStyleSheet("QToolButton{border:none;font-weight:bold;text-align:left;}")
        self.header.clicked.connect(self._clicked);outer.addWidget(self.header)
        self.note=_note();outer.addWidget(self.note)
        self.body_widget=QWidget();self.body=QVBoxLayout(self.body_widget);self.body.setContentsMargins(0,0,0,0);self.body.setSpacing(6)
        outer.addWidget(self.body_widget);self.set_state("todo","")

    def _clicked(self,checked):
        self._user_toggled=True;self.expand(checked)

    def expand(self,expanded):
        self.header.setChecked(expanded);self.header.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        self.body_widget.setVisible(expanded)

    def set_state(self,state,note):
        mark,color,border=STATE_STYLE[state]
        if state=="done" and self.state!="done" and not self._user_toggled and self.number==1:self.expand(False)
        if state!="done" and self.state=="done" and not self._user_toggled:self.expand(True)
        self.state=state
        self.header.setText(f"{mark} {self.number}  {self.title}")
        self.header.setStyleSheet(f"QToolButton{{border:none;font-weight:bold;text-align:left;color:{color};}}")
        background="#f3f8f5" if state=="current" else "transparent"
        self.setStyleSheet(f"#step{{border:1px solid {border};border-radius:6px;background:{background};}}")
        self.note.setText(note);self.note.setVisible(bool(note))


class RegionPanel(QWidget):
    """Left column: regions with their own parameters and materials, plus reserved areas."""

    def __init__(self,window):
        super().__init__();layout=QVBoxLayout(self)
        layout.addWidget(QLabel("分区 · 独立参数与材料"))
        self.regions=QListWidget();self.regions.currentRowChanged.connect(window.select_region);layout.addWidget(self.regions)
        _button("整个田块作为分区",window.region_from_field,layout)
        row=QHBoxLayout();layout.addLayout(row)
        _button("重命名",window.rename_region,row,"重命名当前分区");_button("删除",window.delete_region,row,"删除当前分区（可撤销）")
        self.locked=QCheckBox("锁定当前分区");self.locked.toggled.connect(window.lock_region);layout.addWidget(self.locked)
        layout.addWidget(QLabel("禁种区 / 道路 / 地头"));self.exclusions=QListWidget();layout.addWidget(self.exclusions)
        row=QHBoxLayout();layout.addLayout(row)
        _button("编辑所选",window.edit_exclusion,row,"拖动所选预留区的节点");_button("删除所选",window.delete_exclusion,row,"删除所选预留区（可撤销）")


class WorkflowPanel(QWidget):
    """Right column: four steps in a scroll area, with the main commands pinned below it."""

    def __init__(self,window):
        super().__init__();outer=QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(6)
        content=QWidget();rl=QVBoxLayout(content);rl.setContentsMargins(4,4,4,4);rl.setSpacing(8)

        # 1 Field and coordinates
        self.step_field=StepSection(1,"田块与坐标");rl.addWidget(self.step_field);body=self.step_field.body
        row=QHBoxLayout();body.addLayout(row)
        _button("载入底图",window.load_image,row,"须在画田界前载入");_button("矩形田块",window.rectangle,row,"无底图时直接建立米制矩形")
        _button("画田界",lambda:window.draw("field"),row,"在地图上逐点画田界（B）")
        self.coordinate_label=_note();self.coordinate_label.setStyleSheet("");body.addWidget(self.coordinate_label)
        grid=QGridLayout();body.addLayout(grid)
        grid.addWidget(_button("两点尺度标定",lambda:window.canvas.set_mode("scale")),0,0)
        grid.addWidget(_button("控制点配准",window.control_points),0,1)
        grid.addWidget(_button("重新定位底图",window.relocate_image,tip="底图文件移动后，选择同一文件重新关联"),1,0)
        self.coordinate_button=_button("坐标详情",window.coordinate_details,tip="查看完整坐标定义");grid.addWidget(self.coordinate_button,1,1)

        # 2 Region parameters
        self.step_params=StepSection(2,"分区参数");rl.addWidget(self.step_params);body=self.step_params.body
        form=QFormLayout();form.setRowWrapPolicy(QFormLayout.WrapLongRows);body.addLayout(form);self.inputs={}
        for key,label,minimum,maximum,value in PARAMETER_SPECS:
            spin=QSpinBox() if key=="rows_per_plot" else QDoubleSpinBox()
            spin.setRange(minimum,maximum);spin.setValue(value)
            if isinstance(spin,QDoubleSpinBox):spin.setDecimals(3);spin.setSingleStep(.1)
            spin.valueChanged.connect(window.parameters_changed);form.addRow(label,spin);self.inputs[key]=spin
        self.width_label=QLabel();form.addRow("小区占地宽度",self.width_label)
        self.ports=QComboBox();self.ports.addItems(["2","4"]);self.ports.currentIndexChanged.connect(window.parameters_changed);form.addRow("机具投种口",self.ports)
        self.spacing=QDoubleSpinBox();self.spacing.setRange(0,1000);self.spacing.setDecimals(3);self.spacing.valueChanged.connect(window.parameters_changed);form.addRow("机具实际行距 m",self.spacing)
        self.machine_start=QComboBox();self.machine_start.addItems(CORNERS);self.machine_start.currentIndexChanged.connect(window.parameters_changed);form.addRow("机播起点（局部网格）",self.machine_start)
        self.field_start=QComboBox();self.field_start.addItems(CORNERS);self.field_start.currentIndexChanged.connect(window.parameters_changed);form.addRow("新增小区编号起点",self.field_start)
        self.field_mode=QComboBox();self.field_mode.addItems(["蛇形","单向逐行"]);self.field_mode.currentIndexChanged.connect(window.parameters_changed);form.addRow("新增小区编号方式",self.field_mode)
        _button("图上两点设置方向",lambda:window.canvas.set_mode("direction"),body,"点两点，把连线角度填入方向")
        row=QHBoxLayout();body.addLayout(row)
        _button("保存为模板",window.save_template,row,"把当前分区参数存为本项目模板");_button("套用模板",window.load_template,row)
        _button("设置各作业块起点",window.block_start,body)
        self.compare_button = _button(
            "比较排布方案", window.compare_layouts, body, "试算多种方向和偏移，选中方案确认后才应用"
        )

        # 3 Materials
        self.step_material=StepSection(3,"材料");rl.addWidget(self.step_material);body=self.step_material.body
        _button("导入材料到当前分区",window.import_material,body,"Excel 或 CSV；每小区一份材料")
        self.trial_button = _button(
            "田间试验设计", window.design_trial, body, "从一份清单为多个分区安排重复、固定对照和缺种预留"
        )
        self.clear_failure_button=_button("撤回失败的导入状态",window.clear_import_failure,body);self.clear_failure_button.hide()

        # 4 Check and export
        self.step_export=StepSection(4,"检查与导出");rl.addWidget(self.step_export);body=self.step_export.body
        _button("预览装种顺序",window.preview_events,body,"在中间“装种顺序预览”页查看")
        rl.addStretch()

        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setWidget(content);self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff);outer.addWidget(self.scroll,1)

        # Pinned actions: the two commands every session ends with stay visible at any window height.
        bar=QFrame();bar.setObjectName("actionBar");bar.setStyleSheet("#actionBar{border-top:1px solid #d5ddd8;}")
        bl=QVBoxLayout(bar);bl.setContentsMargins(4,8,4,4);bl.setSpacing(6)
        self.pending_hint=QLabel("参数已修改，可先比较方案或直接排列");self.pending_hint.setWordWrap(True)
        self.pending_hint.setStyleSheet("color:#a35a12;");self.pending_hint.hide();bl.addWidget(self.pending_hint)
        self.calculate_button=_button("一键排列当前分区",window.calculate,bl,"应用参数并排列当前分区的完整小区")
        self.calculate_button.setStyleSheet(PRIMARY_STYLE)
        self.export_button=_button("导出定稿结果",window.export_results,bl,"保存工程并导出装种表、坐标、规划图")
        outer.addWidget(bar)

    def set_pending(self,pending):
        self.pending_hint.setVisible(pending);self.calculate_button.setStyleSheet(PENDING_STYLE if pending else PRIMARY_STYLE)

    def update_steps(self,project,region,pending,dirty):
        """Mark each step done / current / to-do from the project state and write one line of status."""
        plots=region.plots if region else []
        assigned=sum(1 for p in plots if p.material)
        done=[bool(project.boundary and project.scale_ready),
              bool(region and plots and not region.stale and not pending),
              bool(plots and assigned==len(plots) and project.import_state != "failed"),
              bool(project.published and not dirty and not pending)]
        current=next((i for i,d in enumerate(done) if not d),None)
        field_note = "已有田界。" if project.boundary else "先载入底图并标定，或直接建立矩形田块。"
        if not project.scale_ready:
            field_note = "请先完成底图尺度标定或控制点配准。"
        notes=[field_note,
               (f"当前分区：{region.name}"+("（已锁定）" if region.locked else "")+(" · 待重算" if region.stale or pending else f" · {len(plots)} 个小区")) if region else "在左侧建分区（或“整个田块作为分区”）。",
               (f"已分配 {assigned} / {len(plots)} 个小区；未安排 {len(project.unassigned)} 条。"+(" 上次导入失败。" if project.import_state=="failed" else "")) if plots else "先排列小区，再导入材料。",
               (f"布局 v{project.revision} 已导出；再次修改会生成新版本。" if done[3] else f"布局 v{project.revision} 尚未导出定稿。")]
        for i,section in enumerate([self.step_field,self.step_params,self.step_material,self.step_export]):
            section.set_state("done" if done[i] else ("current" if i==current else "todo"),notes[i])
        self.clear_failure_button.setVisible(project.import_state=="failed")
