"""Frame-specific association of externally calculated atomic charges."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .atomic_charges import (BADER, BADER_MODES, DEFAULT_DECIMALS, FORMATS, META, charge_labels, describe_charges,
                             guess_format, matching_frames, prepare_charges)
from .dialog_policy import QDialog, QFileDialog, ensure_source_current
from .operations import run_data_task
from .output_text import LoadCancelled


def _picker(edit, select):
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.addWidget(edit, 1)
    button = QPushButton('Browse…')
    layout.addWidget(button)
    button.clicked.connect(select)
    return row


class ChargeDialog(QDialog):
    def __init__(self, document, index, window):
        super().__init__(window)
        self.document = document
        self.assignment = None
        self.index = index
        self.frame = frame = document.frames[index]
        self.potentials = ()
        self.setWindowTitle('Associate atomic charges')
        self.resize(670, 465)
        layout = QVBoxLayout(self)
        title = QLabel(f'{document.path.name} · Frame {index + 1} of {len(document.frames)} '
                       f'· {len(frame.symbols)} atoms')
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        layout.addWidget(title)
        form = self.form = QFormLayout()
        layout.addLayout(form)
        self.filename = QLineEdit()
        self.filename.setPlaceholderText('Choose the charge file for this structure')
        form.addRow('Charge file', _picker(self.filename, self._browse))
        self.method = QComboBox()
        for code, title in FORMATS.items():
            self.method.addItem(title, code)
        form.addRow('File format', self.method)
        self.convention = QComboBox()
        for code, title in BADER_MODES.items():
            self.convention.addItem(title, code)
        form.addRow('Bader labels', self.convention)
        self.potcar = QLineEdit()
        self.potcar.setReadOnly(True)
        self.potcar.setPlaceholderText('Combined POTCAR or individual potential files')
        self.pot_row = _picker(self.potcar, self._browse_potcar)
        form.addRow('Potential files', self.pot_row)
        self.valences = QLineEdit()
        self.valences.setPlaceholderText('Use actual potential valences, e.g. Nb=13 O=6')
        form.addRow('ZVAL', self.valences)
        self.matching = QComboBox()
        self.matching.addItem('Verify coordinates in Å (0.01 Å tolerance)', 'angstrom')
        self.matching.addItem('Verify coordinates in bohr (0.01 Å tolerance)', 'bohr')
        self.matching.addItem('Atom order only · skip coordinate check', 'index')
        form.addRow('Match atoms', self.matching)
        self.decimals = QSpinBox()
        self.decimals.setRange(0, 10)
        self.decimals.setValue(DEFAULT_DECIMALS)
        form.addRow('Decimal places', self.decimals)
        self.all_frames = QCheckBox('Reuse these static values on all frames with the same atom order')
        self.all_frames.setVisible(len(document.frames) > 1)
        layout.addWidget(self.all_frames)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        layout.addStretch()
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.preview_button = buttons.addButton('Preview', QDialogButtonBox.ButtonRole.ActionRole)
        self.preview_button.clicked.connect(lambda: self._read(False))
        self.apply_button = buttons.addButton('Show labels', QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply_button.clicked.connect(lambda: self._read(True))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.method.currentIndexChanged.connect(self._options)
        self.convention.currentIndexChanged.connect(self._options)
        self.matching.currentIndexChanged.connect(self._options)
        self.all_frames.toggled.connect(self._options)
        self.decimals.valueChanged.connect(self.summary.clear)
        self.valences.textChanged.connect(self.summary.clear)
        self.filename.textChanged.connect(self._suggest)
        saved = frame.info.get(META)
        if saved:
            self.filename.setText(saved['path'])
            self.method.setCurrentIndex(self.method.findData(saved['method']))
            self.convention.setCurrentIndex(self.convention.findData(saved.get('bader_mode', 'potcar')))
            self.decimals.setValue(saved.get('decimals', DEFAULT_DECIMALS))
            if saved.get('bader_mode') == 'manual':
                self.valences.setText(' '.join(f'{s}={v:g}' for s, v in saved['valences']))
        self._options()

    def _options(self, *_):
        self.summary.clear()
        mode = self.convention.currentData() if self.method.currentData() == BADER else None
        self.form.setRowVisible(self.convention, mode is not None)
        self.form.setRowVisible(self.pot_row, mode == 'potcar')
        self.form.setRowVisible(self.valences, mode == 'manual')
        if mode == 'all':
            hint = 'Use nuclear charge Z only if the integrated density includes core electrons.'
        elif mode == 'population':
            hint = 'N is the electron count in each Bader basin. Labels begin with N=.'
        elif mode:
            hint = ('For CHGCAR, use ZVAL from the calculation even when an all-electron file '
                    'was used as -ref. Positive q means electron loss.')
        else:
            hint = 'The fifth column already contains signed net charges in e.'
        if self.matching.currentData() == 'index':
            hint += ' Verify the atom order yourself. ACF has no element names.'
        else:
            hint += ' Periodic images of the same position are accepted.'
        if self.all_frames.isChecked():
            hint += ' Only this frame is checked against the file. Other frames reuse its values.'
        self.note.setText(hint)

    def _suggest(self, text):
        self.summary.clear()
        method = guess_format(text)
        if method:
            self.method.setCurrentIndex(self.method.findData(method))
        self.potentials = ()
        self.potcar.clear()

    def _directory(self):
        path = self.filename.text().strip()
        return str((Path(path) if path else self.document.path).parent)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose atomic charges', self._directory(),
            'Charge files (ACF* *.dat *.xyz *.chg);;All files (*)')
        if path:
            self.filename.setText(path)

    def _browse_potcar(self):
        files, _ = QFileDialog.getOpenFileNames(self, 'Select the calculation potentials', self._directory(),
                                               'VASP potentials (POTCAR* *POTCAR);;All files (*)')
        if files:
            self.potentials = tuple(files)
            self.potcar.setText(', '.join(Path(p).name for p in files))
            self.potcar.setToolTip('\n'.join(files))
            self.summary.clear()

    def _read(self, install):
        if not ensure_source_current(self):
            return
        path = self.filename.text().strip()
        if not path:
            self.summary.setText('Choose a charge file first.')
            return
        method = self.method.currentData()
        options = dict(bader_mode=self.convention.currentData(), potentials=self.potentials,
                       manual=self.valences.text(), decimals=self.decimals.value(),
                       matching=self.matching.currentData())
        try:
            if self.document.frames[self.index] is not self.frame:
                raise ValueError('The structure changed. Reopen the charge dialog.')
            data = run_data_task(self, 'Matching charge records to atoms',
                                 lambda: prepare_charges(self.frame, path, method, **options),
                                 cancellable=True)
            matching_frames(self.document, self.index, data, self.all_frames.isChecked())
            if not install:
                labels = charge_labels(self.frame.symbols, data)
                sample = '   '.join(f'{i+1} {self.frame.symbols[i]}  {s}' for i, s in enumerate(labels[:4]))
                self.summary.setText(describe_charges(self.frame.symbols, data) + '\n' + sample)
                return
            self.assignment = data
        except LoadCancelled:
            return
        except (OSError, ValueError, RuntimeError, IndexError) as error:
            self.summary.setText(str(error))
            return
        self.accept()
