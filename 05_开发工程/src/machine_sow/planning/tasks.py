"""Single cancellable background operation with a GUI-thread completion step."""

from __future__ import annotations

import threading

from PySide6.QtCore import Qt, QThread, Slot
from PySide6.QtWidgets import QProgressDialog

from .geometry import Cancelled


class Worker(QThread):
    """A one-shot function. Read its outcome only once finished has been delivered."""

    def __init__(self, function, parent):
        super().__init__(parent)
        self.function = function
        self.cancelled = threading.Event()
        self.result = None
        self.error = None

    def run(self):
        try:
            self.result = self.function(self.cancelled.is_set)
        except Cancelled as exc:
            if not self.cancelled.is_set():
                self.error = str(exc)
        except Exception as exc:
            self.error = str(exc) or type(exc).__name__


class TaskRunnerMixin:
    def run_task(self, title, function, done):
        if self.thread:
            self.error("已有任务正在执行。")
            return
        self._task_done = done
        self.progress = QProgressDialog(title, "取消", 0, 0, self)
        self.progress.setWindowModality(Qt.WindowModal)
        self.progress.setMinimumDuration(0)
        self.thread = self.worker = Worker(function, self)
        self.progress.canceled.connect(self.worker.cancelled.set)
        # One queued notification carries success, cancellation or failure.
        # Separate result and thread-exit signals can arrive out of order.
        self.thread.finished.connect(self.finish_task, Qt.QueuedConnection)
        self.thread.start()

    @Slot()
    def finish_task(self):
        worker = self.worker
        # Closing the progress dialog may itself emit canceled.
        cancelled = worker.cancelled.is_set()
        self.progress.close()
        self.progress.deleteLater()
        self.progress = None
        try:
            if worker.error is not None:
                self.error(worker.error)
            elif not cancelled:
                self._task_done(worker.result)
        except Exception as exc:
            self.error(exc)
        finally:
            # Modal dialogs may re-enter the event loop. Don't expose a free
            # task slot until the current layout/export is completely applied.
            worker.deleteLater()
            self._task_done = self.worker = self.thread = None
