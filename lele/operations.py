"""Delayed progress for data work, and cooperative main-thread Qt/VTK work.

Data callbacks must not access Qt widgets or VTK render windows. The nested
event loop keeps the synchronous call sites simple while a modal progress
window prevents edits to their inputs. GUI construction uses ui_operation and
checkpoints instead; it never moves Qt/VTK objects to another thread.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import monotonic

from PySide6.QtCore import QEventLoop, QThread, QTimer, Qt, Signal, QObject, QEvent
from PySide6.QtWidgets import QApplication, QWidget

from .output_text import output_read_session, LoadCancelled, check_load_cancelled
from .progress_dialog import LeleProgressDialog

DELAY_MS = 400
_ui_scope = ContextVar('lele_ui_operation', default=None)


class OperationProgress(LeleProgressDialog):
    def __init__(self, parent, title, cancellable=False):
        super().__init__(title + '…', 'Cancel' if cancellable else '', 0, 0, parent)
        self.setWindowTitle(title)
        if not cancellable:self.setCancelButton(None)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumDuration(2_000_000_000)  # show only after our delay
        self.setAutoClose(False);self.setAutoReset(False)
        self.cancellable=cancellable
        self._finishing=False
        self.started=monotonic();self.stage=(title, 0, 0)
        self.timer=QTimer(self);self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh);self.timer.start()
        self._pumping=False;self._last_pump=0.

    def report(self, label, value=0, total=0):
        self.stage=(label, value, total)
        self.refresh()

    def refresh(self):
        if self.wasCanceled():return
        label,value,total=self.stage
        elapsed=monotonic()-self.started
        self.setRange(0, 1000 if total else 0)
        if total:self.setValue(round(1000*max(0.,min(1.,value/total))))
        percentage=f' · {value/total:.0%}' if total else ''
        self.setLabelText(f'{label}{percentage}\nElapsed {elapsed:.1f} s')
        if elapsed*1000>=DELAY_MS and not self.isVisible():self.show()

    def checkpoint(self, label=None, value=0, total=0):
        now=monotonic()
        if label is not None:self.stage=(label,value,total)
        if self._pumping or now-self._last_pump<.05:return
        self._last_pump=now;self._pumping=True
        try:
            self.refresh()
            # Once visible it is modal. Until then exclude input so a long
            # scene update cannot recursively trigger another edit.
            QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        finally:self._pumping=False

    def finish(self, completed=True):
        if completed:self.mark_complete()
        self._finishing=True;self.timer.stop();self.close();self.deleteLater()

    def reject(self):
        if self.cancellable or self._finishing:super().reject()

    def closeEvent(self,event):
        if self.cancellable or self._finishing:super().closeEvent(event)
        else:event.ignore()


class InputGuard(QObject):
    """Block input during the invisible delay without disabling the dialog."""
    blocked={QEvent.Type.MouseButtonPress,QEvent.Type.MouseButtonRelease,
        QEvent.Type.MouseButtonDblClick,QEvent.Type.MouseMove,QEvent.Type.Wheel,
        QEvent.Type.KeyPress,QEvent.Type.KeyRelease,QEvent.Type.Shortcut,
        QEvent.Type.ShortcutOverride,QEvent.Type.Close,QEvent.Type.Drop}

    def __init__(self,dialog):super().__init__(dialog);self.dialog=dialog

    def eventFilter(self,target,event):
        if event.type() not in self.blocked:return False
        widget=target
        while widget is not None:
            if widget is self.dialog:return False
            widget=widget.parent() if hasattr(widget,'parent') else None
        return True


class DataWorker(QThread):
    progress=Signal(str, object, object)

    def __init__(self, function, cancellable):
        super().__init__();self.function=function;self.cancellable=cancellable
        self.value=None;self.error=None;self.cancelled=False

    def run(self):
        try:
            with output_read_session(cancelled=(self.isInterruptionRequested if self.cancellable else None),
                                     progress=self.progress.emit):
                self.value=self.function()
                check_load_cancelled()
        except BaseException as exc:self.error=exc


def run_data_task(parent, title, function, *, cancellable=False):
    """Return a completed value or raise the original error on the GUI thread."""
    app=QApplication.instance()
    if app is None or QThread.currentThread()!=app.thread():return function()
    # Pause source animation while a worker reads a document. Restore it even
    # after an exception. The modal dialog blocks other mutations immediately,
    # while remaining invisible for fast operations.
    root=QWidget.window(parent);timers=[]
    for name in ('playback','vibration_timer'):
        timer=getattr(root,name,None)
        if timer is not None and timer.isActive():timer.stop();timers.append(timer)
    outer=_ui_scope.get()
    if outer is not None:outer.pause()
    worker=DataWorker(function,cancellable)
    loop=QEventLoop()
    worker.finished.connect(loop.quit,Qt.ConnectionType.QueuedConnection)
    # Protect the source immediately. Construct the native dialog only when
    # a task outlasts the delay, including workers with no progress reports.
    guard=InputGuard(None)
    app.installEventFilter(guard)
    started=monotonic()
    stage=(title,0,0)
    progress=None
    delay=QTimer(guard)
    delay.setSingleShot(True)

    def report(label,value,total):
        nonlocal stage
        stage=(label,value,total)
        if progress is not None:
            progress.report(*stage)

    def show_progress():
        nonlocal progress
        if worker.isFinished():
            return
        progress=OperationProgress(parent,title,cancellable)
        guard.dialog=progress
        progress.started=started
        if cancellable:
            progress.canceled.connect(worker.requestInterruption)
        progress.report(*stage)
        progress.show()

    delay.timeout.connect(show_progress)
    worker.progress.connect(report,Qt.ConnectionType.QueuedConnection)
    delay.start(DELAY_MS)
    completed=False
    try:
        worker.start();loop.exec();worker.wait()
        if worker.error is not None:raise worker.error
        completed=True
        return worker.value
    finally:
        delay.stop()
        app.removeEventFilter(guard)
        if progress is not None:
            progress.finish(completed)
        guard.deleteLater()
        worker.deleteLater()
        for timer in timers:timer.start()
        if outer is not None:outer.resume()


class _UiProgress:
    """Share one clock across nested UI work. Short actions allocate no popup."""
    def __init__(self, parent, title):
        self.parent, self.title = parent, title
        self.started = self.last_pump = monotonic()
        self.stage = (title, 0, 0)
        self.dialog = None

    def ensure_dialog(self):
        if self.dialog is None:
            self.dialog = OperationProgress(self.parent, self.title)
            self.dialog.started = self.started
            self.dialog.stage = self.stage
        return self.dialog

    def pause(self):
        if self.dialog is not None:
            self.dialog.timer.stop()
            self.dialog.hide()

    def resume(self):
        self.started = self.last_pump = monotonic()
        if self.dialog is not None:
            self.dialog.started = self.started
            self.dialog.timer.start()

    def checkpoint(self, label=None, value=0, total=0):
        if self.dialog is None:
            if label is not None:
                self.stage = (label, value, total)
            now = monotonic()
            if (now - self.started) * 1000 < DELAY_MS:
                if now - self.last_pump >= .05:
                    self.last_pump = now
                    QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
                return
            self.ensure_dialog()
        self.dialog.checkpoint(label, value, total)

    def finish(self, completed):
        if self.dialog is not None:
            self.dialog.finish(completed)


@contextmanager
def ui_operation(parent,title, *, defer=False):
    """Cooperative progress for Qt/VTK updates that must stay on the GUI thread."""
    if not isinstance(parent,QWidget) or QApplication.instance() is None:
        yield None;return
    outer = _ui_scope.get()
    if outer is not None:
        yield outer if defer else outer.ensure_dialog()
        return
    progress = _UiProgress(parent, title)
    token=_ui_scope.set(progress)
    completed=False
    try:
        with output_read_session(progress=progress.checkpoint):
            yield progress if defer else progress.ensure_dialog()
        completed=True
    finally:
        _ui_scope.reset(token);progress.finish(completed)


def ui_busy():
    return _ui_scope.get() is not None


def ui_checkpoint(label=None,value=0,total=0):
    progress=_ui_scope.get()
    if progress is not None:progress.checkpoint(label,value,total)


def gui_operation(title, *, defer=False):
    """Wrap widget construction/redraw while retaining normal signal signatures."""
    def decorate(method):
        @wraps(method)
        def wrapped(self,*args,**kwargs):
            with ui_operation(self,title,defer=defer):return method(self,*args,**kwargs)
        return wrapped
    return decorate
