"""Qt-only builders for the visible shell and the deferred structure inspector."""
from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QLabel,
    QDoubleSpinBox, QPushButton, QSpinBox,
    QScrollArea, QPlainTextEdit, QAbstractItemView, QStyle, QStackedWidget,
    QHeaderView, QSizePolicy,
)
from .panel_controls import SIDEBAR_MIN_WIDTH, compact_panel_sliders, compact_panel_editors
from .welcome import WelcomePage
from .vibration_controls import VibrationControls
from .window_menus import install_menus, update_commands, apply_states
from .workspace_commands import selection_commands
from .theme import GlassPanel, style_data, style_menu, style_tabs
from .workspace_keys import WorkspaceTabs


class ResultsText(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.setToolTip('Ctrl+C copies the selection, or the entire result if no text is selected.')

    def defer_text(self, factory):
        self._factory = factory
        if self.isVisible():
            self.ensure_text()

    def clear(self):
        self._factory = None
        super().clear()

    def ensure_text(self):
        factory = getattr(self, '_factory', None)
        if factory is not None:
            self._factory = None
            self.setPlainText(factory())

    def showEvent(self, event):
        self.ensure_text()
        super().showEvent(event)

    def toPlainText(self):
        self.ensure_text()
        return super().toPlainText()

    def event(self, event):
        if event.type() == QEvent.Type.ShortcutOverride and any(
            event.matches(key) for key in (QKeySequence.StandardKey.Copy, QKeySequence.StandardKey.SelectAll)
        ):
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy) and not self.textCursor().hasSelection():
            QApplication.clipboard().setText(self.toPlainText())
            event.accept()
            return
        super().keyPressEvent(event)


def build_shell(w):
    """Only the Data tab, menus and welcome page are needed at first paint."""
    install_menus(w)
    root = QSplitter(Qt.Orientation.Horizontal)
    w.setCentralWidget(root)

    # All settings live in a single tabbed sidebar; the 3D canvas remains wide.
    sidebar_tabs = WorkspaceTabs()
    w.sidebar_tabs = sidebar_tabs
    sidebar_tabs.setDocumentMode(True)
    sidebar_tabs.setMinimumWidth(SIDEBAR_MIN_WIDTH)
    sidebar_tabs.setMaximumWidth(475)
    sidebar_tabs.tabBar().setUsesScrollButtons(True)
    w.sidebar_column = GlassPanel()
    w.sidebar_column.setMinimumWidth(SIDEBAR_MIN_WIDTH)
    w.sidebar_column.setMaximumWidth(475)
    sidebar_layout = QVBoxLayout(w.sidebar_column)
    sidebar_layout.setContentsMargins(0, 0, 0, 0)
    sidebar_layout.setSpacing(0)
    sidebar_layout.addWidget(w.menuBar())
    sidebar_layout.addWidget(sidebar_tabs, 1)
    style_menu(w.menuBar())
    style_tabs(sidebar_tabs, sidebar=True)
    _build_data(w, sidebar_tabs)
    style_data(w)
    w._set_frame_controls_enabled(False)
    w.fps_spin.setEnabled(False)
    root.addWidget(w.sidebar_column)

    # Centre: a white startup canvas, then the 3D canvas + data inspector.
    centre = QStackedWidget()
    w.canvas_stack = centre
    w.welcome_page = WelcomePage()
    centre.addWidget(w.welcome_page)
    # Keep Qt's status channel available to commands without displaying
    # messages or reserving a row on any page.
    w.statusBar().hide()
    root.addWidget(centre)
    root.setStretchFactor(0, 0)
    root.setStretchFactor(1, 1)
    root.setSizes([SIDEBAR_MIN_WIDTH, max(1, w.width() - SIDEBAR_MIN_WIDTH - root.handleWidth())])

    # Reserve the real tab widths while the native libraries start loading.
    for title in ('Atoms', 'Style', 'Field', 'Geometry'):
        tab = sidebar_tabs.addTab(QWidget(), title)
        sidebar_tabs.setTabEnabled(tab, False)
    w._workspace_pending = True


