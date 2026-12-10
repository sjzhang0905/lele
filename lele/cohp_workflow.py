"""Right-click association. No analysis or plotting imports during desktop startup."""
from pathlib import Path


def add_cohp_actions(menu, window, document):
    state = window._document_views.get(id(document))
    linked = getattr(state, 'cohp', None) is not None
    if linked:
        menu.addAction('COHP analysis…', lambda: show_analysis(window, document))
    menu.addAction('Replace COHP association…' if linked else 'Associate COHP…',
                   lambda: choose_cohp(window, document))
    if linked:
        menu.addAction('Detach COHP', lambda: detach(window, document))


def _dialog(window, document):
    return next((d for d in window._analysis_windows if
                 getattr(d, 'cohp_document', None) is document), None)


def _heading(window, document):
    item = window.files_tree.topLevelItem(window._document_index(document))
    if item is not None:
        item.setText(0, window._document_heading(document))


def detach(window, document):
    dialog = _dialog(window, document)
    if dialog is not None:
        dialog.close()
    window._document_views[id(document)].cohp = None
    _heading(window, document)
    if window.doc is document:
        window.refresh_scene()


def activate(window, document, link):
    idx = window._document_index(document)
    if idx is None or window._document_views[id(document)].cohp is not link:
        raise ValueError('This association is no longer loaded.')
    if link.frame_index >= len(document.frames):
        raise ValueError('The linked frame is no longer available.')
    window._pause_selection_playback()
    if (document is not window.doc or link.frame_index != window.frame_index
            or window._active_vibration is not None or window.frame is None):
        window.change_frame(link.frame_index, switch_doc=idx)


def show_analysis(window, document):
    from .cohp_dialog import CohpDialog
    from .dialog_policy import show_dialog

    link = window._document_views[id(document)].cohp
    activate(window, document, link)
    dialog = _dialog(window, document)
    if dialog is None:
        dialog = window._show_analysis_window(CohpDialog(window, document, link))
    else:
        dialog.update_canvas_note()
        show_dialog(dialog)
    return dialog


def choose_cohp(window, document, car=None, listing=None):
    from .cohp_structure import associate
    from .dialog_policy import QFileDialog, QMessageBox
    from .lobster_cohp import read_cohp_pair
    from .operations import run_data_task, ui_busy
    from .output_text import LoadCancelled

    idx = window._document_index(document)
    if ui_busy() or idx is None or not document.frames:
        return
    state = window._document_views[id(document)]
    number = window.frame_index if window.doc is document else state.frame_index
    number = min(max(0, number), len(document.frames)-1)
    frame = document.frames[number]
    if car is None:
        car, _ = QFileDialog.getOpenFileName(
            window, f'Choose COHPCAR for {document.path.name} · frame {number+1}',
            str(document.path.parent), 'LOBSTER COHP (COHPCAR* cohpcar*);;All files (*)')
        if not car:
            return
    if listing is None:
        car = Path(car)
        guess = car.with_name('ICOHPLIST.lobster')
        listing, _ = QFileDialog.getOpenFileName(
            window, 'Choose matching ICOHPLIST', str(guess if guess.is_file() else car.parent),
            'LOBSTER ICOHP (ICOHPLIST* icohplist*);;All files (*)')
        if not listing:
            return
    try:
        link = run_data_task(window, 'Reading LOBSTER COHP', lambda:
                             associate(read_cohp_pair(car, listing), frame, number), cancellable=True)
        deviation = link.data.ef_difference
        if deviation is not None and deviation > 2.e-4:
            answer = QMessageBox.question(
                window, 'Check COHP file pair',
                f'At zero energy the two files differ by up to {deviation:.6g} eV per spin.\n'
                'Use ICOHPLIST for the labels and COHPCAR for the curves anyway?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if (window._document_index(document) is None or number >= len(document.frames)
                or link.mapping(document.frames[number]) is None):
            raise ValueError('The source structure changed while the files were being selected.')
    except LoadCancelled:
        return
    except (OSError, ValueError, ArithmeticError, RuntimeError, MemoryError) as exc:
        QMessageBox.warning(window, 'Cannot associate COHP', str(exc))
        return
    # Install only after successful validation. A failed replacement leaves the
    # existing window, association and displayed structure untouched.
    previous = _dialog(window, document)
    if previous is not None:
        previous.close()
    state.cohp = link
    _heading(window, document)
    window._pause_selection_playback()
    window.change_frame(number, switch_doc=window._document_index(document))
    return show_analysis(window, document)
