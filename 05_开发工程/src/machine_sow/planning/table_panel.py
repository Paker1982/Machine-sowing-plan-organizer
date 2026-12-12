"""Search and display options shared by the plot and loading tables."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QStyledItemDelegate,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

# Only the view changes. Logical columns, row indices and export records stay intact.
_PLOTS = {"分区": 102, "小区编号": 84, "作业块": 90, "材料": 154, "种植行数": 82, "材料ID": 110}
_TRIALS = {
    "分区": 80,
    "小区编号": 76,
    "材料": 110,
    "地点": 82,
    "重复": 52,
    "区组内位置": 90,
    "对照": 52,
    "安排状态": 82,
}
_EVENTS = {
    "分区": 80,
    "作业块": 76,
    "小区编号": 76,
    "趟数": 50,
    "投种口": 62,
    "本趟序号": 74,
    "材料": 110,
    "状态": 90,
}
_SEARCH_FIELDS = ("材料", "材料ID", "计划材料", "计划材料编号", "地点", "分区", "安排状态", "状态")
_TONES = {
    "播种": ("#e5f3ed", "#106b58"),
    "已分配": ("#e5f3ed", "#106b58"),
    "缺种/预留": ("#fff0d9", "#87420c"),
    "缺种预留": ("#fff0d9", "#87420c"),
    "空口": ("#e9eef3", "#44556d"),
}


class _Cells(QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        field = index.model().columns[index.column()]
        if field in (
            "小区编号",
            "作业块",
            "种植行数",
            "对照",
            "重复",
            "区组内位置",
            "本趟序号",
            "趟数",
            "投种口",
            "安排状态",
            "状态",
        ):
            option.displayAlignment = Qt.AlignCenter
        if field in ("安排状态", "状态") and option.text in _TONES:
            background, text = _TONES[option.text]
            option.backgroundBrush = QColor(background)
            option.palette.setColor(QPalette.Text, QColor(text))
            option.font.setBold(True)
        elif field == "材料" and option.text == "未分配":
            option.palette.setColor(QPalette.Text, QColor("#60746d"))
        elif field == "对照" and option.text == "是":
            option.font.setBold(True)
            option.palette.setColor(QPalette.Text, QColor("#106b58"))

    def helpEvent(self, event, view, option, index):
        text = index.data()
        if text and option.fontMetrics.horizontalAdvance(text) + 12 > option.rect.width():
            QToolTip.showText(event.globalPos(), f"<p>{escape(text)}</p>", view)
            return True
        return super().helpEvent(event, view, option, index)


class TablePanel(QFrame):
    """Navigate the original table directly, keeping map selection in sync."""

    def __init__(self, window, table, events=False):
        super().__init__()
        self.setProperty("role", "panel")
        self.host = window
        self.table = table
        self.events = events
        self.matches = []
        body = QVBoxLayout(self)
        body.setContentsMargins(10, 10, 10, 10)
        body.setSpacing(8)
        self.tools = QWidget()
        bar = QHBoxLayout(self.tools)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("查找小区编号、材料或地点")
        self.search.setAccessibleName("查找装种记录" if events else "查找小区与材料")
        self.search.setToolTip("输入关键词后按回车定位。用 #12 精确查找第 12 号小区。")
        self.search.setClearButtonEnabled(True)
        bar.addWidget(self.search, 1)
        self.counter = QLabel()
        self.counter.setProperty("role", "badge")
        self.previous_button = QPushButton("上一个")
        self.next_button = QPushButton("下一个")
        self.next_button.setProperty("role", "accent")
        self.details = QCheckBox("全部列")
        self.details.setToolTip("显示所有原始字段，包括内部 ID 和位置数据。")
        for child in (self.counter, self.previous_button, self.next_button, self.details):
            bar.addWidget(child)
        body.addWidget(self.tools)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setItemDelegate(_Cells(table))
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(32)
        table.horizontalHeader().setMinimumSectionSize(50)
        body.addWidget(table, 1)
        self.note = QLabel()
        self.note.setProperty("role", "hint")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.PlainText)
        body.addWidget(self.note)
        self.empty = self._empty_view()
        body.addWidget(self.empty, 1)

        find = QShortcut(QKeySequence.Find, self)
        find.setContext(Qt.WidgetWithChildrenShortcut)
        find.activated.connect(self.search.setFocus)
        find.activated.connect(self.search.selectAll)
        self.search.textChanged.connect(self._find)
        self.search.returnPressed.connect(self._step)
        self.next_button.clicked.connect(lambda: self._step())
        self.previous_button.clicked.connect(lambda: self._step(-1))
        self.details.toggled.connect(self._columns)
        table.doubleClicked.connect(self._locate)
        table.selectionModel().currentChanged.connect(self._update_counter)
        if events:
            window.table.rows.modelReset.connect(self._update_action)
        table.rows.modelReset.connect(self._reset)
        self._reset()

    def _empty_view(self):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.addStretch()
        title = QLabel("尚未生成装种预览" if self.events else "尚未排列小区")
        title.setProperty("role", "heading")
        layout.addWidget(title, 0, Qt.AlignCenter)
        text = QLabel(
            "排列小区后，可按趟数和投种口核对装种顺序。参数变更后需重新预览。"
            if self.events
            else "请先在地图上划分试验区并排列小区，再到这里核对编号与材料。"
        )
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignCenter)
        text.setProperty("role", "hint")
        layout.addWidget(text)
        layout.addSpacing(6)
        self.action = QPushButton()
        self._update_action()
        self.action.setProperty("role", "primary")
        self.action.clicked.connect(self._start)
        layout.addWidget(self.action, 0, Qt.AlignCenter)
        layout.addStretch()
        return pane

    def _update_action(self):
        can_preview = self.events and self.host.table.rowCount()
        self.action.setText("生成装种预览" if can_preview else "返回地图")

    def _start(self):
        if self.events and self.host.table.rowCount():
            self.host.preview_events()
        else:
            self.host.tabs.setCurrentWidget(self.host.canvas)

    def _reset(self):
        rows = self.table.rows.records
        self.empty.setVisible(not rows)
        for widget in (self.tools, self.table, self.note):
            widget.setVisible(bool(rows))
        if rows:
            self._columns()
            if self.events:
                counts = Counter(row["状态"] for row in rows)
                self.note.setText(
                    f"播种 {counts['播种']} 行  ·  缺种/预留 {counts['缺种/预留']} 行  ·  "
                    f"空口 {counts['空口']} 个     双击有小区编号的行可定位到地图。"
                )
            else:
                self.note.setText("双击小区可在地图上定位。查找只移动选中行，保留原有顺序。")
        self._find()

    def _columns(self):
        table = self.table
        fields = table.rows.columns
        compact = _EVENTS if self.events else (_TRIALS if "地点" in fields else _PLOTS)
        full = self.details.isChecked()
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        for index, field in enumerate(fields):
            visible = full or field in compact
            table.setColumnHidden(index, not visible)
            if visible:
                width = compact.get(field, 180 if field.endswith("ID") else 116)
                table.setColumnWidth(index, max(100, width) if full else width)
        if "材料" in fields and not full:
            header.setSectionResizeMode(fields.index("材料"), QHeaderView.Stretch)
        table.horizontalScrollBar().setValue(0)

    def _find(self):
        query = self.search.text().strip().casefold()
        self.matches = []
        if query:
            fields = [key for key in _SEARCH_FIELDS if key in self.table.rows.columns]
            if "机播编号" in self.table.rows.columns and not query.isdecimal():
                fields.append("机播编号")
            exact_plot = query.startswith("#") and query[1:].isdecimal()
            number = query[1:] if exact_plot else query
            # Include planned entries at missing positions in search only. A
            # reserved position must never appear as a seed in the loading record.
            trial_hits = set()
            if self.events and not exact_plot and "地点" in self.host.table.rows.columns:
                trial_hits = {
                    plot["小区ID"]
                    for plot in self.host.table.rows.records
                    if any(
                        query in str(plot.get(field, "")).casefold()
                        for field in ("地点", "计划材料", "计划材料编号", "安排状态")
                    )
                }
            for i, row in enumerate(self.table.rows.records):
                if (
                    str(row["小区编号"]) == number
                    or (trial_hits and row["小区ID"] in trial_hits)
                    or (not exact_plot and any(query in str(row[key]).casefold() for key in fields))
                ):
                    self.matches.append(i)
        self.previous_button.setEnabled(bool(self.matches))
        self.next_button.setEnabled(bool(self.matches))
        self._update_counter()

    def _update_counter(self):
        current = self.table.currentRow()
        pos = bisect_left(self.matches, current)
        if not self.search.text().strip():
            unit = "条" if self.events else "区"
            self.counter.setText(f"共 {self.table.rowCount()} {unit}")
        elif not self.matches:
            self.counter.setText("无匹配")
        elif pos < len(self.matches) and self.matches[pos] == current:
            self.counter.setText(f"{pos + 1} / {len(self.matches)}")
        else:
            self.counter.setText(f"{len(self.matches)} 处匹配")

    def _step(self, direction=1):
        if not self.matches:
            return
        current = self.table.currentRow()
        pos = bisect_left(self.matches, current)
        if pos >= len(self.matches) or self.matches[pos] != current:
            pos = 0 if direction > 0 else -1
        else:
            pos = (pos + direction) % len(self.matches)
        row = self.matches[pos]
        self.table.selectRow(row)
        # The event table starts with hidden IDs. Scroll to the visible plot number.
        column = self.table.rows.columns.index("小区编号")
        self.table.scrollTo(self.table.rows.index(row, column), QAbstractItemView.PositionAtCenter)

    def _locate(self, index):
        if not index.isValid():
            return
        uid = self.table.rows.records[index.row()].get("小区ID")
        if uid and uid in self.host.canvas.plot_items:
            self.host.tabs.setCurrentWidget(self.host.canvas)
            self.host.map_selected(uid)
            self.host.canvas.select_plot(uid)
            self.host.canvas.setFocus()