def _build_data(w, sidebar_tabs):
    files_page = QWidget()
    w.files_page = files_page
    left = QVBoxLayout(files_page)
    left.setContentsMargins(8, 8, 8, 8)
    from .files_tree import FilesTree
    w.files_tree = FilesTree(w._browse_data_arrow)
    w.files_tree.setAccessibleName('Files and frames')
    w.files_tree.setHeaderHidden(True)
    w.files_tree.setUniformRowHeights(True)
    w.files_tree.currentItemChanged.connect(w._tree_current_changed)
    w.files_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    w.files_tree.customContextMenuRequested.connect(w._loaded_file_context_menu)
    left.addWidget(w.files_tree, 1)
    frame_title = QLabel('Frame')
    frame_title.setStyleSheet('font-weight: 600; color: #364957; padding: 2px 1px;')
    left.addWidget(frame_title)
    control = QHBoxLayout()
    w.prev_btn = QPushButton('◂')
    w.prev_btn.setMinimumWidth(32)
    w.prev_btn.setAccessibleName('Previous frame')
    w.prev_btn.clicked.connect(w._step_previous)
    control.addWidget(w.prev_btn)
    w.frame_spin = QSpinBox()
    w.frame_spin.setMinimum(1)
    w.frame_spin.setMaximum(1)
    w.frame_spin.valueChanged.connect(w._frame_number_changed)
    control.addWidget(w.frame_spin, 1)
    w.next_btn = QPushButton('▸')
    w.next_btn.setMinimumWidth(32)
    w.next_btn.setAccessibleName('Next frame')
    w.next_btn.clicked.connect(w._step_next)
    control.addWidget(w.next_btn)
    w.play_btn = QPushButton('Play')
    w.play_btn.clicked.connect(w.toggle_play)
    control.addWidget(w.play_btn)
    left.addLayout(control)
    from .frame_slider import FrameSlider
    w.frame_slider = FrameSlider()
    w.frame_slider.scrubStarted.connect(w._pause_frame_playback)
    w.frame_slider.frameRequested.connect(w._frame_number_changed)
    left.addWidget(w.frame_slider)
    fps_line = QHBoxLayout()
    fps_line.addWidget(QLabel('FPS'))
    w.fps_spin = QSpinBox()
    w.fps_spin.setRange(1, 30)
    w.fps_spin.setValue(6)
    w.fps_spin.valueChanged.connect(w._update_play_rate)
    fps_line.addWidget(w.fps_spin)
    w.frame_count_label = QLabel('0 frames')
    fps_line.addWidget(w.frame_count_label, 1)
    left.addLayout(fps_line)
    w._install_trajectory_controls(left)
    w.scan_curve_button = QPushButton('Scan curve…')
    w.scan_curve_button.setToolTip('Plot one final energy per scan point; inspect all scanned coordinates.')
    w.scan_curve_button.clicked.connect(w.show_scan_curve)
    w.scan_curve_button.setEnabled(False)
    left.addWidget(w.scan_curve_button)
    w.vibration_controls = VibrationControls()
    w.vibration_controls.playRequested.connect(w.toggle_vibration)
    w.vibration_controls.stopRequested.connect(w.stop_vibration)
    w.vibration_controls.amplitudeChanged.connect(w._render_vibration)
    w.vibration_controls.arrows_check.toggled.connect(lambda _: w.refresh_scene())
    w.vibration_controls.selected_arrows_check.toggled.connect(lambda _: w.refresh_scene())
    w.vibration_controls.arrow_length.valueChanged.connect(lambda _: w.refresh_scene())
    left.addWidget(w.vibration_controls)
    sidebar_tabs.addTab(files_page, 'Data')

    sidebar_tabs.setTabToolTip(0, "Loaded files, calculation steps, playback and curves")
    w.files_tree.setToolTip("Right-click a file to associate data, rename or unload it")


