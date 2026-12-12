"""Shared desktop palette, typography and accessible action states."""

from pathlib import Path

from PySide6.QtCore import QDir
from PySide6.QtGui import QColor, QPalette


def apply_desktop_style(window):
    # Fusion still draws arrows, editors and menus from the platform palette.
    # Explicit colors keep them legible even when macOS itself is in dark mode.
    palette = window.palette()
    for role, color in (
        (QPalette.Window, "#f4f7f6"),
        (QPalette.WindowText, "#173b34"),
        (QPalette.Base, "#ffffff"),
        (QPalette.AlternateBase, "#f6f9f8"),
        (QPalette.Button, "#ffffff"),
        (QPalette.ButtonText, "#173b34"),
        (QPalette.Text, "#173b34"),
        (QPalette.Highlight, "#106b58"),
        (QPalette.HighlightedText, "#ffffff"),
        (QPalette.PlaceholderText, "#647d75"),
        (QPalette.ToolTipBase, "#163d34"),
        (QPalette.ToolTipText, "#ffffff"),
    ):
        palette.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor("#859992"))
    QDir.setSearchPaths("sowicons", [str(Path(__file__).parent / "icons")])
    window.setPalette(palette)
    window.setStyleSheet(DESKTOP_STYLE)


DESKTOP_STYLE = """
QWidget { font-size: 13px; }
QMainWindow, QDialog, QWidget#workspace, QWidget#stage { background: #f4f7f6; }
QLabel, QCheckBox, QGroupBox { color: #173b34; }
QLabel[role=hint] { color: #526d65; font-size: 12px; }
QLabel[role=heading] { font-weight: 600; font-size: 16px; }
QLabel[role=smallHeading] { font-size: 13px; font-weight: 600; }
QLabel[role=badge] { background: #e5f3ed; color: #106b58; padding: 3px 8px; border-radius: 5px; font-size: 12px; }
QFrame[role=panel] { background: white; border: 1px solid #d6e2dd; border-radius: 10px; }
QFrame[role=line] { background: #dfe8e4; border: none; }
QFrame#projectBar { background: #ffffff; border-bottom: 1px solid #dce6e1; }
QStatusBar { background: white; color: #46635b; border-top: 1px solid #dce6e1; font-size: 12px; padding: 2px 8px; }
QStatusBar::item { border: none; }
QSplitter::handle { background: transparent; }
QSplitter::handle:hover { background: #b8d8ce; }
QPushButton {
    color: #24473e; background: white; border: 1px solid #ccdcd6; border-radius: 6px;
    min-height: 28px; padding: 0 9px; font-weight: 500;
}
QPushButton:hover { background: #edf7f3; border-color: #81b3a3; color: #0c5848; }
QPushButton:pressed { background: #daeee7; }
QPushButton[role=primary] { background: #106b58; color: white; border-color: #106b58; font-weight: 600; }
QPushButton[role=primary]:hover { background: #075543; border-color: #064f40; }
QPushButton[role=primary]:pressed { background: #073e34; }
QPushButton[role=accent] { background: #e5f3ed; color: #105e4d; border-color: #c3e1d5; font-weight: 600; }
QPushButton[role=accent]:hover { background: #d5ece2; border-color: #94c5b6; }
QPushButton[role=quiet] { border-color: transparent; background: transparent; color: #205448; }
QPushButton[role=quiet]:hover { background: #e5f3ed; }
QPushButton[role=remove] { color: #9b4639; }
QPushButton[role=remove]:hover { background: #fff4f1; border-color: #e2bdb5; }
QPushButton:focus, QToolButton:focus { border: 1px solid #188776; }
QPushButton[role=primary]:focus { border: 2px solid #83c4ab; }
QPushButton:disabled, QPushButton[role=remove]:disabled, QPushButton[role=quiet]:disabled,
QPushButton[role=primary]:disabled, QPushButton[role=accent]:disabled {
    background: #f2f5f4; color: #798e87; border-color: #e1e9e5;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {
    color: #163c33; background: white; border: 1px solid #c9d9d3; border-radius: 6px;
    min-height: 28px; padding: 0 7px; selection-background-color: #106b58; selection-color: white;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus { border-color: #10846a; }
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled { color: #788f87; background: #f4f7f6; }
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button,
QComboBox::drop-down {
    subcontrol-origin: border; width: 21px; margin-right: 1px;
    border: none; border-left: 1px solid #d6e2dd; background: #f1f6f4;
}
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-position: top right; margin-top: 1px; border-top-right-radius: 5px;
}
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-position: bottom right; margin-bottom: 1px; border-bottom-right-radius: 5px;
}
QComboBox::drop-down {
    subcontrol-position: center right; margin-top: 1px; margin-bottom: 1px;
    border-top-right-radius: 5px; border-bottom-right-radius: 5px;
}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::down-button:hover, QComboBox::drop-down:hover { background: #d7ede5; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
    image: url(sowicons:up.svg); width: 10px; height: 7px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QComboBox::down-arrow {
    image: url(sowicons:down.svg); width: 10px; height: 7px;
}
QComboBox QAbstractItemView, QMenu { background: white; color: #183e35; selection-background-color: #e5f3ed; selection-color: #105244; }
QComboBox QAbstractItemView::item { min-height: 26px; }
QCheckBox { spacing: 7px; min-height: 23px; }
QCheckBox:disabled { color: #798e87; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { width: 10px; background: transparent; border: none; }
QScrollBar:horizontal { height: 11px; background: transparent; border: none; }
QScrollBar::handle { background: #c1d2cb; border-radius: 4px; min-height: 24px; min-width: 24px; }
QScrollBar::handle:hover { background: #8faf9f; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; border: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QTabWidget::pane { border: 1px solid #d6e2dd; background: white; border-radius: 8px; }
QTabBar { background: transparent; }
QTabBar::tab { color: #526d65; background: transparent; border: none; border-bottom: 2px solid transparent;
    min-height: 25px; padding: 5px 13px; font-weight: 500; }
QTabBar::tab:hover { background: #eaf2ee; color: #143d32; }
QTabBar::tab:selected { color: #08634f; font-weight: 600; border-bottom-color: #11765e; }
QTableView, QListWidget { background: #ffffff; alternate-background-color: #f6f9f8;
    border: 1px solid #d6e2dd; border-radius: 6px; gridline-color: #e3ebe7; color: #1d3f37;
    selection-background-color: #d7efe5; selection-color: #0e483a; }
QTableView::item { padding: 2px 4px; }
QTableView::item:selected { background: #d7efe5; color: #0e483a; }
QHeaderView::section, QTableCornerButton::section { color: #375a51; background: #eff5f2; border: none;
    border-bottom: 1px solid #d6e2dd; border-right: 1px solid #e0e9e5; padding: 6px 5px; font-weight: 600; font-size: 12px; }
QHeaderView { background: #eff5f2; }
QToolTip { background: #163d34; color: white; border: none; padding: 6px; }
"""
