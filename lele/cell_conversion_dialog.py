"""Preview a primitive, conventional or orthogonal cell before opening it."""
import numpy as np
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout)

from .cell_conversion import MODES, ORTHOGONAL_ANGLE_TOL, convert_cell
from .dialog_policy import QDialog
from .operations import run_data_task
from .output_text import LoadCancelled


class CellConversionDialog(QDialog):
    def __init__(self, frame, parent=None):
        super().__init__(parent)
        self.frame = frame
        self.conversion = None
        self.setWindowTitle('Convert crystal cell')
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.mode = QComboBox()
        self.mode.addItems(MODES)
        if not all(frame.pbc):
            for index in (0, 1):
                item = self.mode.model().item(index)
                item.setEnabled(False)
                item.setToolTip('Requires periodicity along all three lattice vectors.')
            self.mode.setCurrentIndex(2)
        self.tolerance = QDoubleSpinBox()
        self.tolerance.setDecimals(6)
        self.tolerance.setRange(.000001, .1)
        self.tolerance.setValue(.0001)
        self.tolerance.setSuffix(' Å')
        self.bound = QSpinBox()
        self.bound.setRange(1, 8)
        self.bound.setValue(4)
        self.bound.setToolTip(f'Search integer combinations of the input vectors. Angular tolerance {ORTHOGONAL_ANGLE_TOL:g}°.')
        self.constraints = QCheckBox('Copy fixed-atom constraints')
        self.constraints.setChecked(True)
        form.addRow('Output cell', self.mode)
        form.addRow('Symmetry tolerance', self.tolerance)
        form.addRow('Max. integer coefficient', self.bound)
        form.addRow(self.constraints)
        self.preview_button = QPushButton('Preview cell')
        layout.addWidget(self.preview_button)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.open_button = buttons.addButton('Open new structure', QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.preview_button.clicked.connect(self.preview)
        self.mode.currentIndexChanged.connect(self.invalidate)
        self.tolerance.valueChanged.connect(self.invalidate)
        self.bound.valueChanged.connect(self.invalidate)
        self.constraints.toggled.connect(self.invalidate)
        self.invalidate()

    def invalidate(self, *_):
        self.conversion = None
        orthogonal = self.mode.currentText() == MODES[2]
        self.bound.setEnabled(orthogonal)
        self.tolerance.setEnabled(not orthogonal)
        self.summary.setText(f'Input: {len(self.frame.symbols):,} atoms. Preview the cell to see its dimensions and atom count.')
        self.open_button.setEnabled(False)

    def preview(self):
        from ase.geometry import cell_to_cellpar
        mode, tolerance = self.mode.currentText(), self.tolerance.value()
        bound, keep = self.bound.value(), self.constraints.isChecked()
        self.invalidate()
        try:
            result = run_data_task(self, 'Converting crystal cell',
                lambda: convert_cell(self.frame, mode, symprec=tolerance, max_coefficient=bound,
                                     keep_constraints=keep), cancellable=True)
        except LoadCancelled:
            return
        except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
            self.summary.setText(str(exc))
            return
        lengths_angles = cell_to_cellpar(result.frame.cell)
        count = len(result.frame.symbols)
        rows = '\n'.join('   '.join(f'{v: .6g}' for v in row) for row in result.transform)
        summary = (f'Atoms: {result.source_count:,} → {count:,}   (×{count / result.source_count:.6g})\n'
                   'a, b, c (Å): ' + '   '.join(f'{v:.5f}' for v in lengths_angles[:3]) +
                   '\nα, β, γ (°): ' + '   '.join(f'{v:.5f}' for v in lengths_angles[3:]) +
                   '\nNew vectors in the input lattice basis:\n' + rows)
        if keep and self.frame.info.get('constraint_notes'):
            summary += '\nOnly per-axis fixed flags can be copied. Input constraint notes:\n' + '\n'.join(
                self.frame.info['constraint_notes'])
        self.summary.setText(summary)
        self.conversion = result
        self.open_button.setEnabled(True)
