"""Construct display and geometry editors. Geometry and view actions stay distinct."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QSlider, QCheckBox, QDoubleSpinBox,
    QPushButton, QSpinBox, QGroupBox, QFormLayout, QToolButton, QSizePolicy, QMenu,
)
from .panel_controls import PanelComboBox
from .atom_appearance import LABEL_MODES
from .style_presets import (BUILTIN_PRESETS, CUSTOM_KEY, DEFAULT_PRESET, STYLE_MODES,
                            ATOM_PALETTES, BOND_PALETTES, SURFACE_FINISHES, snapshot)


def _group(outer, name):
    group = QGroupBox(name)
    form = QFormLayout(group)
    form.setContentsMargins(5, 9, 5, 9)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    outer.addWidget(group)
    return form


def build_style(w, display_outer):
    display_outer.setContentsMargins(4, 12, 4, 10)
    form = _group(display_outer, 'Structure style')
    w._custom_style_state = snapshot(w.render_options)
    w.preset_combo = PanelComboBox()
    w.preset_combo.setMinimumWidth(60)
    w.preset_combo.setToolTip('Choose a complete appearance profile. Structure data and bond cutoffs are unchanged.')
    w.preset_combo.addItem('Custom (manual)', CUSTOM_KEY)
    for name in BUILTIN_PRESETS:
        w.preset_combo.addItem(name, name)
    for name in w._user_style_presets:
        w.preset_combo.addItem(f'My style: {name}', name)
    w.preset_combo.setCurrentIndex(w.preset_combo.findData(DEFAULT_PRESET))
    w.preset_combo.currentIndexChanged.connect(w._choose_style_preset)
    preset_row = QHBoxLayout()
    preset_row.setSpacing(4)
    preset_row.addWidget(QLabel('Preset'))
    preset_row.addWidget(w.preset_combo)
    save_style = QToolButton()
    save_style.setText('Save…')
    save_style.setToolTip('Save current appearance as preset…')
    save_style.clicked.connect(w._save_style_preset)
    w.delete_style_button = QToolButton()
    w.delete_style_button.setText('Delete…')
    w.delete_style_button.setToolTip('Delete saved preset…')
    w.delete_style_button.setEnabled(bool(w._user_style_presets))
    w.delete_style_button.clicked.connect(w._delete_style_preset)
    preset_row.addWidget(save_style)
    preset_row.addWidget(w.delete_style_button)
    preset_row.addStretch(1)
    form.addRow(preset_row)
    w.style_combo = PanelComboBox()
    w.style_combo.addItems(STYLE_MODES)
    w.style_combo.currentTextChanged.connect(lambda s: w._set_option('style', s))
    form.addRow('Style', w.style_combo)
    from .numeric_controls import CenteredScaleSlider
    w.atom_slider = CenteredScaleSlider(20, 45, 180)
    w.atom_slider.setValue(round(w.render_options.atom_scale * 100))
    w.atom_slider.valueChanged.connect(lambda v: w._set_option(
        'space_filling_scale' if w.render_options.style == 'Space filling' else 'atom_scale', v / 100))
    form.addRow('Atom size', w.atom_slider)
    w.sf_radii_combo = PanelComboBox()
    w.sf_radii_combo.addItems(['Atomic', 'Ionic', 'van der Waals'])
    w.sf_radii_combo.setToolTip('VESTA 3.5.8 radius table. Space filling uses 100% at Atom size 100%; ionic values represent preset oxidation/coordination states.')
    w.sf_radii_combo.setEnabled(False)
    w.sf_radii_combo.currentTextChanged.connect(lambda v: w._set_option('space_filling_radii', v))
    form.addRow('VESTA radii', w.sf_radii_combo)
    w.bond_slider = CenteredScaleSlider(3, 5, 35, decimals=1)
    w.bond_slider.setValue(round(w.render_options.bond_scale * 100))
    w.bond_slider.valueChanged.connect(lambda v: w._set_option('bond_scale', v / 100))
    form.addRow('Bond thickness', w.bond_slider)
    w.atom_palette_combo = PanelComboBox()
    w.atom_palette_combo.addItems(ATOM_PALETTES)
    w.atom_palette_combo.setToolTip('Default separates common metals by hue. Select another palette or edit individual element colors.')
    w.atom_palette_combo.currentTextChanged.connect(
        lambda val: w._set_option('atom_palette', val))
    form.addRow('Atom colors', w.atom_palette_combo)
    w.bond_palette_combo = PanelComboBox()
    w.bond_palette_combo.addItems(BOND_PALETTES)
    w.bond_palette_combo.currentTextChanged.connect(
        lambda val: w._set_option('bond_palette', val))
    form.addRow('Bond colors', w.bond_palette_combo)
    form = _group(display_outer, 'Surface appearance')
    w.finish_combo = PanelComboBox()
    w.finish_combo.addItems(SURFACE_FINISHES)
    w.finish_combo.setCurrentText(w.render_options.surface_finish)
    w.finish_combo.currentTextChanged.connect(
        lambda val: w._set_option('surface_finish', val))
    form.addRow('Surface finish', w.finish_combo)
    w.highlight_slider = QSlider(Qt.Orientation.Horizontal)
    w.highlight_slider.setRange(0, 100)
    w.highlight_slider.setValue(round(w.render_options.highlight_size))
    w.highlight_slider.setAccessibleName('Highlight size')
    w.highlight_slider.setToolTip('Left narrows the light spots. Right broadens them. The midpoint restores the material default.')
    w.highlight_slider.valueChanged.connect(lambda value: w._set_option('highlight_size', value))
    form.addRow('Highlight size', w.highlight_slider)
    w.highlight_brightness_slider = QSlider(Qt.Orientation.Horizontal)
    w.highlight_brightness_slider.setRange(0, 100)
    w.highlight_brightness_slider.setValue(round(w.render_options.highlight_brightness))
    w.highlight_brightness_slider.setAccessibleName('Highlight brightness')
    w.highlight_brightness_slider.setToolTip('Adjust the strength of the white reflections. The midpoint uses the material default.')
    w.highlight_brightness_slider.valueChanged.connect(lambda value: w._set_option('highlight_brightness', value))
    form.addRow('Highlight brightness', w.highlight_brightness_slider)
    form = _group(display_outer, 'Bonds')
    w.bond_model_combo = PanelComboBox()
    w.bond_model_combo.addItems(['Chemcraft pair ranges', 'Covalent radii'])
    w.bond_model_combo.setToolTip('Ordinary-bond limits from Chemcraft b816bt. Explicit element-pair rules override these limits. Hydrogen bonds are controlled separately.')
    w.bond_model_combo.currentTextChanged.connect(lambda v: w._set_option('bond_model', v))
    form.addRow('Bond search', w.bond_model_combo)
    w.cutoff_slider = CenteredScaleSlider(10, 93, 500)
    w.cutoff_slider.setValue(round(w.render_options.bond_cutoff * 100))
    w.cutoff_slider.valueChanged.connect(lambda v: w._set_option('bond_cutoff', v / 100))
    w.cutoff_slider.setToolTip('Distance multiplier, 0.10–5.00. Periodic structures default to ×0.83 and isolated structures to ×0.93 of Chemcraft’s ordinary-bond limits. Changing this rebuilds automatic bonds; manual bonds and element-pair rules remain.')
    w.cutoff_spin=QDoubleSpinBox()
    w.cutoff_spin.setRange(.10,5.)
    w.cutoff_spin.setDecimals(2);w.cutoff_spin.setSingleStep(.05)
    w.cutoff_spin.setValue(w.render_options.bond_cutoff);w.cutoff_spin.setKeyboardTracking(False)
    w.cutoff_spin.setToolTip(w.cutoff_slider.toolTip())
    w.cutoff_spin.valueChanged.connect(lambda v:w._set_option('bond_cutoff',v))
    cutoff_row=QHBoxLayout();cutoff_row.addWidget(w.cutoff_slider,1);cutoff_row.addWidget(w.cutoff_spin)
    form.addRow('Bond cutoff ×',cutoff_row)
    w.bond_check = QCheckBox('Display bonds')
    w.bond_check.setChecked(True)
    w.bond_check.toggled.connect(lambda v: w._set_option('bonds', v))
    form.addRow(w.bond_check)
    w.bond_length_check = QCheckBox('Show bond lengths (Å)')
    w.bond_length_check.setToolTip('Label visible bonds whose two atoms are selected.')
    w.bond_length_check.toggled.connect(lambda enabled: w._set_option('bond_lengths', enabled))
    form.addRow(w.bond_length_check)
    w.hbond_check = QCheckBox('Automatic hydrogen bonds (dashed)')
    w.hbond_check.setChecked(False)
    w.hbond_check.toggled.connect(lambda v: w._set_option('hydrogen_bonds', v))
    form.addRow(w.hbond_check)
    manual_bond_help = QLabel('Ctrl+H draws/removes a manual dashed link '
                              'between two selected atoms.')
    manual_bond_help.setWordWrap(True)
    form.addRow(manual_bond_help)
    display_outer.addStretch(1)


def build_axes(w, axes_outer):
    from .axis_controls import CoordinateAxesControls
    w.coordinate_axes = CoordinateAxesControls(w.render_options)
    w.coordinate_axes.optionChanged.connect(w._set_option)
    axes_outer.addWidget(w.coordinate_axes)
    w.field_legend_button = QPushButton('Color bar units, font and position…')
    w.field_legend_button.clicked.connect(w._edit_field_legend)
    axes_outer.addWidget(w.field_legend_button)
    axes_outer.addStretch(1)


def build_labels(w, labels_outer):
    labels_group = QGroupBox('Default atom labels')
    labels_form = QFormLayout(labels_group)
    w.label_combo = PanelComboBox()
    w.label_combo.addItems(LABEL_MODES)
    w.label_combo.setPlaceholderText('Saved label')
    w.label_combo.currentTextChanged.connect(lambda v: w._set_option('labels', v))
    labels_form.addRow('Atom labels', w.label_combo)
    w.label_font_combo = PanelComboBox()
    w.label_font_combo.addItems(['Arial', 'Courier', 'Times'])
    w.label_font_combo.setPlaceholderText('Saved font')
    w.label_font_combo.currentTextChanged.connect(w._set_standard_label_font)
    labels_form.addRow('Label font', w.label_font_combo)
    w.label_size_spin = QSpinBox()
    w.label_size_spin.setRange(8, 72)
    w.label_size_spin.setValue(15)
    w.label_size_spin.valueChanged.connect(lambda n: w._set_option('label_font_size', n))
    label_row = QHBoxLayout()
    label_row.setSpacing(4)
    label_row.addWidget(QLabel('Size (pt)'))
    w.label_size_spin.setAccessibleName('Label size (pt)')
    w.label_size_spin.setFixedWidth(w.label_size_spin.sizeHint().width())
    label_row.addWidget(w.label_size_spin)
    w.label_bold_check = QCheckBox('Bold text')
    w.label_bold_check.setChecked(True)
    w.label_bold_check.toggled.connect(lambda v: w._set_option('label_bold', v))
    label_row.addWidget(w.label_bold_check)
    w.label_color_btn = QPushButton('Label text color…')
    w.label_color_btn.clicked.connect(w.pick_label_colour)
    label_row.addWidget(QLabel('Color'))
    label_row.addWidget(w.label_color_btn)
    label_row.addStretch(1)
    labels_form.addRow(label_row)

    labels_outer.addWidget(labels_group)
    labels_outer.addStretch(1)


def build_geometry(w, edit_outer):
    measurements = QGroupBox('Fragment and coordinates')
    m_layout = QVBoxLayout(measurements)
    w.mirror_btn = QPushButton('Mirror selected fragment…')
    w.mirror_btn.clicked.connect(w.mirror_selected_fragment)
    w.mirror_btn.setEnabled(False)
    m_layout.addWidget(w.mirror_btn)
    w.rotate_axis_btn = QPushButton('Rotate about selected axis…')
    w.rotate_axis_btn.clicked.connect(w.rotate_about_selected_axis)
    w.rotate_axis_btn.setToolTip('Select axis atoms first, then optional moving fragment seeds, in that order.')
    m_layout.addWidget(w.rotate_axis_btn)
    w.dihedral_btn = QPushButton('Preview dihedral rotation…')
    w.dihedral_btn.clicked.connect(w.set_selected_dihedral)
    w.dihedral_btn.setToolTip('Select four atoms in order; rotate the last-side fragment around the middle bond.')
    m_layout.addWidget(w.dihedral_btn)
    w.origin_btn = QPushButton('Move selected atom to (0, 0, 0)')
    w.origin_btn.clicked.connect(w.move_selected_to_origin)
    m_layout.addWidget(w.origin_btn)
    alignment_row = QHBoxLayout()
    w.align_combo = PanelComboBox()
    for axis in ('X', 'Y', 'Z', 'a', 'b', 'c'):
        w.align_combo.addItem(axis)
    w.align_btn = QPushButton('Align 1st → 2nd')
    w.align_btn.clicked.connect(w.align_selected_pair)
    alignment_row.addWidget(w.align_combo)
    alignment_row.addWidget(w.align_btn)
    m_layout.addLayout(alignment_row)
    w.reorient_btn=QPushButton('Set origin + X/Z axes…')
    w.reorient_btn.setToolTip('Select origin, X hint, Z in order, or enter atom indices. Uses a proper rotation of the complete crystal; also accepts a rotation matrix from the analyzer script.')
    w.reorient_btn.clicked.connect(w.configure_coordinate_reorientation)
    m_layout.addWidget(w.reorient_btn)
    w.vacuum_btn=QPushButton('Modify slab vacuum…');w.vacuum_btn.setEnabled(False)
    w.vacuum_btn.clicked.connect(w.configure_vacuum);m_layout.addWidget(w.vacuum_btn)
    from .position_edits import DISPLACEMENT
    displace_row = QHBoxLayout()
    displace_row.addWidget(QLabel('Displacement'))
    w.displacement_spin = QDoubleSpinBox()
    w.displacement_spin.setDecimals(4)
    w.displacement_spin.setRange(0.0001, 9999)
    w.displacement_spin.setSingleStep(.01)
    w.displacement_spin.setValue(DISPLACEMENT)
    w.displacement_spin.setSuffix(' Å')
    w.displacement_spin.setAccessibleName('Random displacement magnitude')
    displace_row.addWidget(w.displacement_spin)
    displace_row.addStretch()
    m_layout.addLayout(displace_row)
    m_layout.addWidget(_command_button(w.random_displace_action), 0, Qt.AlignmentFlag.AlignLeft)
    edit_outer.addWidget(measurements)
    w._build_selection_plane_controls(edit_outer)
    edit_outer.addStretch(1)


def _command_button(action):
    button = QToolButton()
    button.setDefaultAction(action)
    return button


def _gradient_icon(mode, first, end):
    """Draw a small preview once when the Scene tab is created."""
    from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap, QRadialGradient
    preview = QPixmap(32, 16)
    if mode in ('Radial', 'Glow'):
        fill = QRadialGradient(16, 8, 16 if mode == 'Radial' else 18)
    elif mode == 'Vertical':
        fill = QLinearGradient(0, 16, 0, 0)
    else:
        fill = QLinearGradient(0, 0, 32, 0)
    fill.setColorAt(0, QColor(first))
    fill.setColorAt(1, QColor(end))
    painter = QPainter(preview)
    painter.fillRect(preview.rect(), fill)
    painter.setPen(QColor(60, 75, 95, 65))
    painter.drawRect(0, 0, 31, 15)
    painter.end()
    return QIcon(preview)


def _background_controls(w, form):
    from PySide6.QtCore import QSize
    from .backgrounds import BACKGROUND_MODES, BACKGROUND_PRESETS
    colors = QHBoxLayout()
    colors.setSpacing(4)
    w.bg_mode = PanelComboBox()
    w.bg_mode.setFixedWidth(106)
    w.bg_mode.addItems(BACKGROUND_MODES)
    w.bg_mode.setAccessibleName('Background mode')
    w.bg_mode.setToolTip('Vertical goes from bottom to top, horizontal from left to right. '
                         'Radial fades from the center to the edges, Glow to the corners.')
    w.bg_mode.currentTextChanged.connect(lambda mode: w._set_option('background_mode', mode))
    w.bg_btn = QPushButton()
    w.bg_btn.clicked.connect(lambda: w.pick_background())
    w.bg_swap = QToolButton()
    w.bg_swap.setText('⇄')
    w.bg_swap.setFixedSize(26, 26)
    w.bg_swap.setAccessibleName('Swap background colors')
    w.bg_swap.setToolTip('Swap background colors')
    w.bg_swap.clicked.connect(w._swap_background)
    w.bg_end_btn = QPushButton()
    w.bg_end_btn.clicked.connect(lambda: w.pick_background('background_end'))
    for widget in (w.bg_mode, w.bg_btn, w.bg_swap, w.bg_end_btn):
        colors.addWidget(widget)
    colors.addStretch()
    form.addRow('Background color', colors)
    w.bg_preset = PanelComboBox()
    w.bg_preset.setFixedWidth(126)
    w.bg_preset.setIconSize(QSize(32, 16))
    w.bg_preset.setAccessibleName('Gradient preset')
    w.bg_preset.addItem('Choose…')
    for name, values in BACKGROUND_PRESETS.items():
        w.bg_preset.addItem(_gradient_icon(*values), name)
    w.bg_preset.model().item(0).setEnabled(False)
    w.bg_preset.currentTextChanged.connect(w._choose_gradient)
    w.bg_random = QToolButton()
    w.bg_random.setText('Random')
    w.bg_random.setAccessibleName('Random background')
    w.bg_random.setToolTip('Pick new colors in the current mode. Use the arrow for a random solid or gradient.')
    w.bg_random.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
    w.bg_random.clicked.connect(lambda: w._randomize_background())
    choices = QMenu(w.bg_random)
    choices.addAction('Random solid', lambda: w._randomize_background('solid'))
    choices.addAction('Random gradient', lambda: w._randomize_background('gradient'))
    w.bg_random.setMenu(choices)
    presets = QHBoxLayout()
    presets.setSpacing(4)
    presets.addWidget(w.bg_preset)
    presets.addWidget(w.bg_random)
    presets.addStretch()
    form.addRow('Gradient preset', presets)


def build_scene(w, outer):
    outer.setContentsMargins(10, 7, 10, 6)
    form = QFormLayout()
    form.setVerticalSpacing(4)
    outer.addLayout(form)
    w.cell_check = QCheckBox('Show unit cell')
    w.cell_check.setChecked(True)
    w.cell_check.toggled.connect(lambda v: w._set_option('unit_cell', v))
    form.addRow(w.cell_check)
    _background_controls(w, form)
    charge_row = QHBoxLayout()
    charge_row.addWidget(QLabel('Net charge (electron parity)'))
    w.charge_spin = QSpinBox()
    w.charge_spin.setRange(-999, 999)
    w.charge_spin.setEnabled(False)
    w.charge_spin.setToolTip(
        'Used for electron parity. Defaults to the file charge; otherwise assumes neutral.')
    w.charge_spin.valueChanged.connect(w._set_net_charge)
    charge_row.addWidget(w.charge_spin)
    charge_row.addStretch()
    form.addRow(charge_row)
    form.addRow(_command_button(w.atom_legend_action))
    outer.addStretch(1)


def build_view(w, outer):
    form = _group(outer, 'Camera')
    directions = QHBoxLayout()
    for action in w.axis_actions.values():
        directions.addWidget(_command_button(action))
    directions.addStretch()
    form.addRow('Look along axis', directions)
    fit = QHBoxLayout()
    for action in (w.nearest_axis_action, w.fit_action, w.isometric_action):
        fit.addWidget(_command_button(action))
    fit.addStretch()
    form.addRow(fit)
    projection = QHBoxLayout()
    for action in w.projection_actions.values():
        projection.addWidget(_command_button(action))
    projection.addStretch()
    form.addRow('Projection', projection)
    from .view_rotation_controls import ViewRotationControls
    w.rotation_controls = ViewRotationControls(w.rotate_view_step)
    outer.addWidget(w.rotation_controls)
    outer.addStretch(1)


def build_appearance(w, outer):
    """Expose lighting and annotations through the existing document actions."""
    outer.setContentsMargins(7, 5, 7, 4)
    outer.setSpacing(0)
    columns = QHBoxLayout()
    columns.setSpacing(6)
    outer.addLayout(columns)
    for title, actions in (('Lighting', w.light_actions), ('Canvas text', w.canvas_text_actions)):
        group = QGroupBox(title)
        buttons = QVBoxLayout(group)
        buttons.setContentsMargins(6, 3, 6, 4)
        buttons.setSpacing(2)
        for action in actions:
            button = _command_button(action)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setToolTip(('Toggle light · ' if action.isCheckable() else '') + action.text())
            button.setStyleSheet("""
                QToolButton { color: #37405A; padding: 2px 5px; border-radius: 3px;
                    border: 1px solid #CFD5E2; background: rgba(255,255,255,174); }
                QToolButton:hover, QToolButton:focus { border-color: #A4A2C1; }
                QToolButton:checked { background: #E6E5F1; border-color: #B5B3CD; color: #343A59; }
                QToolButton:pressed { background: #DADBEA; }
                QToolButton:disabled { color: #818899; border-color: #DFE0E9; }
            """)
            buttons.addWidget(button)
        columns.addWidget(group, 1)
    outer.addStretch(1)
