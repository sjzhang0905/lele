"""Shared loaded-output selection for the two VASP NEB workflows."""
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout)
from .dialog_policy import QDialog
from .operations import run_data_task
from .output_text import LoadCancelled


def _button(text, callback, layout):
    button = QPushButton(text)
    button.clicked.connect(callback)
    layout.addWidget(button)
    return button


class VaspNebInputDialog(QDialog):
    """Select explicit source documents for a fixed- or variable-cell path."""
    def __init__(self, documents, parent=None, *, solid_state=False):
        super().__init__(parent)
        from .vasp_neb import is_vasp_output, natural_path_key
        self.solid_state = solid_state
        self.program = 'VASP SSNEB' if solid_state else 'VASP NEB'
        self.documents = sorted((d for d in documents if is_vasp_output(d)),
                                key=lambda d: natural_path_key(self.source_name(d)))
        self.path = None
        self.setWindowTitle(self.program+' — choose loaded outputs')
        self.resize(820, 510)
        layout = QVBoxLayout(self)
        detail = ('SSNEB matches common ionic steps across the checked OUTCARs. '
                  'Image numbers in file or folder names preserve gaps. For custom names, use checked order.'
                  if solid_state else
                  'Checked files are read from top to bottom. Each contributes its final printed geometry.')
        note = QLabel('Check the files for one path. ' + detail +
                      ' Use Ctrl / Shift and “Use selected only” to select a group. '
                      'Use Up / Down to change row order.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.files = QListWidget()
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._populate_files()
        layout.addWidget(self.files, 1)
        order = QHBoxLayout()
        layout.addLayout(order)
        _button('Up', lambda: self.move_rows(-1), order)
        _button('Down', lambda: self.move_rows(1), order)
        _button('Sort by path number', self.sort_paths, order)
        _button('Use selected only', self.use_selected_only, order)
        order.addStretch(1)
        form = QFormLayout()
        layout.addLayout(form)
        if self.solid_state:
            self.numbering = QComboBox()
            self.numbering.addItem('Image numbers in file or folder names', True)
            self.numbering.addItem('Checked order, starting at 0', False)
            form.addRow('Image numbering', self.numbering)
        self.energy = QComboBox()
        self.energy.addItem('E0 (σ→0), eV', 'E0')
        self.energy.addItem('Free energy TOTEN, eV', 'TOTEN')
        if self.solid_state:
            self.energy.setCurrentIndex(self.energy.findData('TOTEN'))
            self.energy.setToolTip('Initial energy convention for the plot. It can be changed in the results window.')
        else:
            self.energy.setToolTip('Every image must contain the selected energy. Energy types are never mixed.')
        form.addRow('Path energy', self.energy)
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setStyleSheet('color:#a32626')
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Build SSNEB path' if solid_state else 'Build NEB path')
        buttons.accepted.connect(self.build)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def source_name(self, document):
        if self.solid_state:
            from .ssneb_sources import output_origin
            return output_origin(document)
        return str(document.path)

    def _populate_files(self, checked=None):
        self.files.clear()
        for i, document in enumerate(self.documents):
            name = self.source_name(document)
            item = QListWidgetItem(name)
            item.setToolTip(name)
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            keep = checked is None or id(document) in checked
            item.setCheckState(Qt.CheckState.Checked if keep else Qt.CheckState.Unchecked)
            self.files.addItem(item)

    def selected_documents(self):
        return [self.documents[self.files.item(row).data(Qt.ItemDataRole.UserRole)]
                for row in range(self.files.count())
                if self.files.item(row).checkState() == Qt.CheckState.Checked]

    def use_selected_only(self):
        if not self.files.selectedItems():
            self.error.setText('Highlight the files to include, using Ctrl / Shift for multiple files.')
            return
        for row in range(self.files.count()):
            item = self.files.item(row)
            item.setCheckState(Qt.CheckState.Checked if item.isSelected() else Qt.CheckState.Unchecked)
        self.error.clear()

    def move_rows(self, direction):
        rows = [i for i in range(self.files.count()) if self.files.item(i).isSelected()]
        if direction > 0:
            rows.reverse()
        for row in rows:
            other = row + direction
            if 0 <= other < self.files.count() and not self.files.item(other).isSelected():
                item = self.files.takeItem(row)
                self.files.insertItem(other, item)
                item.setSelected(True)

    def sort_paths(self):
        from .vasp_neb import natural_path_key
        selected = {id(document) for document in self.selected_documents()}
        self.documents.sort(key=lambda d: natural_path_key(self.source_name(d)))
        self._populate_files(selected)

    def build(self):
        from .dialog_policy import ensure_source_current
        if not ensure_source_current(self):
            return
        documents = self.selected_documents()
        if self.solid_state:
            from .ssneb import build_ssneb_path
            prepare = partial(build_ssneb_path, documents, use_path_numbers=self.numbering.currentData())
        else:
            from .vasp_neb import build_neb_path
            prepare = partial(build_neb_path, documents, energy=self.energy.currentData())
        try:
            self.path = run_data_task(self, 'Preparing ' + self.program + ' path', prepare, cancellable=True)
        except LoadCancelled:
            return
        except (ValueError, TypeError) as exc:
            self.error.setText(str(exc))
            return
        self.accept()
