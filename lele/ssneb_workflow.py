"""Choose the loaded OUTCARs for a solid-state NEB path, or reopen its saved result."""
from .dialog_policy import QDialog, QMessageBox
from .neb_input_dialog import VaspNebInputDialog


def show(window, document=None):
    energy = 'TOTEN'
    if document is None or document.ssneb is None:
        chooser = VaspNebInputDialog(window.documents, window, solid_state=True)
        try:
            if len(chooser.documents) < 2:
                QMessageBox.information(window, 'VASP SSNEB', 'Load at least two OUTCAR files in Data, '
                                        'then select the outputs for one SSNEB path.')
                return None
            if chooser.exec() != QDialog.DialogCode.Accepted:
                return None
            if window._closing or any(window._document_index(d) is None for d in chooser.selected_documents()):
                return None
            document = chooser.path.document()
            energy = chooser.energy.currentData()
        finally:
            chooser.deleteLater()
        window._attach_loaded_document(document)
    from .ssneb_dialog import SolidBandDialog
    dialog = window._show_analysis_window(SolidBandDialog(document, window, energy=energy))
    dialog._lele_document = document
    return dialog

