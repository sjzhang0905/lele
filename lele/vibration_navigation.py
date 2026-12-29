"""Reference-frame selection and navigation into an individual vibration."""


def matching_frame(document, analysis):
    """Last matching printed geometry, or the last step for legacy readers."""
    last = len(document.frames) - 1
    if analysis.stage_index is None:
        return last
    import numpy as np
    reference = analysis.reference
    line = reference.info.get('vasp_reference_source_line')
    for i in range(last, -1, -1):
        frame = document.frames[i]
        if frame.symbols != reference.symbols:
            continue
        if line is not None:
            if frame.info.get('source_line') == line:
                return i
        elif np.allclose(frame.positions, reference.positions, atol=2.e-6, rtol=0):
            return i
    return last


def select_vibration(w, doc_index, analysis_index, mode_index, *, autoplay=True):
    from PySide6.QtCore import QSignalBlocker
    source_doc=w.documents[doc_index]
    from .deferred_analysis import prepare
    if not prepare(w, 'vectors', document=source_doc):
        return
    source_analysis=source_doc.vibrations[analysis_index]
    if not source_analysis.modes:
        w.statusBar().showMessage('No vibrational modes in this frequency group.', 5000)
        return
    previous = w._active_vibration
    reference = w._vibration_references.get((doc_index, analysis_index))
    entering_reference = previous is None or previous[:2] != (doc_index, analysis_index)
    switching_doc = doc_index != w.current_doc
    restoring_view = (switching_doc or w._pending_view_camera is not None) and w._has_document_camera(source_doc)
    w.playback.stop()
    w.play_btn.setText('Play')
    reference_index = matching_frame(source_doc, source_analysis)
    w.change_frame(reference_index, switch_doc=doc_index)
    if not source_doc.frames:
        w._show_structure_canvas()
    w._active_vibration = (doc_index, analysis_index, mode_index)
    analysis = w.doc.vibrations[analysis_index]
    mode = analysis.modes[mode_index]
    w._vibration_reference = reference if reference is not None else analysis.reference.clone()
    w._vibration_references[doc_index, analysis_index] = w._vibration_reference
    w.selection = [i for i in w.selection if i < len(w.frame.symbols)]
    from .chemical_analysis import known_net_charge
    with QSignalBlocker(w.charge_spin):
        w.charge_spin.setValue(known_net_charge(w.frame) or 0)
    w._vibration_phase = 0.
    w._plane_fit = w._plane_context = None
    w.renderer.periodic_preview = None
    w.vibration_controls.show()
    w.tabs.setTabText(w.tabs.indexOf(w.atom_table), 'Coordinates (reference)')
    suffix = ' · imaginary' if mode.imaginary else ''
    description = f'Mode {mode.number} · {mode.frequency_cm1:.4f} cm⁻¹{suffix}'
    if hasattr(mode,'qpoint'):description+='\n'+analysis.purpose
    if mode.ir_intensity is not None:
        description += f'\nIR: {mode.ir_intensity:.4f} {mode.ir_intensity_unit}'
    if mode.raman_activity is not None:
        description += f'\nRaman activity: {mode.raman_activity:.4f} Å⁴/amu'
    if not mode.can_animate:
        description += '\nNo complete, nonzero displacement data; animation unavailable.'
    w.vibration_controls.description.setText(description)
    w.vibration_controls.play_button.setEnabled(mode.can_animate)
    w.vibration_controls.play_button.setText('Play')
    w._set_frame_controls_enabled(False)
    w.fps_spin.setEnabled(False)
    w.frame_count_label.setText('Frequency reference')
    w._refresh_coordinates()
    w._sync_selection_to_table()
    w.refresh_scene(reset_camera=(switching_doc or entering_reference) and not restoring_view)
    w._refresh_info()
    w._update_gif_action()
    target = w._vibration_tree_items.get(w._active_vibration)
    head = w.files_tree.topLevelItem(w.current_doc) if target is not None else None
    if head is not None and not head.isExpanded():
        target = head
    if target is not None:
        with QSignalBlocker(w.files_tree):
            w.files_tree.setCurrentItem(target)
            w.files_tree.scrollToItem(target)
    if autoplay and mode.can_animate:
        w.toggle_vibration()
    w.statusBar().showMessage(description.replace('\n', ' • '))
