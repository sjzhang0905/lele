"""Give the main window the same neutral gray caption as its Qt panels."""
from pathlib import Path, PureWindowsPath

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolButton, QWidget


def caption_colors(palette):
    panel = palette.color(QPalette.ColorRole.Window)
    level = min(226, panel.lightness())
    return QColor(level, level, level), palette.color(QPalette.ColorRole.WindowText)


def document_title(document):
    from . import APP_TITLE
    if document is None:
        return APP_TITLE
    original = document.project_original_path or document.path
    native = Path(original)
    windows_path = PureWindowsPath(str(original))
    if native.is_absolute():
        path = native
    elif windows_path.is_absolute():
        path = windows_path
    else:
        path = document.path.absolute()
    if document.ssneb is not None:
        return f'{APP_TITLE}  ·  {path.name}  —  {path.parent} (SSNEB path)'
    return f'{APP_TITLE}  ·  {path.name}  —  {path}'


class _TitleLabel(QLabel):
    def __init__(self):
        super().__init__()
        self.full_title = ''
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_title(self, text):
        self.full_title = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self._elide()

    def _elide(self):
        self.setText(self.fontMetrics().elidedText(self.full_title, Qt.TextElideMode.ElideMiddle, self.width()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()


def _caption_icon(name):
    return QIcon(str(Path(__file__).with_name('assets') / f'caption_{name.lower()}.png'))


class _ResizeEdge(QWidget):
    def __init__(self, window, edges, cursor):
        super().__init__(window)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle and handle.startSystemResize(self.edges):
            event.accept()
        else:
            super().mousePressEvent(event)


class PanelCaption(QWidget):
    """Draggable panel caption with parrot window controls and system resize grips."""
    def __init__(self, window):
        window.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        super().__init__(window)
        self.owner = window
        self.setAutoFillBackground(True)
        self.setFixedHeight(max(29, self.fontMetrics().height() + 10))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 0, 0, 0)
        layout.setSpacing(5)
        self.icon = QLabel()
        self.title = _TitleLabel()
        self.icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.icon)
        layout.addWidget(self.title, 1)
        self._button(layout, 'Minimize', window.showMinimized)
        self.maximize = self._button(layout, 'Maximize', self.toggle_size)
        self._button(layout, 'Close', window.close)
        self._refresh()
        e, c = Qt.Edge, Qt.CursorShape
        self.grips = [
            _ResizeEdge(window, e.LeftEdge, c.SizeHorCursor), _ResizeEdge(window, e.RightEdge, c.SizeHorCursor),
            _ResizeEdge(window, e.TopEdge, c.SizeVerCursor), _ResizeEdge(window, e.BottomEdge, c.SizeVerCursor),
            _ResizeEdge(window, e.TopEdge | e.LeftEdge, c.SizeFDiagCursor),
            _ResizeEdge(window, e.TopEdge | e.RightEdge, c.SizeBDiagCursor),
            _ResizeEdge(window, e.BottomEdge | e.LeftEdge, c.SizeBDiagCursor),
            _ResizeEdge(window, e.BottomEdge | e.RightEdge, c.SizeFDiagCursor),
        ]
        window.installEventFilter(self)
        self._fit()

    def _button(self, layout, name, action):
        button = QToolButton()
        button.setAccessibleName(name)
        button.setToolTip(name)
        button.setIcon(_caption_icon(name))
        button.setIconSize(QSize(24, 24))
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setFixedSize(40, self.height())
        button.clicked.connect(action)
        layout.addWidget(button)
        return button

    def _refresh(self):
        window = self.owner
        palette = window.palette()
        bg, fg = caption_colors(palette)
        palette.setColor(QPalette.ColorRole.Window, bg)
        palette.setColor(QPalette.ColorRole.WindowText, fg)
        self.setPalette(palette)
        self.title.set_title(window.windowTitle())
        self.icon.setPixmap(window.windowIcon().pixmap(18, 18))
        name = 'Restore' if window.isMaximized() else 'Maximize'
        self.maximize.setAccessibleName(name)
        self.maximize.setToolTip(name)
        self.maximize.setIcon(_caption_icon(name))

    def _fit(self):
        window = self.owner
        fullscreen = window.isFullScreen()
        edge = 0 if window.isMaximized() or fullscreen else 5
        top = 0 if fullscreen else self.height() + edge
        window.setContentsMargins(edge, top, edge, edge)
        w, h = window.width(), window.height()
        self.setGeometry(edge, edge, max(0, w - 2 * edge), self.height())
        self.setVisible(not fullscreen)
        self.raise_()
        rects = ((0, edge, edge, h-2*edge), (w-edge, edge, edge, h-2*edge),
                 (edge, 0, w-2*edge, edge), (edge, h-edge, w-2*edge, edge),
                 (0, 0, edge, edge), (w-edge, 0, edge, edge),
                 (0, h-edge, edge, edge), (w-edge, h-edge, edge, edge))
        for grip, rect in zip(self.grips, rects):
            grip.setGeometry(*rect)
            grip.setVisible(bool(edge))
            grip.raise_()

    def toggle_size(self):
        if self.owner.isMaximized():
            self.owner.showNormal()
        else:
            self.owner.showMaximized()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.toggle_size()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        handle = self.owner.windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle and handle.startSystemMove():
            event.accept()
        else:
            super().mousePressEvent(event)

    def eventFilter(self, window, event):
        kind = event.type()
        if kind in (QEvent.Type.WindowTitleChange, QEvent.Type.WindowIconChange, QEvent.Type.PaletteChange):
            self._refresh()
        elif kind in (QEvent.Type.Show, QEvent.Type.Resize, QEvent.Type.WindowStateChange):
            self._fit()
            if kind == QEvent.Type.WindowStateChange:
                self._refresh()
        return False


def install_caption(window):
    return PanelCaption(window)
