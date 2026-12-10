"""Select matching structure, path, projections and an explicit energy reference."""
import math
from pathlib import Path

from PySide6.QtWidgets import QDialogButtonBox, QFormLayout, QLineEdit, QVBoxLayout
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .spectrum_widgets import button, combo, label, row


class BandSources(QDialog):
    def __init__(self, owner, document, frame, previous=None):
        super().__init__(owner)
        self.setWindowTitle('Associate VASP band structure')
        self.resize(660, 360)
        self.folder = document.path.parent
        self.inputs = None
        layout = QVBoxLayout(self)
        layout.addWidget(label(f'{document.path.name}   ·   Frame {frame+1}\n'
            'Choose the structure, line-mode path and projections from the same band calculation.'))
        form = QFormLayout()
        layout.addLayout(form)
        self.paths, self.buttons = {}, {}
        self.method = combo([('manual', 'Enter Fermi energy'), ('mesh', 'Read mesh OUTCAR'),
                             ('none', 'No Fermi energy · VBM or file energy')])
        is_geometry = (document.path.name.upper().startswith(('POSCAR', 'CONTCAR'))
                       or document.path.suffix.lower() == '.vasp')
        for name in ('poscar','kpoints','procar','outcar'):
            path = getattr(previous, name, None)
            if path is None and name != 'outcar':
                candidate = (document.path if name == 'poscar' and is_geometry
                             else self.folder/name.upper())
                path = candidate if candidate.is_file() else None
            edit = QLineEdit(str(path) if path else '')
            browse = button('Browse…', lambda checked=False, n=name: self.browse(n))
            self.paths[name] = edit
            self.buttons[name] = browse
            if name == 'outcar':
                form.addRow('Energy reference', self.method)
                self.value = QLineEdit()
                self.value.setPlaceholderText('E-fermi in eV')
                if previous is not None:
                    if previous.outcar is not None:
                        self.method.setCurrentIndex(1)
                    elif previous.fermi is None:
                        self.method.setCurrentIndex(2)
                    else:
                        self.value.setText(str(previous.fermi))
                form.addRow('EF (eV)', self.value)
            form.addRow('POSCAR / CONTCAR' if name == 'poscar' else name.upper(), row(edit, browse))
        self.method.currentIndexChanged.connect(self.change_method)
        self.change_method()
        layout.addWidget(label('Use the same structure and settings with a uniform k mesh. '
            'LELE reads the last E-fermi in the OUTCAR you choose. '
            'Check the mesh and atom order before linking.'))
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Ok).setText('Associate')
        box.accepted.connect(self.collect)
        box.rejected.connect(self.reject)
        layout.addWidget(box)

    def change_method(self):
        method = self.method.currentData()
        self.value.setEnabled(method == 'manual')
        self.paths['outcar'].setEnabled(method == 'mesh')
        self.buttons['outcar'].setEnabled(method == 'mesh')

    def browse(self, name):
        filename, _ = QFileDialog.getOpenFileName(self, 'Select '+name.upper(),
            self.paths[name].text() or str(self.folder), 'All files (*)')
        if filename:
            self.paths[name].setText(filename)
            if name != 'outcar':
                self.folder = Path(filename).parent
                for key in ('poscar','kpoints','procar'):
                    path = self.folder/key.upper()
                    if not self.paths[key].text() and path.is_file():
                        self.paths[key].setText(str(path))

    def collect(self):
        params = {}
        for key, edit in self.paths.items():
            if not edit.isEnabled():
                continue
            path = Path(edit.text().strip()).expanduser()
            if not path.is_file():
                QMessageBox.warning(self, 'Missing file', 'Choose a readable '+key.upper()+' file.')
                return
            params[key] = path
        if self.method.currentData() == 'manual':
            try:
                value = float(self.value.text().strip())
                if not math.isfinite(value):
                    raise ValueError
            except ValueError:
                QMessageBox.warning(self, 'Energy reference',
                                    'Enter a finite Fermi energy in eV or choose another reference.')
                return
            params['fermi'] = value
        self.inputs = params
        self.accept()
