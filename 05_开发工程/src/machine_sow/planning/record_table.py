"""Read-only Qt tables for plot and sowing-event records."""

from PySide6.QtCore import QAbstractTableModel, QItemSelection, QItemSelectionModel, QModelIndex, Qt
from PySide6.QtWidgets import QTableView


class RecordModel(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.records = []
        self.columns = []

    def replace(self, records, keep_headers=False):
        if not records and not self.records and (keep_headers or not self.columns):
            return
        self.beginResetModel()
        self.records = records
        if records or not keep_headers:
            self.columns = list(records[0]) if records else []
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.records)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.columns)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.DisplayRole:
            value = self.records[index.row()][self.columns[index.column()]]
            return "" if value is None else str(value)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[section] if 0 <= section < len(self.columns) else None
        return super().headerData(section, orientation, role)


class RecordCell(QModelIndex):
    def text(self):
        return self.data(Qt.DisplayRole)


class RecordTable(QTableView):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = RecordModel(self)
        self.setModel(self.rows)
        self.setEditTriggers(QTableView.NoEditTriggers)

    def replace(self, records, keep_headers=False):
        selection_model = self.selectionModel()
        selection = [(part.top(), part.left(), part.bottom(), part.right())
                     for part in selection_model.selection()] if records else []
        current = self.currentIndex()
        row, column = current.row(), current.column()
        self.rows.replace(records, keep_headers)
        if not records:
            return
        if selection:
            selected = QItemSelection()
            for top, left, bottom, right in selection:
                bottom = min(bottom, self.rows.rowCount() - 1)
                right = min(right, self.rows.columnCount() - 1)
                if top <= bottom and left <= right:
                    selected.select(self.rows.index(top, left), self.rows.index(bottom, right))
            selection_model.select(selected, QItemSelectionModel.Select)
        if row >= 0 and column >= 0:
            selection_model.setCurrentIndex(self.rows.index(row, column), QItemSelectionModel.NoUpdate)

    def selectRow(self, row):
        """Select exactly one plot even when the table tab is hidden on macOS."""
        index = self.rows.index(row, 0)
        if not index.isValid():
            return
        selection = self.selectionModel()
        selection.setCurrentIndex(index, QItemSelectionModel.NoUpdate)
        selection.select(index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)

    # These read accessors are also used by the existing desktop acceptance tools.
    def rowCount(self):
        return self.rows.rowCount()

    def columnCount(self):
        return self.rows.columnCount()

    def currentRow(self):
        return self.currentIndex().row()

    def item(self, row, column):
        index = self.rows.index(row, column)
        return RecordCell(index) if index.isValid() else None

    def scrollToItem(self, item, hint=QTableView.EnsureVisible):
        if item is not None:
            self.scrollTo(item, hint)
