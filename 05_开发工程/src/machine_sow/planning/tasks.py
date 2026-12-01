"""Background task runner shared by long-running window commands."""
from __future__ import annotations

import threading

from PySide6.QtCore import Qt,QObject,Signal,Slot,QThread
from PySide6.QtWidgets import QProgressDialog


class Worker(QObject):
    completed=Signal(object)
    failed=Signal(str)
    finished=Signal()
    def __init__(self,function):
        super().__init__();self.function=function;self.cancelled=threading.Event()
    def run(self):
        try:self.completed.emit(self.function(self.cancelled.is_set))
        except Exception as exc:self.failed.emit(str(exc))
        finally:self.finished.emit()


class TaskRunnerMixin:
    """Runs one cancellable worker at a time and reports back on the GUI thread."""

    def run_task(self,title,function,done):
        if self.thread:self.error("已有任务正在执行。");return
        self._task_done=done;self._task_result=None;self._task_error=None;self._task_completed=False
        self.progress=QProgressDialog(title,"取消",0,0,self);self.progress.setWindowModality(Qt.WindowModal);self.progress.setMinimumDuration(0)
        self.thread=QThread(self);self.worker=Worker(function);self.worker.moveToThread(self.thread)
        self.progress.canceled.connect(self.worker.cancelled.set)
        # A plain Python closure can run in the emitting worker thread. Receive
        # results on this GUI QObject, and wait for cleanup before showing dialogs.
        self.worker.completed.connect(self.task_completed,Qt.QueuedConnection)
        self.worker.failed.connect(self.task_failed,Qt.QueuedConnection)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater);self.thread.finished.connect(self.finish_task)
        self.thread.started.connect(self.worker.run);self.thread.start()

    @Slot(object)
    def task_completed(self,result):
        self._task_result=result;self._task_completed=True

    @Slot(str)
    def task_failed(self,message):
        self._task_error=message

    @Slot()
    def finish_task(self):
        done,result,error,completed=self._task_done,self._task_result,self._task_error,self._task_completed
        # Closing the progress dialog may itself emit canceled. Read the user's
        # decision before closing it or applying an already queued worker result.
        cancelled = self.worker.cancelled.is_set()
        if self.progress:self.progress.close();self.progress.deleteLater();self.progress=None
        self.thread.deleteLater();self.thread=None;self.worker=None
        self._task_done=None;self._task_result=None;self._task_error=None;self._task_completed=False
        if error is not None:self.error(error)
        elif completed and not cancelled:
            try:done(result)
            except Exception as exc:self.error(exc)
