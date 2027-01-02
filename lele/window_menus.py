"""Main navigation. Each command is registered once, including its shortcut.

Document/tree and canvas context menus have explicit targets and live with
their respective views. Permanent menu entries are all defined here.
"""
from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QKeySequence

from . import APP_MANUAL_URL, APP_REPOSITORY_URL
from .citation import show_citation
from .workspace_keys import ADD_ATOM_KEY, MENU_LABELS, underline_shortcuts


def _add(owner, menu, title, callback, shortcut=None):
    action = QAction(title, owner)
    # QAction.triggered carries a boolean. Commands with an optional document,
    # file suffix or mode must receive their own defaults, never this boolean.
    action.triggered.connect(lambda _checked=False: callback())
    if shortcut:
        action.setShortcut(QKeySequence(shortcut))
        # Use the same QAction for the menu and the main window. Hidden menus
        # cannot dispatch shortcuts on their own while F11 is active.
        if menu is not owner:
            owner.addAction(action)
    menu.addAction(action)
    return action


def _open_link(w, url):
    if not QDesktopServices.openUrl(QUrl(url)):
        from .dialog_policy import QMessageBox
        QMessageBox.warning(w, 'Cannot open link', f'Open this address in your browser:\n{url}')


def _help_links(w):
    w.link_menu = w.help_menu.addMenu('Link')
    links = (
        ('Periodic Table', 'https://sjzhang0905.dpdns.org/tools/periodic-table/'),
        ('Unit Converter', 'https://sjzhang0905.dpdns.org/tools/unit-converter/'),
        ('GitHub Repo', APP_REPOSITORY_URL),
        ('Manual', APP_MANUAL_URL),
        ('Scientific Computing Services', 'https://www.shiyanjia.com/simulate.html'),
    )
    for label, url in links:
        action = _add(w, w.link_menu, label, lambda address=url: _open_link(w, address))
        action.setStatusTip(url)


def install_menus(w):
    bar = w.menuBar()
    underline_shortcuts(bar)
    w.file_menu, w.edit_menu, w.analysis_menu, w.help_menu = map(bar.addMenu, MENU_LABELS)
    _file(w, w.file_menu)
    _edit(w, w.edit_menu)
    _display_actions(w)
    _analysis(w, w.analysis_menu)
    _add(w, w.help_menu, 'Help and shortcuts…', w.help_dialog)
    _add(w, w.help_menu, 'Atom selection syntax…', w.show_selection_expression_help)
    _help_links(w)
    _add(w, w.help_menu, 'Citation…', lambda: show_citation(w))
    _add(w, w.help_menu, 'Licenses and acknowledgements…', w.show_licenses)


def _file(w, menu):
    w.open_action = _add(w, menu, 'Open…', w.open_dialog, 'Ctrl+O')
    w.open_action.setStatusTip('Open structures, calculations or a LELE project')
    # The common picker accepts .lele. Keep the project-only keyboard shortcut.
    w.open_project_action = _add(w, w, 'Open project…', w.open_project_dialog, 'Ctrl+Alt+O')
    w._project_path = None
    w.save_project_action = _add(w, menu, 'Save project…', w.save_project_dialog, 'Ctrl+Alt+S')
    w.save_project_as_action = _add(w, menu, 'Save project as…',
                                   lambda: w.save_project_dialog(force_dialog=True))
    menu.addSection('Current view')
    w.export_action = _add(w, menu, 'Export structure…', w.export_dialog, 'Ctrl+Shift+S')
    w.png_action = _add(w, menu, 'Save PNG…', w.save_png, 'Ctrl+S')
    w.gif_action = _add(w, menu, 'Export animation GIF…', w.save_gif)
    menu.addSection('All loaded structures')
    w.convert_all_action = _add(w, menu, 'Export all…', w.convert_all_dialog)
    w.export_png_all_action = _add(w, menu, 'Save all views as PNG…', w.export_png_all_dialog)
    for action in menu.actions()[1:]:
        if not action.isSeparator():
            action.setEnabled(False)

    def save_defaults(reset=False):
        from .overall_settings import save
        save(w, reset=reset)
    overall = menu.addMenu('Overall settings')
    w.apply_all_action = _add(w, overall, 'Apply to all', w.apply_to_all)
    w.apply_all_action.setStatusTip('Copy the current view, style, lights, boundaries and axes to all loaded structures')
    overall.addSeparator()
    _add(w, overall, 'Save current display as defaults', save_defaults)
    _add(w, overall, 'Restore factory defaults', lambda: save_defaults(reset=True))


