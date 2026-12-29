"""Command availability and result navigation without any Qt or VTK objects.

Keep document-wide analyses separate from operations that need the displayed
frame. A file can have frames while the currently selected energy row has none.
"""
from .result_availability import can_simulate_stm, has_curve_data, is_vasp_output


def document_commands(document, frame, documents, *, editable, batch_running=False):
    loaded = document is not None
    results = document.calculation_results if loaded else None
    geometry = frame is not None
    atoms = geometry and bool(frame.symbols)
    periodic = complete = xrd = False
    if atoms and any(frame.pbc):
        from .periodic_geometry import full_cell, periodic_basis
        periodic = periodic_basis(frame) is not None
        complete = full_cell(frame.cell)
        from .core import valid_lattice
        xrd = complete and all(frame.pbc) and valid_lattice(frame)
    any_frames = not batch_running and any(doc.frames for doc in documents)
    vasp_files = (doc for doc in documents if is_vasp_output(doc))
    multiple_vasp_outputs = next(vasp_files, None) is not None and next(vasp_files, None) is not None
    from .deferred_analysis import pending
    transitions = loaded and (pending(document, 'transitions') or any(s.transitions for s in document.electronic_spectra))
    vibrations = loaded and bool(document.vibrations)
    return {
        'save_project_action': bool(documents),
        'save_project_as_action': bool(documents),
        'apply_all_action': atoms and not batch_running and any(
            doc is not document and doc.frames for doc in documents),
        'convert_all_action': any_frames,
        'export_png_all_action': any_frames,
        'export_action': atoms,
        'png_action': geometry,
        'undo_action': loaded,
        'redo_action': loaded,
        'cancel_pointer_action_key': True,
        'add_atom_action': not loaded or editable,
        'paste_action': editable,
        'select_all_action': atoms,
        'box_select_action': atoms,
        'box_select_button': atoms,
        'clear_action': geometry,
        'delete_action': geometry,  # Canvas annotations can also be deleted.
        'rebuild_action': editable and atoms,
        'supercell_action': editable and periodic,
        'cell_conversion_action': editable and complete,
        'fit_action': geometry,
        'isometric_action': geometry,
        'projection_group': geometry,
        'atom_legend_action': atoms,
        'dipole_action': geometry or transitions or (loaded and bool(document.dipoles)),
        'overview_action': loaded,
        'kpoint_action': periodic,
        'bond_statistics_action': atoms,
        'bond_order_action': atoms and not periodic and (
            frame.info.get('source_kind') in ('orca_out', 'gaussian_out')
            or getattr(document, 'wavefunction', None) is not None),
        'vasp_neb_action': multiple_vasp_outputs,
        'ssneb_action': multiple_vasp_outputs,
        'cp2k_neb_action': True,  # These commands can select external files.
        'work_function_action': True,
        'esp_action': True,
        'electron_hole_action': True,
        'stm_action': can_simulate_stm(document),
        'xrd_action': xrd,
        'energy_curve_button': has_curve_data(document),
        'scan_curve_button': bool(getattr(results, 'scans', ())),
        'orbital_action': bool(getattr(results, 'orbitals', ())),
        'hessian_action': bool(getattr(results, 'hessians', ())),
        'qe_reference_action': bool(getattr(results, 'phonon_sets', ())),
        'goat_action': loaded and bool(document.conformer_ensembles),
        'soc_action': loaded and (pending(document, 'soc') or bool(document.soc_results)),
        'transition_action': transitions,
        'spectrum_action': transitions or vibrations,
        'nmr_action': loaded and (bool(document.nmr_results) or pending(document, 'nmr')),
    }


def selection_commands(frame, count, *, editable):
    atoms = frame is not None and bool(frame.symbols)
    selected = atoms and count > 0
    can_edit = editable and atoms
    vacuum = False
    if can_edit and any(frame.pbc):
        from .core import valid_lattice
        vacuum = valid_lattice(frame)
    return {
        'invert_action': atoms,
        'fragment_action': selected,
        'copy_action': selected,
        'select_fixed_action': atoms,
        'random_displace_action': can_edit and selected,
        'fix_atoms_action': can_edit and selected,
        'unfix_atoms_action': can_edit and selected,
        'apply_coordinates_action': can_edit,
        'bond_action': can_edit and count >= 2,
        'toggle_hbond_action': can_edit and count == 2,
        'mirror_btn': can_edit and selected,
        'origin_btn': can_edit and count == 1,
        'align_btn': can_edit and count == 2,
        'rotate_axis_btn': can_edit and count >= 2,
        'dihedral_btn': can_edit and count == 4,
        'reorient_btn': can_edit,
        'vacuum_btn': vacuum,
    }


def first_spectrum(document, requested=None):
    """Choose a plottable kind and calculation, including multi-job files."""
    for kind, field in (('IR', 'ir_intensity'), ('Raman', 'raman_activity')):
        if requested is not None and requested != kind:
            continue
        for i, analysis in enumerate(document.vibrations):
            if any(mode.frequency_cm1 > 0 and getattr(mode, field, None) is not None
                   for mode in analysis.modes):
                return kind, i
    if requested in (None, 'UV-Vis'):
        for i, spectrum in enumerate(document.electronic_spectra):
            if any(t.oscillator_strength is not None for t in spectrum.transitions):
                return 'UV-Vis', i
    return (requested or ('IR' if document.vibrations else 'UV-Vis')), 0


def result_hints(commands, curve="Energy / RMS curves"):
    """Point to the single permanent entry for each available analysis."""
    hints = []
    if commands['energy_curve_button']:
        hints.append('Data → ' + curve)
    names = [('overview_action', 'Calculation overview'), ('orbital_action', 'HOMO / LUMO'),
             ('transition_action', 'Excited-state transitions (CSV)'),
             ('qe_reference_action', 'QE phonon reference'),
             ('soc_action', 'SOC'), ('hessian_action', 'Hessian history'),
             ('goat_action', 'GOAT ensemble')]
    available = [label for key, label in names if commands[key]]
    if available:
        hints.append('Analysis → ' + '  ·  '.join(available))
    spectra = [label for key, label in (('spectrum_action', 'IR / Raman / UV-Vis'),
                                        ('nmr_action', 'NMR')) if commands[key]]
    if spectra:
        hints.append('Analysis → Spectra → ' + '  ·  '.join(spectra))
    if commands['dipole_action']:
        hints.append('Analysis → Dipole → Export dipole data')
    return '\n'.join(hints)
