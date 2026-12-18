"""A reversible canvas-only view. The native VTK widget never changes parent."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction


class CanvasMode(QObject):
    def __init__(self, window, lower_panel):
        super().__init__(window)
        self.window = window
        self.panels = (window.sidebar_column, lower_panel)
        self.splitters = (window.centralWidget(), window.structure_page,
                          window.lower_splitter, window.inspector_splitter)
        self.saved = None
        self.action = QAction('Full-screen canvas', window)
        self.action.setShortcut('F11')
        self.action.setAutoRepeat(False)
        self.action.triggered.connect(self.toggle)
        # Keep the shortcut active while the menu bar and all tabs are hidden.
        window.addAction(self.action)
        window.canvas_stack.currentChanged.connect(self._page_changed)
        window.installEventFilter(self)
        self._page_changed()

    def _page_changed(self):
        w = self.window
        active = w.canvas_stack.currentWidget() is w.structure_page
        if not active and self.saved is not None:
            self.restore()
        self.action.setEnabled(active)

    def toggle(self):
        if self.saved is not None:
            self.restore()
            return
        w = self.window
        if w.vtk is None or w.canvas_stack.currentWidget() is not w.structure_page:
            return
        self.saved = (w.windowState(), w.geometry(),
                      [not panel.isHidden() for panel in self.panels],
                      [splitter.sizes() for splitter in self.splitters])
        for panel in self.panels:
            panel.hide()
        w.showFullScreen()
        w.vtk.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def restore(self, *, native_exit=False):
        w = self.window
        state, rect, visible, sizes = self.saved
        self.saved = None
        if not native_exit:
            w.setWindowState(state)
            if not (state & (Qt.WindowState.WindowMaximized | Qt.WindowState.WindowFullScreen)):
                w.setGeometry(rect)
        for panel, shown in zip(self.panels, visible):
            panel.setVisible(shown)
        for splitter, values in zip(self.splitters, sizes):
            splitter.setSizes(values)

    def eventFilter(self, watched, event):
        if (event.type() == QEvent.Type.WindowStateChange and self.saved is not None
                and not watched.isFullScreen() and not watched.isMinimized()):
            # Also restore the controls if the window manager exits fullscreen.
            self.restore(native_exit=True)
        return False
