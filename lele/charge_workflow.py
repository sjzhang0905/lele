"""Apply an imported charge table and exchange compact, reversible display state."""
from dataclasses import replace

from .atomic_charges import META, ROWS, charge_description, matching_frames
from .atom_appearance import DEFAULT_APPEARANCE
from .edit_history import record_edit


def _snapshot(document, frame_ids):
    return [(n, {k: document.frames[n].info[k] for k in (META, ROWS) if k in document.frames[n].info},
             document.frames[n].atom_appearance.copy()) for n in frame_ids]


def _display(window, doc_id, frame_id, labels):
    from PySide6.QtCore import QSignalBlocker
    doc = window.documents[doc_id]
    window._document_views[id(doc)].options.labels = labels
    if doc is window.doc:
        window.render_options.labels = labels
    with QSignalBlocker(window.label_combo):
        window.label_combo.setCurrentIndex(window.label_combo.findText(labels))
    window.change_frame(frame_id, switch_doc=doc_id)


def exchange_charges(window, item):
    kind, doc_id, frame_id, labels, modified, saved = item
    doc = window.documents[doc_id]
    old_labels = window._document_views[id(doc)].options.labels
    inverse = (kind, doc_id, frame_id, old_labels, doc.modified, _snapshot(doc, [n for n, _, _ in saved]))
    for n, info, appearance in saved:
        f = doc.frames[n]
        f.info.pop(META, None)
        f.info.pop(ROWS, None)
        f.info.update(info)
        f.atom_appearance = appearance.copy()
    doc.modified = modified
    _display(window, doc_id, frame_id, labels)
    return inverse


def apply_charges(window, document, frame_id, data, *, all_frames=False):
    """Check every target before installing any values. Source geometries stay intact."""
    doc_id = window._document_index(document)
    if doc_id is None or not 0 <= frame_id < len(document.frames):
        raise ValueError('The selected structure is no longer loaded.')
    frame_ids = matching_frames(document, frame_id, data, all_frames)
    source = document.frames[frame_id]
    before = _snapshot(document, frame_ids)
    view = window._document_views[id(document)]
    record_edit(window, ('charges', doc_id, frame_id, view.options.labels, document.modified, before))
    meta = dict(data[META], frame=frame_id + 1, static=bool(all_frames))
    for n, _, styles in before:
        frame = document.frames[n]
        # Rows are shared across static frames and copied on any site edit.
        frame.info.update({META: meta, ROWS: data[ROWS]})
        for i, style in styles.items():
            if style.label_mode != 'Global':
                current = replace(style, label_mode='Global', label_text='')
                if current == DEFAULT_APPEARANCE:
                    frame.atom_appearance.pop(i, None)
                else:
                    frame.atom_appearance[i] = current
    document.modified = True
    _display(window, doc_id, frame_id, 'Charge')
    window.statusBar().showMessage(charge_description(source), 12000)


def associate_charges(window, document):
    from .dialog_policy import QDialog
    from .operations import ui_busy
    if ui_busy() or window._document_index(document) is None or not document.frames:
        return False
    from .charge_dialog import ChargeDialog
    state = window._document_views[id(document)]
    index = window.frame_index if document is window.doc else state.frame_index
    index = min(max(0, index), len(document.frames) - 1)
    dialog = ChargeDialog(document, index, window)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.assignment is None:
            return False
        # Only switch documents and labels after the modeless source guard
        # has accepted the original context.
        apply_charges(window, document, index, dialog.assignment, all_frames=dialog.all_frames.isChecked())
        return True
    finally:
        dialog.deleteLater()