def _build_result_page(w, centre):
    w.results_only_page = QScrollArea()
    w.results_only_page.setMinimumWidth(420)
    w.results_only_page.setWidgetResizable(True)
    w.results_only_page.setFrameShape(QScrollArea.Shape.NoFrame)
    results_body = QWidget()
    w.results_only_page.setWidget(results_body)
    results_layout=QVBoxLayout(results_body);results_layout.setContentsMargins(28,24,28,24)
    w.results_only_title=QLabel('Calculation results')
    title_font=w.results_only_title.font();title_font.setPointSize(20);title_font.setBold(True)
    w.results_only_title.setFont(title_font);results_layout.addWidget(w.results_only_title)
    results_notice=QLabel('No coordinates for this result. Available calculation data can be viewed independently.')
    results_notice.setWordWrap(True);results_layout.addWidget(results_notice)
    w.results_only_title.setWordWrap(True)
    w.results_only_title.setTextFormat(Qt.TextFormat.PlainText)
    w.results_hints = QLabel()
    w.results_hints.setWordWrap(True)
    results_layout.addWidget(w.results_hints)
    w.results_only_info = ResultsText()
    results_layout.addWidget(w.results_only_info, 1)
    centre.addWidget(w.results_only_page)


def _build_inspector(w):
    w.tabs = WorkspaceTabs()
    from .coordinate_inspector import CoordinateTable
    w.atom_table = CoordinateTable()
    w.atom_table.orderChanged.connect(w._sort_coordinates)
    w.atom_table.setHorizontalHeaderLabels(['Atom', 'X (Å)', 'Y (Å)', 'Z (Å)'])
    w.atom_table.horizontalHeaderItem(0).setToolTip('* marks a mixed / partial-occupancy site. Hover a row for all element fractions and vacancy.')
    coordinate_font = w.atom_table.font()
    coordinate_font.setPointSizeF(max(8.0, coordinate_font.pointSizeF() - 1))
    w.atom_table.setFont(coordinate_font)
    metrics = w.atom_table.fontMetrics()
    row_height = max(20, metrics.height() + 4)
    w.atom_table.verticalHeader().hide()
    w.atom_table.verticalHeader().setMinimumSectionSize(row_height)
    w.atom_table.verticalHeader().setDefaultSectionSize(row_height)
    w.atom_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    w.atom_table.horizontalHeader().setStretchLastSection(False)
    w.atom_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    w.atom_table.horizontalHeader().setMinimumSectionSize(48)
    w.atom_table.setColumnWidth(0, max(68, metrics.horizontalAdvance('9999 Og') + 12))
    for column in (1, 2, 3):
        w.atom_table.setColumnWidth(column, metrics.horizontalAdvance('-1234.123456') + 14)
    w.atom_table.setStyleSheet(
        'QTableView { gridline-color: #E4E7EF; border: 1px solid #D7DDE6; '
        'selection-background-color: #E2E2F0; selection-color: #303853; alternate-background-color: #F9FAFC; } '
        'QTableView::item { padding: 0px 3px; } '
        'QHeaderView::section { padding: 2px 4px; background: #F0F2F7; color: #414B5F; '
        'border: none; border-right: 1px solid #D7DDE6; border-bottom: 1px solid #D7DDE6; }')
    w.atom_table.setAlternatingRowColors(True)
    w.atom_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    w.atom_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    w.atom_table.itemChanged.connect(w._coordinate_edited)
    w.atom_table.itemSelectionChanged.connect(w._table_selected)
    w.atom_table.itemDoubleClicked.connect(w._coordinate_atom_activated)
    w.tabs.addTab(w.atom_table, 'Coordinates')
    w.info_view = ResultsText()
    w.tabs.addTab(w.info_view, 'Results')
    lower_panel = GlassPanel(horizontal=True)
    # The settings can scroll on narrow desktops without widening the main window.
    lower_panel.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    lower_layout = QVBoxLayout(lower_panel)
    lower_layout.setContentsMargins(0, 0, 0, 0)
    lower_layout.setSpacing(4)
    w.lower_splitter = QSplitter(Qt.Orientation.Horizontal)
    w.lower_splitter.setChildrenCollapsible(False)
    w.bottom_control_tabs = WorkspaceTabs()
    w.bottom_control_tabs.setDocumentMode(True)
    w.bottom_control_tabs.tabBar().setUsesScrollButtons(True)
    w.lower_splitter.addWidget(w.bottom_control_tabs)
    w.inspector_splitter = QSplitter(Qt.Orientation.Horizontal)
    w.inspector_splitter.setChildrenCollapsible(False)
    w.inspector_splitter.addWidget(w.tabs)
    from .selection_panel import SelectionPanel, FragmentPanel
    from .atoms_selection_panel import AtomsSelectionPanel
    w.selection_tabs = WorkspaceTabs()
    for tab_widget in (w.bottom_control_tabs, w.tabs, w.selection_tabs):
        style_tabs(tab_widget)
    w.selection_tabs.setDocumentMode(True)
    w.selection_tabs.setMinimumWidth(230)
    w.selection_tabs.tabBar().setUsesScrollButtons(True)
    w.selection_panel = SelectionPanel()
    w.fragment_panel = FragmentPanel()
    w.atoms_selection_panel = AtomsSelectionPanel()
    w.selection_tabs.addTab(w.selection_panel, 'Selected')
    w.selection_tabs.addTab(w.fragment_panel, 'Fragments')
    w.selection_tabs.addTab(w.atoms_selection_panel, 'Query')
    w.atoms_selection_panel.selectionRequested.connect(w.select_named_fragment)
    w.atoms_selection_panel.expressionRequested.connect(w.select_by_expression)
    w.atoms_selection_panel.editingStarted.connect(w._pause_selection_playback)
    w.fragment_panel.saveRequested.connect(w.save_named_fragment)
    w.fragment_panel.deleteRequested.connect(w.delete_named_fragment)
    w.fragment_panel.selectRequested.connect(w.select_named_fragment)
    w.fragment_panel.moveRequested.connect(w.move_named_fragment)
    w.inspector_splitter.addWidget(w.selection_tabs)
    w.inspector_splitter.setSizes([350, 320])

    # Coordinates and Selected share a footer. The settings pane to their
    # left and the Data column can use the full remaining window height.
    from .workspace_footer import InspectorFooter
    inspectors = QWidget()
    column = QVBoxLayout(inspectors)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    column.addWidget(w.inspector_splitter, 1)
    w.footer_row = InspectorFooter(w)
    column.addWidget(w.footer_row)
    # The single footer row already accounts for the measurement controls.
    inspectors.setMinimumHeight(w.inspector_splitter.minimumSizeHint().height()
                                + w.footer_row.sizeHint().height())
    w.lower_splitter.addWidget(inspectors)
    w.lower_splitter.setSizes([355, 675])
    lower_layout.addWidget(w.lower_splitter, 1)
    w.structure_page.addWidget(lower_panel)
    from .canvas_mode import CanvasMode
    w.canvas_mode = CanvasMode(w, lower_panel)
    w.structure_page.setSizes([660, 190])


