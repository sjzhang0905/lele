"""Explicit bridge between a frozen DOSCAR atom selection and the live canvas."""
from .analysis_targets import reference_mapping


def _mapping(data, live):
    return reference_mapping(data.frame, live, periodic=True, tolerance=1.e-5)


def canvas_sites(window, data):
    mapping = _mapping(data, window.frame)
    if mapping is None or window._active_vibration is not None:
        raise ValueError('Show the matching POSCAR and select atoms on the canvas first.')
    selection = set(window.selection)
    if not selection:
        raise ValueError('Select one or more atoms on the canvas first.')
    return tuple(i for i, j in enumerate(mapping) if j in selection)


def show_structure(window, data, atoms=()):
    """Reuse an exact structure, or open a separate unedited snapshot."""
    from .core import Document
    window._pause_selection_playback()
    mapping = _mapping(data, window.frame)
    if mapping is None or window._active_vibration is not None:
        for j, doc in enumerate(window.documents):
            if doc.path.resolve() != data.poscar.resolve() or not doc.frames:
                continue
            mapping = _mapping(data, doc.frames[0])
            if mapping is not None:
                window.change_frame(0, switch_doc=j)
                break
        else:
            window._attach_loaded_document(Document(data.poscar, 'VASP POSCAR', [data.frame.clone()]))
            mapping = _mapping(data, window.frame)
    if mapping is None:
        raise ValueError('Cannot locate the original POSCAR geometry on the canvas.')
    if atoms:
        window.select_named_fragment([mapping[i] for i in atoms])
