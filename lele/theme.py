"""Silver and feather-lavender Qt chrome, isolated from VTK colors and exported figures."""
from math import ceil

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

INK = '#26323E'
ACCENT = '#49667E'
# The flat lavender on the welcome bird's breast. Use low-contrast
# tints for chrome and keep the more saturated ink for active borders.
FEATHER = '#C3C0DA'
MIST = '#E9ECF3'


def explorer_palette(base):
    """Use Fusion's native editors, focus indicators, menus and accessibility states."""
    pal = QPalette(base)
    role = QPalette.ColorRole
    for key, color in (
        (role.Window, '#F5F6F9'), (role.WindowText, INK),
        (role.Base, '#FFFFFF'), (role.AlternateBase, '#F8F9FB'),
        (role.Text, INK), (role.Button, '#F4F5F9'), (role.ButtonText, INK),
        (role.Light, '#FFFFFF'), (role.Midlight, MIST), (role.Mid, '#DBDFE8'),
        (role.Dark, '#BAC1D1'), (role.Shadow, '#7D8B97'),
        (role.Highlight, ACCENT), (role.HighlightedText, '#FFFFFF'),
        (role.Link, '#475F7A'), (role.LinkVisited, '#65677F'),
        (role.Accent, ACCENT), (role.PlaceholderText, '#748391'),
        (role.ToolTipBase, '#FBFCFD'), (role.ToolTipText, INK),
    ):
        pal.setColor(key, QColor(color))
    for key in (role.WindowText, role.ButtonText, role.Text, role.PlaceholderText):
        pal.setColor(QPalette.ColorGroup.Disabled, key, QColor('#7B8792'))
    pal.setColor(QPalette.ColorGroup.Disabled, role.Highlight, QColor('#A5B3BF'))
    return pal


def style_menu(bar):
    bar.setStyleSheet("""
        QMenuBar { color: #303E4C; background: rgba(251,253,255,237); padding: 2px 0; }
        QMenuBar::item { padding: 3px 4px; }
        QMenuBar::item:selected { color: #273A50; background: #E3EBF2; border-radius: 4px; }
    """)


def style_tabs(tabs, *, sidebar=False):
    # Keep rules local to the tab strip. A style sheet on the window makes
    # every editor, table row and third-party dialog participate in matching.
    bar = tabs.tabBar()
    font = tabs.font()
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() + 1.5)
        size = f'{font.pointSizeF():g}pt'
    else:
        font.setPixelSize(font.pixelSize() + 2)
        size = f'{font.pixelSize()}px'
    bar.setFont(font)
    padding = '6px 7px' if sidebar else '4px 7px'
    bar.setStyleSheet("""
        QTabBar { background: transparent; font-size: %s; }
        QTabBar::tab { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,242), stop:1 rgba(230,236,240,222)); border: 0; border-bottom: 2px solid transparent;
                        color: #445463; padding: %s; }
        QTabBar::tab:selected { color: #243750; background: rgba(255,255,255,249); border-bottom-color: #BFB5DC; }
        QTabBar::tab:hover:!selected { color: #263F50; background: #E0E8EE; }
        QTabBar::tab:disabled { color: #7B8792; }
        QTabBar::tab:focus { border-bottom-color: #69869B; }
    """ % (size, padding))


def _panel_gradient(x, y, stops):
    gradient = QLinearGradient(0, 0, x, y)
    gradient.setCoordinateMode(QLinearGradient.CoordinateMode.ObjectBoundingMode)
    for at, color in stops:
        gradient.setColorAt(at, color)
    return gradient


class GlassPanel(QWidget):
    """Local backing for translucent controls. No desktop capture or VTK overlay."""

    def __init__(self, *, horizontal=False):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self._size_key = None
        self._backing = None
        self._base = _panel_gradient(.95 if horizontal else .36, .54 if horizontal else 1., (
            (0., QColor('#E9E9F5')), (.27, QColor('#F1F6FC')),
            (.54, QColor('#D9E7F4')), (.78, QColor('#ECEAF7')), (1., QColor('#DFE7F2')),
        ))
        self._shine = _panel_gradient(.86 if horizontal else .80, .32 if horizontal else .84, (
            (0., QColor(255, 255, 255, 174)), (.18, QColor(255, 255, 255, 44)),
            (.30, QColor(255, 255, 255, 140)), (.305, QColor(255, 255, 255, 58)),
            (.58, QColor(255, 255, 255, 27)), (.76, QColor(255, 255, 255, 148)),
            (.88, QColor(255, 255, 255, 22)), (1., QColor(255, 255, 255, 72)),
        ))

    def _paint_glass(self, painter):
        area = self.rect()
        painter.fillRect(area, self._base)
        painter.fillRect(area, self._shine)
        painter.setPen(QColor(255, 255, 255, 216))
        painter.drawLine(area.topLeft(), area.topRight())
        painter.drawLine(area.topLeft(), area.bottomLeft())

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        key = (self.size(), ratio)
        # Paint directly during a resize drag. Only allocate a backing pixmap
        # once the same size is used again. A screen scale change invalidates it.
        if key != self._size_key:
            self._size_key, self._backing = key, None
            with QPainter(self) as painter:
                self._paint_glass(painter)
            return
        if self._backing is None:
            self._backing = QPixmap(ceil(self.width() * ratio), ceil(self.height() * ratio))
            self._backing.setDevicePixelRatio(ratio)
            with QPainter(self._backing) as painter:
                self._paint_glass(painter)
        with QPainter(self) as painter:
            painter.drawPixmap(0, 0, self._backing)


