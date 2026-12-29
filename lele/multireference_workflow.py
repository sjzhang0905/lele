"""Associate ORCA sources explicitly and keep each calculation's records separate."""
from .dialog_policy import QFileDialog, QMessageBox, show_dialog
from .operations import run_data_task
from .output_text import LoadCancelled


def is_orca_source(path):
    if path.name.lower().endswith(('.lft.inp','.property.txt')):
        return True
    if path.suffix.lower() not in ('.inp','.in','.out','.log','.output'):
        return False
    from .legacy_converter import ConversionError, detect_format
    try:
        return detect_format(path, check_volume=False).kind in ('orca_in','orca_out')
    except (ConversionError, OSError, ValueError):
        return False


def show(window, document):
    from .deferred_analysis import prepare
    if document is None or not prepare(window, 'multireference', document=document):
        return
    if not document.multireference:
        window.statusBar().showMessage('No complete multireference data were found.', 6000)
        return
    from .multireference_dialog import MultireferenceDialog
    for dialog in window._analysis_windows:
        if isinstance(dialog, MultireferenceDialog) and dialog.document is document:
            show_dialog(dialog)
            return dialog
    dialog = window._show_analysis_window(MultireferenceDialog(document, window))
    dialog._lele_document = document
    return dialog


def associate(window, document, filenames=None):
    from .analysis_targets import reference_mapping
    from .formats import load_document
    if filenames is None:
        filenames, _ = QFileDialog.getOpenFileNames(window,'Associate ORCA multireference files',
            str(document.path.parent),'ORCA multireference (*.log *.out *.inp *.property.txt);;All files (*)')
    if not filenames:
        return
    index = window._document_index(document)
    if index is None:
        return
    if window.doc is not document:
        window._return_to_document(index)
    from .deferred_analysis import prepare
    if not prepare(window, 'multireference', document=document):
        return
    target = window.frame
    def collect():
        records = []
        for name in dict.fromkeys(filenames):
            source = load_document(name)
            if not source.multireference:
                raise ValueError(f'{source.path.name} contains no recognized multireference results or input.')
            if source.frames and target is not None:
                if not all(reference_mapping(f, target, tolerance=2e-4) is not None for f in source.frames):
                    raise ValueError(f'{source.path.name}: the atom sequence or source coordinates differ from the displayed frame.')
            records.extend(source.multireference)
        return records
    try:
        records = run_data_task(window, 'Reading ORCA multireference files', collect, cancellable=True)
    except LoadCancelled:
        return
    except (OSError, ValueError, RuntimeError) as error:
        QMessageBox.warning(window,'Could not associate ORCA files',str(error))
        return
    index = window._document_index(document)
    if index is None or window._closing:
        return
    from .multireference_dialog import MultireferenceDialog
    for dialog in tuple(window._analysis_windows):
        if isinstance(dialog, MultireferenceDialog) and dialog.document is document:
            dialog.close()
    first_association = not document.multireference
    paths = {r.source for r in records}
    document.multireference = [r for r in document.multireference if r.source not in paths]+records
    item = window.files_tree.topLevelItem(index)
    if item is not None:
        item.setText(0, window._document_heading(document))
        if first_association:
            from .workflow_ui import add_result_link
            add_result_link(item,index,'ORCA multireference analysis…','multireference')
    return show(window, document)

