"""Hide the workspace panels without changing the window or VTK widget."""
from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction, QKeySequence


class CanvasMode(QObject):
    def __init__(self, window, lower_panel):
        super().__init__(window)
        self.window = window
        self.panels = (window.sidebar_column, lower_panel)
        self.splitters = (window.centralWidget(), window.structure_page,
                          window.lower_splitter, window.inspector_splitter)
        self.saved = None
        self.action = QAction('Toggle canvas panels', window)
        self.action.setShortcut('F11')
        self.action.setAutoRepeat(False)
        self.action.triggered.connect(self.toggle)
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
        self.saved = ([not panel.isHidden() for panel in self.panels],
                      [splitter.sizes() for splitter in self.splitters])
        for panel in self.panels:
            panel.hide()
        w.vtk.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def restore(self):
        visible, sizes = self.saved
        self.saved = None
        for panel, shown in zip(self.panels, visible):
            panel.setVisible(shown)
        for splitter, values in zip(self.splitters, sizes):
            splitter.setSizes(values)

    def eventFilter(self, watched, event):
        # Restore the target before Qt resolves a native menu/tab mnemonic.
        # Unassigned chords (including Alt+S) leave the panels hidden.
        if (self.saved is not None and event.type() == QEvent.Type.ShortcutOverride
                and event.modifiers() == Qt.KeyboardModifier.AltModifier):
            w = self.window
            key = QKeySequence(event.keyCombination())
            labels = [action.text() for action in w.menuBar().actions()]
            for tabs in (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs):
                labels.extend(tabs.tabBar().tabText(i) for i in range(tabs.count())
                              if tabs.isTabEnabled(i) and tabs.isTabVisible(i))
            if any(QKeySequence.mnemonic(label) == key for label in labels):
                self.restore()
        return False
