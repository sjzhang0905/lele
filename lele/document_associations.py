"""Right-click scientific file actions for the selected document."""


def add_association_actions(menu, window, document):
    if document.wavecar is not None:
        from .wavecar_structure import associate as associate_wavecar
        menu.addAction('Associate periodic structure…', lambda: associate_wavecar(window, document))
    from .cp2k_band_files import is_band_candidate
    if is_band_candidate(document):
        menu.addAction('CP2K NEB path…', lambda: window.show_cp2k_neb(document))
        menu.addSeparator()
    from .result_availability import association_role, accepts_cell_reference
    role = association_role(document)
    if role:
        menu.addAction('Associate file…', lambda: window._associate_loaded_file(document))
        if accepts_cell_reference(document):
            menu.addAction('Associate unit cell…', lambda: window._associate_unit_cell(document))
        menu.addSeparator()
    if document.frames and not document.frames[0].info.get('neb_display_only'):
        menu.addAction('Associate atomic charges…', lambda: window._associate_charges(document))
        if role is None and not any(document.frames[0].pbc):
            from .multireference_workflow import associate
            menu.addAction('Associate ORCA multireference files…', lambda: associate(window, document))
        if document.format_name.upper().startswith(('VASP', 'POSCAR', 'CONTCAR')):
            from .dos_workflow import add_dos_actions
            add_dos_actions(menu, window, document)
            from .cohp_workflow import add_cohp_actions
            from .band_workflow import add_band_actions
            add_cohp_actions(menu, window, document)
            add_band_actions(menu, window, document)
    if window._can_add_esp_extrema(document):
        menu.addAction('Add ESP extrema…', lambda: window._add_esp_extrema(document))
        from .annotations import EspExtremum
        if any(isinstance(item, EspExtremum) for item in document.annotations):
            menu.addAction('ESP extrema units…', lambda: window._edit_extrema_units(document))
    from .deferred_analysis import pending
    if document.multireference or pending(document, 'multireference'):
        menu.addAction('ORCA multireference analysis…', lambda: window.show_multireference(document))
    if document.ssneb is not None:
        menu.addAction('Solid-state NEB path…', lambda: window.show_ssneb(document))
