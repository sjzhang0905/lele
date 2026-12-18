"""Qt offscreen adapter for the first-open timing tools."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget


class EglCanvas(QWidget):
    """Real EGL renderer without a platform-invalid Qt offscreen native ID.

    Qt offscreen does not provide an X11/Windows native drawable, so attaching
    its synthetic winId to QVTK would report shader errors and invalidate the
    render timing. Keep the real renderer/interactor and pipeline work here;
    this benchmark does not measure native Windows QVTK embedding.
    """
    atomClick = Signal(float, float)
    clearSelectionClick = Signal()
    fragmentGestureBegin = Signal(str, float, float)
    fragmentGestureMove = Signal(str, float, float)
    fragmentGestureEnd = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        from vtkmodules.vtkRenderingCore import vtkRenderWindow, vtkRenderWindowInteractor
        self.window = vtkRenderWindow()
        self.window.SetOffScreenRendering(True)
        self.window.SetSize(640, 480)
        self.interactor = vtkRenderWindowInteractor()
        self.interactor.SetRenderWindow(self.window)

    def GetRenderWindow(self):
        return self.window

    def Initialize(self):
        self.interactor.Initialize()

    def TerminateApp(self):
        self.interactor.TerminateApp()

    def resizeEvent(self, event):
        self.window.SetSize(max(1, self.width()), max(1, self.height()))
        super().resizeEvent(event)