def _edit(w, menu):
    w.undo_action = _add(w, menu, 'Undo edit', w.undo_edit, 'Ctrl+Z')
    w.redo_action = _add(w, menu, 'Redo edit', w.redo_edit, 'Ctrl+Shift+Z')
    menu.addSection('Selection')
    w.select_all_action = _add(w, menu, 'Select all atoms', w.select_all_atoms, 'Ctrl+A')
    w.invert_action = _add(w, menu, 'Invert atom selection', w.invert_selection, 'Ctrl+I')
    w.fragment_action = _add(w, menu, 'Select connected fragment(s)', w.select_connected_fragment, 'Ctrl+G')
    w.select_fixed_action = _add(w, menu, 'Select fully fixed atoms', w.select_fixed_atoms, 'Ctrl+Alt+F')
    w.clear_action = _add(w, menu, 'Clear selection', w.clear_selection)
    # Box select has its visible switch in Atoms. Escape also ends placement.
    w.box_select_action = QAction('Box select atoms', w)
    w.box_select_action.setCheckable(True)
    w.box_select_action.setShortcut(QKeySequence('Ctrl+Shift+B'))
    w.box_select_action.toggled.connect(w._set_box_select)
    w.addAction(w.box_select_action)
    w.box_select_action.setEnabled(False)
    w.cancel_pointer_action_key = _add(w, menu, 'Cancel pointer tool', w.cancel_pointer_action, 'Esc')

    menu.addSection('Atoms and bonds')
    w.add_atom_action = _add(w, menu, 'Add atom…', w.choose_atom_to_add, ADD_ATOM_KEY)
    w.copy_action = _add(w, menu, 'Copy selected atoms', w.copy_selected_atoms, 'Ctrl+C')
    w.paste_action = _add(w, menu, 'Paste atoms at next click', w.begin_paste_atoms, 'Ctrl+V')
    w.delete_action = _add(w, menu, 'Delete selection', w._delete_shortcut, 'Delete')
    w.apply_coordinates_action = _add(w, menu, 'Apply new coordinates…', w.apply_new_coordinates_dialog)
    def displace_selected():
        from .position_edits import apply
        apply(w, distance=w.displacement_spin.value())
    w.random_displace_action = _add(w, w, 'Randomly displace selected atoms', displace_selected)
    fixed = menu.addMenu('Constraints')
    w.fix_atoms_action = _add(w, fixed, 'Fix selected atoms',
                              lambda: w.set_selected_atoms_fixed(True), 'Ctrl+F')
    w.unfix_atoms_action = _add(w, fixed, 'Clear fixed axes on selected atoms',
                                lambda: w.set_selected_atoms_fixed(False), 'Ctrl+Shift+F')
    bonds = menu.addMenu('Bonds')
    w.bond_action = _add(w, bonds, 'Toggle selected bonds', w.toggle_bonds, 'Ctrl+B')
    w.toggle_hbond_action = _add(w, bonds, 'Toggle selected hydrogen bond',
                                 w.toggle_hydrogen_bonds, 'Ctrl+H')
    w.rebuild_action = _add(w, bonds, 'Rebuild bonds from distances', w.rebuild_bonds)

    menu.addSection('Crystal')
    w.supercell_action = _add(w, menu, 'Build supercell…', w.build_supercell)
    w.cell_conversion_action = _add(w, menu, 'Convert crystal cell…', w.convert_crystal_cell)
    w.crystal_action = _add(w, menu, 'Crystal tools…', lambda: w._show_crystal_tools(0))
    for action in (*menu.actions(), *fixed.actions(), *bonds.actions()):
        if not action.isSeparator() and not action.menu():
            action.setEnabled(False)


def _display_actions(w):
    from .lighting import LIGHT_NAMES
    w.fit_action = _add(w, w, 'Fit to window', w.reset_camera)
    w.isometric_action = _add(w, w, 'Isometric view', w.isometric_view)
    w.projection_group = QActionGroup(w)
    w.projection_actions = {}
    for mode in ('Orthographic', 'Perspective'):
        action = _add(w, w, mode, lambda m=mode: w.set_projection(m))
        action.setCheckable(True)
        w.projection_group.addAction(action)
        w.projection_actions[mode] = action
    w.projection_actions['Orthographic'].setChecked(True)
    def nearest_axis():
        from .camera_views import align_nearest_camera
        return align_nearest_camera(w)

    w.nearest_axis_action = _add(w, w, 'Nearest axis', nearest_axis)
    w.nearest_axis_action.setToolTip(
        'Snap to the closest of ±a, ±b, ±c with the shortest rotation. Keep focus, zoom and projection.')
    w.nearest_axis_action.setEnabled(False)
    w.axis_actions = {}
    for axis in 'XYZabc':
        action = _add(w, w, axis, lambda a=axis: w.align_camera(a))
        action.setStatusTip(f'View from +{axis} without changing coordinates')
        w.axis_actions[axis] = action
    w.light_actions = []
    for i, name in enumerate(LIGHT_NAMES):
        action = QAction(name, w)
        action.setCheckable(True)
        action.setChecked(w.render_options.light_enabled[i])
        action.toggled.connect(lambda checked, index=i: w._set_light_enabled(index, checked))
        w.light_actions.append(action)
    w.atom_legend_action = _add(w, w, 'Atom legend…', w.show_atom_legend)
    w.add_text_action = _add(w, w, 'Add text…', w.add_canvas_text)
    w.edit_text_action = _add(w, w, 'Edit selected text…', w.edit_canvas_text)
    w.delete_text_action = _add(w, w, 'Delete selected text', w.delete_canvas_text)
    w.manage_text_action = _add(w, w, 'Choose text…', w.choose_canvas_text)
    w.canvas_text_actions = (w.add_text_action, w.manage_text_action, w.edit_text_action, w.delete_text_action)
    for action in (*w.canvas_text_actions, *w.axis_actions.values(), w.atom_legend_action,
                   w.fit_action, w.isometric_action):
        action.setEnabled(False)
    w.projection_group.setEnabled(False)


