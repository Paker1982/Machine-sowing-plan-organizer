"""Project status and commands shared by the start screen and editor."""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget
from .start_panel import FieldMark, label


class ProjectBar(QFrame):
    def __init__(self, window):
        super().__init__()
        self.setObjectName("projectBar")
        self.host = window
        row = QHBoxLayout(self)
        row.setSpacing(10)
        row.setContentsMargins(18, 10, 18, 10)
        row.addWidget(FieldMark())
        names = QVBoxLayout()
        names.setSpacing(1)
        self.title = label("", "font-size:17px;font-weight:600")
        self.message = label("", "font-size:12px;color:#4e6d62")
        for text in (self.title, self.message):
            text.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            names.addWidget(text)
        row.addLayout(names, 1)
        self.metrics = QWidget()
        count_row = QHBoxLayout(self.metrics)
        count_row.setContentsMargins(0, 0, 12, 0)
        count_row.setSpacing(12)
        self.values = []
        for caption in ["小区", "种植行", "未安排记录"]:
            value = label("", "color:#105b4d;font-weight:600;font-size:18px")
            self.values.append(value)
            count_row.addWidget(value)
            count_row.addWidget(label(caption, "color:#516f65;font-size:12px"))
            divider = QFrame()
            divider.setProperty("role", "line")
            divider.setFixedSize(1, 19)
            count_row.addWidget(divider)
        row.addWidget(self.metrics)
        self.commands = {}
        for name, callback in [
            ("撤销", window.undo),
            ("重做", window.redo),
            ("新建", window.new_project),
            ("打开", window.open_project),
            ("保存", window.save),
            ("使用帮助", window.help),
        ]:
            button = QPushButton(name)
            button.setProperty(
                "role",
                "primary" if name == "保存" else "quiet" if name in ("撤销", "重做", "使用帮助") else "",
            )
            button.clicked.connect(callback)
            self.commands[name] = button
            row.addWidget(button)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.metrics.setVisible(not self.commands["新建"].isHidden() and self.width() >= 965)

    def sync(self, home):
        w = self.host
        title = w.project.name
        self.title.setText("田间机播规划" if home and title == "未命名项目" else title)
        self.title.setToolTip(title)
        self.message.setToolTip(self.message.text())
        self.metrics.setToolTip("未安排记录指已导入但未能放入小区的材料条目。")
        self.metrics.setVisible(not home and self.width() >= 965)
        for value, num in zip(
            self.values, [w._layout_stats["plots"], w._layout_stats["rows"], len(w.project.unassigned)]
        ):
            value.setText(f"{num:,}")
        self.commands["撤销"].setEnabled(bool(w.undo_stack or w.pending))
        self.commands["重做"].setEnabled(bool(w.redo_stack and not w.pending))
        for name in ("撤销", "重做", "保存", "打开", "新建"):
            self.commands[name].setVisible(
                not home or (name in ("撤销", "重做") and bool(w.redo_stack or w.undo_stack))
            )