def build_workspace(w):
    """Complete the shell on the GUI thread, without replacing the Data tab."""
    from .atom_panel import AtomPanel
    from .display_panels import build_style, build_axes, build_labels, build_geometry, build_scene, build_view, build_appearance
    sidebar_tabs = w.sidebar_tabs
    centre = w.canvas_stack
    for index in reversed(range(1, sidebar_tabs.count())):
        page = sidebar_tabs.widget(index)
        sidebar_tabs.removeTab(index)
        page.deleteLater()
    w._atom_panel = AtomPanel()
    w._atom_panel.selectionChanged.connect(w._atom_panel_selected)
    w._atom_panel.appearanceChanged.connect(w._change_atom_appearance)
    w._atom_panel.elementColorRequested.connect(w.pick_element_colour)
    w._atom_panel.resetRequested.connect(w._reset_atom_appearance)
    sidebar_tabs.addTab(w._atom_panel, 'Atoms')
    w.structure_page = QSplitter(Qt.Orientation.Vertical)
    centre.addWidget(w.structure_page)
    _build_result_page(w, centre)
    _build_inspector(w)

    def control_page(title):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(10, 12, 10, 10)
        layout.setSpacing(10)
        scroll.setWidget(body)
        target = w.bottom_control_tabs if title in ('Axes / Color Bar', 'Labels', 'Scene', 'View', 'Appearance') else sidebar_tabs
        target.addTab(scroll, title)
        return layout

    build_style(w, control_page('Style'))
    build_axes(w, control_page('Axes / Color Bar'))
    build_labels(w, control_page('Labels'))
    field_outer = control_page('Field')
    w._pending_field_layout = field_outer
    w.canvas_stack.currentChanged.connect(
        lambda index: w._ensure_field_panel() if w.canvas_stack.widget(index) is w.structure_page else None)
    field_index = sidebar_tabs.count() - 1
    sidebar_tabs.currentChanged.connect(
        lambda index: w._ensure_field_panel() if index == field_index else None)
    build_geometry(w, control_page('Geometry'))
    tips = ('Element list, box selection and per-atom appearance',
            'Structure style, material, bond search and colors',
            'Scalar fields, orbitals, slices and profiles',
            'Transform coordinates, adjust vacuum and fit a plane')
    for index, tip in enumerate(tips, 1):
        sidebar_tabs.setTabToolTip(index, tip)
    w.tabs.setTabToolTip(0, 'Click a heading to sort. Double-click XYZ to edit, or an atom name to reveal it in Atoms.')
    w.selection_tabs.setTabToolTip(0, 'Selected atoms, positions and constraints')
    w.selection_tabs.setTabToolTip(1, 'Save, recall or reorder named atom groups')
    w.selection_tabs.setTabToolTip(2, 'Select by expression, atom number or element index')
    w._install_restored_controls()
    w._install_crystal_controls()
    build_scene(w, control_page('Scene'))
    build_view(w, control_page('View'))
    build_appearance(w, control_page('Appearance'))
    # QScrollArea makes its content opaque by default. Expose only the
    # controls' backing, leaving the coordinate table and results opaque.
    for tabs in (w.sidebar_tabs, w.bottom_control_tabs):
        for index in range(tabs.count()):
            page = tabs.widget(index)
            if isinstance(page, QScrollArea) and page.widget() is not None:
                page.viewport().setAutoFillBackground(False)
                page.widget().setAutoFillBackground(False)
    for tabs in (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs):
        for index in range(tabs.count()):
            if not tabs.tabToolTip(index):
                tabs.setTabToolTip(index, '')
    w._init_document_views()
    w._install_annotation_actions()
    w._sync_color_controls()
    compact_panel_sliders(sidebar_tabs, w.bottom_control_tabs)
    compact_panel_editors(w.bottom_control_tabs)
    # Keep each lower control row accessible when the splitter is narrowed.
    pages = [w.bottom_control_tabs.widget(i) for i in range(w.bottom_control_tabs.count())]
    control_width = max(page.widget().minimumSizeHint().width() + 2 * page.frameWidth()
                        + page.verticalScrollBar().sizeHint().width() for page in pages)
    tab_border = w.style().pixelMetric(QStyle.PixelMetric.PM_DefaultFrameWidth)
    w._control_row_width = max(control_width + 2 * tab_border,
                               w.bottom_control_tabs.tabBar().sizeHint().width() + 2 * tab_border)
    w.lower_splitter.installEventFilter(w)
    w._coordinate_viewport = w.atom_table.viewport()
    w._coordinate_viewport.installEventFilter(w)
    w.atom_table.verticalScrollBar().valueChanged.connect(w._trajectory_table_visible)
    w.tabs.currentChanged.connect(w._trajectory_table_visible)
    w.tabs.currentChanged.connect(lambda *_: w.info_view.ensure_text() if w.tabs.currentWidget() is w.info_view else None)
    w.sidebar_tabs.currentChanged.connect(w._trajectory_atom_tab_changed)

    update_commands(w)
    apply_states(w, selection_commands(None, 0, editable=False))