def _analysis(w, menu):
    w.overview_action = _add(w, menu, 'Calculation overview…', w.show_calculation_overview)
    menu.addSection('Structure and paths')
    w.kpoint_action = _add(w, menu, 'K-point mesh…', w.show_kpoint_mesh)
    w.bond_statistics_action = _add(w, menu, 'Bond-length statistics…', w.show_bond_statistics)
    w.neb_menu = menu.addMenu('NEB')
    w.vasp_neb_action = _add(w, w.neb_menu, 'VASP NEB from loaded outputs…', w.show_vasp_neb)
    w.vasp_neb_action.setStatusTip('Load two or more VASP output structures in Data')
    w.ssneb_action = _add(w, w.neb_menu, 'VASP SSNEB from loaded outputs…', w.show_ssneb)
    w.ssneb_action.setStatusTip('Choose the loaded OUTCAR files for one variable-cell band')
    w.cp2k_neb_action = _add(w, w.neb_menu, 'CP2K NEB path…', w.show_cp2k_neb)
    w.goat_action = _add(w, menu, 'GOAT conformer ensemble…', w.show_goat_results)
    w.hessian_action = _add(w, menu, 'Hessian history…', w.show_hessian_results)
    menu.addSection('Fields and surfaces')
    w.work_function_action = _add(w, menu, 'Work function…', w.show_work_function)
    w.esp_action = _add(w, menu, 'Electrostatic potential (ESP)…', lambda: w.open_field_pair('esp'))
    w.electron_hole_action = _add(w, menu, 'Electron–hole distribution…',
                                  lambda: w.open_field_pair('electron_hole'))
    w.stm_action = _add(w, menu, 'STM from VASP PARCHG…', w.show_stm)
    menu.addSection('Electronic structure')
    w.orbital_action = _add(w, menu, 'HOMO / LUMO and orbital energies…', w.show_orbital_energies)
    w.dipole_action = _add(w, menu, 'Dipole…', w.show_dipole)
    w.transition_action = _add(w, menu, 'Excited-state transitions…', w.show_transition_results)
    w.bond_order_action = _add(w, menu, 'Molecular bond orders…', w.show_bond_orders)
    w.soc_action = _add(w, menu, 'Spin–orbit coupling (SOC)…', w.show_soc_results)
    menu.addSection('Spectra and vibrations')
    w.spectra_menu = menu.addMenu('Spectra')
    w.spectrum_action = _add(w, w.spectra_menu, 'IR / Raman / UV-Vis spectra…', w.show_spectrum)
    w.nmr_action = _add(w, w.spectra_menu, 'NMR spectrum / shielding table…', w.show_nmr_results)
    w.xrd_action = _add(w, w.spectra_menu, 'Simulate powder XRD…', w.show_xrd)
    w.vibration_analysis_action = _add(w, menu, 'Find vibrations by selected atoms…', w.show_vibration_analysis)
    w.qe_reference_action = _add(w, menu, 'Assign QE phonon reference…', w.assign_qe_phonon_reference)
    for action in (*menu.actions(), *w.neb_menu.actions(), *w.spectra_menu.actions()):
        if not action.isSeparator() and not action.menu():
            action.setEnabled(False)


def apply_states(w, commands):
    for name, enabled in commands.items():
        getattr(w, name).setEnabled(bool(enabled))


def update_commands(w):
    from .workspace_commands import document_commands, result_hints
    geometry = w.frame is not None
    editable = geometry and w._active_vibration is None and not w._alignment_enabled()
    commands = document_commands(w.doc, w.frame, w.documents, editable=editable,
                                 batch_running=w._batch_exporting)
    apply_states(w, commands)
    for dialog in getattr(w, '_analysis_windows', ()):
        if hasattr(dialog, 'sync_kpoint_frame'):
            dialog.sync_kpoint_frame()
    from .result_availability import dimer_only
    is_dimer = dimer_only(w.doc)
    curve = 'Dimer curves' if is_dimer else 'Energy / RMS curves'
    w.energy_curve_button.setText(curve + '…')
    w.energy_curve_button.setToolTip('VTST dimer convergence, curvature and torque'
                                      if is_dimer else 'Energy and maximum/RMS convergence curves')
    for axis in 'XYZ':
        w.axis_actions[axis].setEnabled(geometry and bool(w.frame.symbols))
    if not geometry:
        w.results_hints.setText(result_hints(commands, curve))
