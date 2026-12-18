"""Session-local band associations scoped to one loaded VASP frame."""
from .projected_structure import ProjectedStructure as BandLink


def add_band_actions(menu, window, document):
    linked = getattr(window._document_views.get(id(document)), 'bands', None) is not None
    if linked:
        menu.addAction('Band structure…', lambda: show_bands(window, document))
    menu.addAction('Replace band association…' if linked else 'Associate band structure…',
                   lambda: choose_bands(window, document))
    if linked:
        menu.addAction('Detach band structure', lambda: detach(window, document))


def _dialog(window, document):
    return next((d for d in window._analysis_windows if
                 getattr(d, 'band_document', None) is document), None)


def _install(window, document, link):
    previous = _dialog(window, document)
    if previous is not None:
        previous.close()
    window._document_views[id(document)].bands = link
    item = window.files_tree.topLevelItem(window._document_index(document))
    if item is not None:
        item.setText(0, window._document_heading(document))


def detach(window, document):
    _install(window, document, None)


def activate(window, document, link):
    index = window._document_index(document)
    if (index is None or window._document_views[id(document)].bands is not link
            or link.frame_index >= len(document.frames)):
        raise ValueError('The linked frame is no longer loaded.')
    window._pause_selection_playback()
    if (window.doc is not document or window.frame_index != link.frame_index
            or window._active_vibration is not None or window.frame is None):
        window.change_frame(link.frame_index, switch_doc=index)


def show_bands(window, document):
    from .band_dialog import BandDialog
    from .dialog_policy import QMessageBox, show_dialog

    link = window._document_views[id(document)].bands
    try:
        activate(window, document, link)
    except ValueError as exc:
        QMessageBox.warning(window, 'Band structure', str(exc))
        return
    dialog = _dialog(window, document)
    if dialog is None:
        dialog = window._show_analysis_window(BandDialog(window, document, link))
    else:
        dialog.queue()
        show_dialog(dialog)
    return dialog


def choose_bands(window, document, inputs=None):
    from .dialog_policy import QMessageBox
    from .operations import run_data_task, ui_busy
    from .output_text import LoadCancelled
    from .vasp_bands import loaded_structure, read_bands

    if ui_busy() or window._document_index(document) is None or not document.frames:
        return
    state = window._document_views[id(document)]
    previous = state.bands
    number = window.frame_index if window.doc is document else state.frame_index
    number = min(max(0,number),len(document.frames)-1)
    if inputs is None:
        from .band_source_dialog import BandSources
        form = BandSources(window, document, number, previous.data if previous else None)
        if not form.exec():
            return
        inputs = form.inputs
    try:
        if not inputs.get('poscar'):
            if (window._document_index(document) is None or number >= len(document.frames)
                    or window._document_views.get(id(document)) is not state):
                raise ValueError('The selected frame is no longer loaded.')
            # Capture the geometry on the UI thread. The filename is provenance
            # only, since the loaded structure can differ from the file on disk.
            inputs = dict(inputs, poscar=document.path,
                          structure=loaded_structure(document.frames[number]))
        data = run_data_task(window, 'Reading VASP bands and atomic projections',
                             lambda: read_bands(**inputs), cancellable=True)
        link = BandLink(data, number)
        if (window._document_index(document) is None or number >= len(document.frames)
                or state.bands is not previous or window._document_views[id(document)] is not state):
            raise ValueError('The document or association changed during loading.')
        if link.mapping(document.frames[number]) is None:
            raise ValueError('Atom identities, positions or lattice differ from the selected frame. '
                             'Choose the structure used for this band calculation.')
    except LoadCancelled:
        return
    except (OSError, ValueError, ArithmeticError, RuntimeError, MemoryError) as exc:
        QMessageBox.warning(window, 'Cannot associate band structure', str(exc))
        return
    _install(window, document, link)
    return show_bands(window, document)