def style_data(w):
    """Keep the import prompt inside the empty files pane, out of the canvas."""
    w.files_tree.setStyleSheet("""
        QTreeView { background: rgba(255,255,255,114); border-radius: 8px;
            border: 1px solid rgba(168,182,205,153); border-top-color: rgba(255,255,255,245);
            border-left-color: rgba(255,255,255,222); }
        QTreeView::item { padding: 2px 0px; }
        QTreeView::item:hover:!selected { background: rgba(255,255,255,183); }
        QTreeView::item:selected { color: #303953; background: rgba(205,205,231,173); }
        QTreeView:focus { border-color: #A3A1BF; }
    """)
    empty = QWidget()
    controls = QVBoxLayout(empty)
    controls.setSpacing(8)
    prompt = QLabel('Drop files/folders here')
    prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
    prompt.setStyleSheet("color: #5F6D81;")
    button = QPushButton('Open files…')
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setToolTip('Open structures or calculations (Ctrl+O)')
    button.clicked.connect(w.open_action.trigger)
    button.setEnabled(w.open_action.isEnabled())
    w.open_action.enabledChanged.connect(button.setEnabled)
    controls.addWidget(button, 0, Qt.AlignmentFlag.AlignCenter)
    controls.addWidget(prompt)
    viewport = w.files_tree.viewport()
    layout = QVBoxLayout(viewport)
    layout.addWidget(empty, 0, Qt.AlignmentFlag.AlignCenter)
    model = w.files_tree.model()

    def refresh():
        empty.setVisible(not model.rowCount())

    model.rowsInserted.connect(refresh)
    model.rowsRemoved.connect(refresh)
    model.modelReset.connect(refresh)
    # Let the viewport clip the prompt at very small heights on initial layout.
    empty.setMinimumHeight(0)
    primary = """
        QPushButton { color: #30364F; background: qlineargradient(x1:0,y1:0,x2:0.12,y2:1, stop:0 rgba(255,255,255,250), stop:0.46 rgba(252,252,255,186),
                      stop:0.50 rgba(226,225,242,159), stop:1 rgba(195,192,218,174));
                      border: 1px solid #B4B3CB; border-top-color: #FFFFFF;
                      border-radius: 6px; padding: 4px 12px; font-weight: 600; }
        QPushButton:hover { background: #E7E6F2; }
        QPushButton:pressed { background: #D3D2E6; }
        QPushButton:focus { border-color: #827FA4; }
        QPushButton:disabled { background: rgba(229,235,244,135); color: #6F7F8D; border-color: #D8E1E8; }
    """
    button.setStyleSheet(primary)
    w.play_btn.setStyleSheet(primary)
    for control in (w.prev_btn, w.next_btn, w.scan_curve_button, w.trajectory_align_button,
                    w.geometry_curve_button, w.energy_curve_button):
        control.setStyleSheet("""
            QPushButton { border: 1px solid rgba(169,180,206,162); border-top-color: white; background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,245), stop:0.49 rgba(255,255,255,160), stop:0.51 rgba(226,232,246,105), stop:1 rgba(217,224,238,144)); color: #344D61;
                          border-radius: 5px; padding: 4px 3px; }
            QPushButton:hover, QPushButton:focus { border-color: #AEADC8; background: #F1F2F9; }
            QPushButton:pressed { background: #DFE9F0; }
            QPushButton:disabled { color: #788592; background: rgba(253,254,255,115); border-color: rgba(187,197,216,135); border-top-color: white; }
        """)
    w.frame_count_label.setStyleSheet('color: #435B70; font-weight: 600;')
    w.frame_count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

