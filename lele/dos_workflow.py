"""DOS association and plot lifetime for one loaded structure."""
from pathlib import Path

from .projected_structure import ProjectedStructure


def read_pair(parent, doscar, poscar):
    from .vasp_dos import AmbiguousLayout, read_dos_pair
    from .operations import run_data_task
    from .dialog_policy import QInputDialog
    def read(layout=None):
        return run_data_task(parent, 'Reading DOSCAR and POSCAR', lambda:
                             read_dos_pair(doscar, poscar, layout=layout), cancellable=True)
    try:
        return read()
    except AmbiguousLayout as exc:
        names = [choice.description for choice in exc.choices]
        name, ok = QInputDialog.getItem(parent, 'Projection layout', str(exc), names, 0, False)
        return read(exc.choices[names.index(name)]) if ok else None


def add_dos_actions(menu, window, document):
    linked = getattr(window._document_views.get(id(document)), 'dos', None) is not None
    if linked:
        menu.addAction('Density of states…', lambda: show(window, document))
    menu.addAction('Replace DOS association…' if linked else 'Associate DOS…',
                   lambda: associate(window, document))
    if linked:
        menu.addAction('Detach DOS', lambda: install(window, document, None))


def dialog_for(window, document):
    return next((dlg for dlg in window._analysis_windows
                 if getattr(dlg, 'dos_document', None) is document), None)


def install(window, document, link):
    dialog = dialog_for(window, document)
    if dialog is not None:
        dialog.close()
    window._document_views[id(document)].dos = link
    item = window.files_tree.topLevelItem(window._document_index(document))
    if item is not None:
        item.setText(0, window._document_heading(document))


def activate(window, document, link):
    index = window._document_index(document)
    if index is None or link.frame_index >= len(document.frames):
        raise ValueError('The linked structure is no longer loaded.')
    window._pause_selection_playback()
    if window.doc is not document or window.frame_index != link.frame_index or window._active_vibration is not None:
        window.change_frame(link.frame_index, switch_doc=index)


def show(window, document):
    from .dos_dialog import DensityOfStatesDialog
    from .dialog_policy import show_dialog
    link = window._document_views[id(document)].dos
    activate(window, document, link)
    dialog = dialog_for(window, document)
    if dialog is None:
        dialog = DensityOfStatesDialog(window, document, link)
        return window._show_analysis_window(dialog)
    show_dialog(dialog)
    return dialog


def associate(window, document, doscar=None, poscar=None):
    from .dialog_policy import QFileDialog, QMessageBox
    from .operations import ui_busy
    from .output_text import LoadCancelled
    if ui_busy() or window._document_index(document) is None or not document.frames:
        return
    view = window._document_views[id(document)]
    frame_index = window.frame_index if window.doc is document else view.frame_index
    frame_index = min(max(0,frame_index),len(document.frames)-1)
    original = view.dos
    if doscar is None:
        doscar, _ = QFileDialog.getOpenFileName(window, 'Associate DOSCAR', str(document.path.parent),
                                                'VASP DOSCAR (DOSCAR* doscar*);;All files (*)')
        if not doscar:
            return
    if poscar is None:
        if document.format_name == 'VASP POSCAR' or document.path.name.upper().startswith(('POSCAR','CONTCAR')):
            poscar = document.path
        else:
            candidate = Path(doscar).with_name('POSCAR')
            poscar, _ = QFileDialog.getOpenFileName(window, 'Choose matching POSCAR / CONTCAR',
                                                    str(candidate), 'VASP geometry (POSCAR* CONTCAR* *.vasp);;All files (*)')
            if not poscar:
                return
    try:
        data = read_pair(window, doscar, poscar)
        if data is None:
            return
        link = ProjectedStructure(data, frame_index)
        if (window._document_views.get(id(document)) is not view or view.dos is not original
                or frame_index >= len(document.frames) or link.mapping(document.frames[frame_index]) is None):
            raise ValueError('The chosen structure and DOS reference must have matching sites, coordinates and cell.')
    except LoadCancelled:
        return
    except (OSError, ValueError, IndexError, MemoryError, RuntimeError, OverflowError) as exc:
        QMessageBox.warning(window, 'Cannot associate DOS', str(exc))
        return
    install(window, document, link)
    return show(window, document)
