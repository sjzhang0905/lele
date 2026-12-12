"""Silver and feather-lavender Qt chrome, isolated from VTK colors and exported figures."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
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


def _navigation_font(bar):
    # Scale relative to the platform's UI font, leaving the actual editors alone.
    font = bar.font()
    if font.pointSizeF() > 0:
        font.setPointSizeF(font.pointSizeF() + 1.)
    else:
        font.setPixelSize(font.pixelSize() + 1)
    font.setWeight(font.Weight.Medium)
    bar.setFont(font)
    return f'{font.pointSizeF():g}pt' if font.pointSizeF() > 0 else f'{font.pixelSize()}px'


def style_menu(bar):
    _navigation_font(bar)
    bar.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    bar.setStyleSheet("""
        QMenuBar { color: #374356; padding: 3px 0px; spacing: 0px;
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 rgba(250,250,253,200),stop:1 rgba(229,232,242,170)); }
        QMenuBar::item { padding: 3px 7px; margin: 1px 2px 1px 0px;
            border: 1px solid rgba(172,179,200,165); border-top-color: white;
            border-radius: 2px; background: rgba(255,255,255,174); }
        QMenuBar::item:selected { color: #333A55; background: #EDEDF6; border-color: #B3B2CD; }
        QMenuBar::item:pressed { background: #DFDFEF; }
    """)


def style_tabs(tabs, *, sidebar=False):
    # Restrict these translucent layers to the small navigation strips.
    bar = tabs.tabBar()
    font_size = _navigation_font(bar)
    padding = '6px 6px' if sidebar else '4px 4px'
    bar.setStyleSheet("""
        QTabBar { background: transparent; font-size: %s; font-weight: 500; }
        QTabBar::tab { padding: %s; margin: 2px 2px 0px 0px; color: #414C60;
            border: 1px solid #CED3E0; border-top-color: #DADFE9;
            border-bottom: 2px solid #CBD2DE;
            border-top-left-radius: 3px; border-top-right-radius: 3px;
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
              stop:0 rgba(255,255,255,245), stop:0.48 rgba(254,254,255,150),
              stop:0.5 rgba(237,240,248,140), stop:1 rgba(224,228,240,162)); }
        QTabBar::tab:selected { color: #343F54; border-color: %s;
            border-bottom-color: #9B98BC;
            background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
              stop:0 #FFFFFF,stop:0.35 #F5F5FB,stop:1 #E3E2F0); }
        QTabBar::tab:hover:!selected { color: #343955; background: #EEF0F7; border-color: #BBBBCE; }
        QTabBar::tab:disabled { color: #81869C; }
        QTabBar::tab:focus { border-bottom-color: #8886AA; }
    """ % (font_size, padding, FEATHER))


def style_data(w):
    """Keep the import prompt inside the empty files pane, out of the canvas."""
    w.files_tree.setStyleSheet("""
        QTreeView { background: rgba(255,255,255,207); border: 1px solid #D7DBE6; border-radius: 8px; }
        QTreeView::item { padding: 2px 0px; }
        QTreeView::item:hover:!selected { background: #F0F2F8; }
        QTreeView::item:selected { color: #303953; background: #E5E5F1; }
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
        QPushButton { color: #30364F; background: qlineargradient(x1:0,y1:0,x2:0.12,y2:1, stop:0 #FFFFFF,stop:0.36 #F0F0F8,stop:1 #D6D5E9); border: 1px solid #B4B3CB;
                      border-radius: 6px; padding: 4px 12px; font-weight: 600; }
        QPushButton:hover { background: #E7E6F2; }
        QPushButton:pressed { background: #D3D2E6; }
        QPushButton:focus { border-color: #827FA4; }
        QPushButton:disabled { background: #E4EAF0; color: #6F7F8D; border-color: #D8E1E8; }
    """
    button.setStyleSheet(primary)
    w.play_btn.setStyleSheet(primary)
    for control in (w.prev_btn, w.next_btn, w.scan_curve_button, w.trajectory_align_button,
                    w.geometry_curve_button, w.energy_curve_button):
        control.setStyleSheet("""
            QPushButton { border: 1px solid #D1D7E1; background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(255,255,255,245), stop:0.49 rgba(255,255,255,174), stop:0.51 rgba(236,239,247,157), stop:1 rgba(225,229,241,177)); color: #344D61;
                          border-radius: 5px; padding: 4px 3px; }
            QPushButton:hover, QPushButton:focus { border-color: #AEADC8; background: #F1F2F9; }
            QPushButton:pressed { background: #DFE9F0; }
            QPushButton:disabled { color: #788592; background: #F5F6F9; border-color: #DFE5EA; }
        """)
    w.frame_count_label.setStyleSheet('color: #435B70; font-weight: 600;')
    w.frame_count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

