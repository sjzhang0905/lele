"""Choose the BAND iteration and reuse LELE's shared NEB inspection tools."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSlider

from .cp2k_band_files import is_band_candidate
from .cp2k_neb import read_cp2k_neb
from .dialog_policy import QFileDialog, QMessageBox
from .operations import run_data_task, ui_operation
from .output_text import LoadCancelled
from .vasp_neb_dialog import NebPathDialog


class Cp2kNebDialog(NebPathDialog):
    def __init__(self, band, window, step=None):
        initial = band.path(step)
        super().__init__(initial, window)
        self.band = band
        self.setWindowTitle(f'CP2K NEB — {band.project}')
        row = QHBoxLayout()
        self.layout().insertLayout(0, row)
        row.addWidget(QLabel('BAND step'))
        self.steps = QComboBox()
        self.steps.addItems([str(n) for n in band.steps])
        self.steps.setCurrentIndex(band.steps.index(initial.band_step))
        row.addWidget(self.steps)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, len(band.steps) - 1)
        self.slider.setValue(self.steps.currentIndex())
        self.slider.setTracking(False)
        self.slider.setToolTip('Release to view a complete BAND step')
        row.addWidget(self.slider, 1)
        self.open_images = QPushButton('Open replicas on main canvas')
        self.open_images.setToolTip('Use the Files slider to browse the full structures at this step')
        row.addWidget(self.open_images)
        self.open_images.clicked.connect(self.open_replicas)
        self.table.cellDoubleClicked.connect(lambda i, _: self.open_replicas(index=i))
        self.table.setToolTip('Double-click a replica to open its full structure on the main canvas.')
        self.slider.valueChanged.connect(self.steps.setCurrentIndex)
        self.steps.currentIndexChanged.connect(self._switch)
        note = QLabel(band.note)
        note.setTextFormat(Qt.TextFormat.PlainText)
        note.setWordWrap(True)
        self.layout().insertWidget(1, note)

    def _switch(self, index):
        try:
            path = self.band.path(self.band.steps[index])
        except ValueError as error:
            index = self.band.steps.index(self.path.band_step)
            with QSignalBlocker(self.steps):
                self.steps.setCurrentIndex(index)
            self.slider.setValue(index)
            QMessageBox.warning(self, 'Could not open this BAND step', str(error))
            return
        self.slider.setValue(index)
        self.path = path
        self.redraw_curve()
        self._applied_path_controls = None
        self.rebuild_caterpillar()

    def open_replicas(self, checked=False, *, index=None):
        window = self.source_window
        index = max(self.table.currentRow(), 0) if index is None else index
        # Keep a single clean copy on repeated clicks. Never overwrite edited structures.
        doc = self.band.document(self.path)
        for n, previous in enumerate(window.documents):
            if (not previous.modified and previous.format_name == doc.format_name and
                    previous.path == doc.path and len(previous.frames) == len(doc.frames) and
                    previous.frames[0].info.get('cp2k_neb_step') == self.path.band_step and
                    all(a.energy_ev == b.energy_ev and a.symbols == b.symbols and a.pbc == b.pbc
                        and (a.cell == b.cell).all() and (a.positions == b.positions).all()
                        and a.info.get('fixed_axes') == b.info.get('fixed_axes')
                        for a, b in zip(previous.frames, doc.frames))):
                window.change_frame(index, switch_doc=n)
                return previous
        window._attach_loaded_document(doc)
        window.change_frame(index)
        return doc


def show_cp2k_neb(window, document=None, *, filename=None):
    """Right-click a loaded replica or choose any member of a calculation."""
    step = None
    reference = None
    if not filename and is_band_candidate(document):
        if document.path.is_file():
            filename = document.path
            if document.format_name == 'CP2K NEB path':
                step = document.frames[0].info.get('cp2k_neb_step')
            reference = document.cell_reference
    if not filename:
        filename, _ = QFileDialog.getOpenFileName(
            window, 'Choose a CP2K NEB ZIP, input, BAND output or replica trajectory',
            str(document.path.parent) if document else '',
            'CP2K NEB files (*.zip input *.inp *.in *.restart *.out *.xyz *.extxyz);;All files (*)')
    if not filename:
        return None
    try:
        band = run_data_task(window, 'Matching CP2K NEB steps',
                             lambda: read_cp2k_neb(filename, reference=reference), cancellable=True)
        with ui_operation(window, 'Preparing CP2K NEB display'):
            dialog = Cp2kNebDialog(band, window, step)
        return window._show_analysis_window(dialog)
    except LoadCancelled:
        return None
    except (OSError, ValueError, RuntimeError) as exc:
        QMessageBox.warning(window, 'Could not assemble CP2K NEB path', str(exc))
        return None
