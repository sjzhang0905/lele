"""A live reciprocal lattice and mesh calculator for the displayed frame."""
from math import tau
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QApplication, QComboBox, QDoubleSpinBox, QGridLayout,
                               QGroupBox, QHBoxLayout, QLabel, QPushButton,
                               QSpinBox, QVBoxLayout)

from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .kpoint_mesh import mesh_vectors, mesh_choices, spacings, kpoints_text


def _number(value):
    if value is None:
        return '—'
    return f'{value:.9g}' if value else '0'


def _data_label():
    label = QLabel('—')
    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _grid(layout, headers):
    group = QGroupBox()
    grid = QGridLayout(group)
    grid.setHorizontalSpacing(16)
    for col, title in enumerate(headers):
        label = QLabel(title)
        if col:
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.setColumnStretch(col, 1)
        grid.addWidget(label, 0, col)
    layout.addWidget(group)
    return group, grid


def _button(layout, name, callback):
    b = QPushButton(name)
    b.setAutoDefault(False)
    b.clicked.connect(callback)
    layout.addWidget(b)
    return b


class _SpacingBox(QDoubleSpinBox):
    def textFromValue(self, value):
        text = super().textFromValue(value)
        if self.locale().decimalPoint() in text:
            return text.rstrip('0').rstrip(self.locale().decimalPoint())
        return text


class KPointDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle('K-point mesh')
        self.resize(770, 490)
        self.host = window
        self.key = self.vectors = None
        self.step = .04 * tau
        self.mode = 'upper'
        layout = QVBoxLayout(self)
        self.source = QLabel()
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setWordWrap(True)
        layout.addWidget(self.source)
        top = QHBoxLayout()
        layout.addLayout(top)
        top.addWidget(QLabel('Target spacing Δk'))
        self.target = _SpacingBox()
        self.target.setAccessibleName('Target spacing')
        self.target.setDecimals(12)
        self.target.setMinimumWidth(self.target.fontMetrics().horizontalAdvance('000000.000000000000') + 40)
        self.target.setKeyboardTracking(False)
        top.addWidget(self.target)
        self.units = QComboBox()
        self.units.setAccessibleName('Reciprocal units')
        self.units.addItem('2π/Å', tau)
        self.units.addItem('Å⁻¹', 1.)
        top.addWidget(self.units)
        top.addStretch(1)
        top.addWidget(QLabel('PBC'))
        self.pbc = QComboBox()
        self.pbc.setAccessibleName('K-point periodic directions')
        self.pbc.addItem('From file', None)
        for axes in ('xyz', 'xy', 'xz', 'yz', 'x', 'y', 'z'):
            self.pbc.addItem(axes, axes)
        self.pbc.setToolTip('x, y, z correspond to a, b, c. Explicit PBC keeps the full 3D '
                            'reciprocal lengths and sets all unselected counts to 1.')
        top.addWidget(self.pbc)
        self.pbc.currentIndexChanged.connect(self._change_pbc)
        self.lattice, basis = _grid(layout, ['Vector', 'X', 'Y', 'Z', 'Length'])
        self.estimates, estimates = _grid(layout, ['Direction', 'Length / Δk', 'Floor N', 'Δk floor',
                                                   'Ceil N', 'Δk ceil'])
        self.basis_rows, self.mesh_rows = [], []
        for i, name in enumerate(('a*', 'b*', 'c*'), 1):
            for grid, table, size in ((basis, self.basis_rows, 4), (estimates, self.mesh_rows, 5)):
                grid.addWidget(QLabel(name), i, 0)
                table.append([_data_label() for _ in range(size)])
                for j, value in enumerate(table[-1], 1):
                    grid.addWidget(value, i, j)
        choose = QHBoxLayout()
        layout.addLayout(choose)
        self.lower = _button(choose, 'Use floor', lambda: self._use('lower'))
        self.upper = _button(choose, 'Use ceil', lambda: self._use('upper'))
        self.custom, custom = _grid(layout, ['Mesh', 'a*', 'b*', 'c*'])
        custom.addWidget(QLabel('Subdivisions N'), 1, 0)
        custom.addWidget(QLabel('Actual Δk'), 2, 0)
        self.counts = []
        self.values = []
        for i, name in enumerate(('a*', 'b*', 'c*'), 1):
            spin = QSpinBox()
            spin.setRange(1, 2147483647)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            spin.setAccessibleName('Subdivisions along ' + name)
            spin.valueChanged.connect(self._manual)
            custom.addWidget(spin, 1, i)
            self.counts.append(spin)
            self.values.append(_data_label())
            custom.addWidget(self.values[-1], 2, i)
        layout.addWidget(QLabel('Explicit PBC uses the 3D mesh. Omitted axes use N = 1. '
                                'From file uses the original periodic subspace.'))
        bottom = QHBoxLayout()
        layout.addLayout(bottom)
        self.copy_button = _button(bottom, 'Copy mesh', self._copy)
        self.vector_button = _button(bottom, 'Copy vectors', self._copy_vectors)
        bottom.addStretch(1)
        self.centering = QComboBox()
        self.centering.addItems(['Gamma', 'Monkhorst-Pack'])
        self.centering.setAccessibleName('Mesh centering for export')
        bottom.addWidget(self.centering)
        self.save_button = _button(bottom, 'Save KPOINTS…', self._save)
        _button(bottom, 'Close', self.close)
        self.units.currentIndexChanged.connect(self._unit_changed)
        self.target.valueChanged.connect(self._step_changed)
        self._unit_changed()
        self.sync_kpoint_frame()

    def _change_pbc(self):
        # Never reuse a previous manual mesh as the new Ceil suggestion.
        self.mode = 'upper'
        self.sync_kpoint_frame()

    def sync_kpoint_frame(self):
        w = self.host
        f = w.frame
        valid = f is not None and bool(f.symbols) and any(f.pbc)
        key = (id(w.doc), w.frame_index, str(w.doc.path), tuple(f.pbc),
               f.cell.tobytes(), self.pbc.currentData()) if valid else ()
        if self.key == key:
            return
        self.key = key
        self.pbc.setEnabled(valid)
        error = 'Select a structure with independent periodic cell vectors.'
        try:
            self.vectors = mesh_vectors(f, self.pbc.currentData()) if valid else None
        except (ValueError, np.linalg.LinAlgError) as exc:
            error = str(exc)
            self.vectors = None
        active = self.vectors is not None
        for widget in (self.lattice, self.estimates, self.custom, self.lower, self.upper,
                       self.target, self.units, self.centering, self.copy_button, self.vector_button, self.save_button):
            widget.setEnabled(active)
        if not active:
            self.source.setText(error)
            for row in self.basis_rows + self.mesh_rows + [self.values]:
                for label in row:
                    label.setText('—')
            for spin in self.counts:
                with QSignalBlocker(spin):
                    spin.setValue(1)
            self.lower.setText('Use floor')
            self.upper.setText('Use ceil')
            return
        self.source.setText(f'{w.doc.path.name}  ·  Frame {w.frame_index+1}')
        for spin, periodic in zip(self.counts, self.vectors.any(axis=1)):
            spin.setEnabled(bool(periodic))
            if not periodic:
                with QSignalBlocker(spin):
                    spin.setValue(1)
        self._refresh()

    def _unit_changed(self):
        self.factor = self.units.currentData()
        label = self.units.currentText()
        with QSignalBlocker(self.target):
            self.target.setRange(1.e-8 / self.factor, 1.e5 / self.factor)
            self.target.setSingleStep(.005 if self.factor == tau else .01)
            self.target.setValue(self.step / self.factor)
        self.lattice.setTitle(f'Reciprocal lattice · Cartesian components and lengths ({label})')
        self.estimates.setTitle(f'Rounded meshes · spacings ({label})')
        self._title()
        self._refresh()

    def _title(self):
        mode = {'lower':'Floor', 'upper':'Ceil', None:'Manual'}[self.mode]
        self.custom.setTitle(f'Chosen mesh · {mode} · actual spacing ({self.units.currentText()})')

    def _step_changed(self, value):
        self.step = value * self.factor
        self._refresh()

    def _use(self, mode):
        self.mode = mode
        self._refresh()

    def _refresh(self):
        if self.vectors is None:
            return
        c = mesh_choices(self.vectors, self.step)
        lo, hi = (spacings(self.vectors, mesh) for mesh in (c.lower, c.upper))
        for i, vec in enumerate(self.vectors / self.factor):
            active = hi[i] is not None
            for label, value in zip(self.basis_rows[i], (*vec, np.linalg.norm(vec))):
                label.setText(_number(value) if active else '—')
            cells = (_number(c.ratios[i]) if active else '—', str(c.lower[i]),
                     _number(lo[i]/self.factor) if active else '—', str(c.upper[i]),
                     _number(hi[i]/self.factor) if active else '—')
            for label, value in zip(self.mesh_rows[i], cells):
                label.setText(value)
        for button, name, mesh in ((self.lower, 'floor', c.lower), (self.upper, 'ceil', c.upper)):
            button.setText('Use ' + name + '   ' + ' × '.join(map(str, mesh)))
            button.setEnabled(max(mesh) <= self.counts[0].maximum())
        if self.mode:
            mesh = getattr(c, self.mode)
            if max(mesh) > self.counts[0].maximum():
                self.mode = None
            else:
                for spin, n in zip(self.counts, mesh):
                    with QSignalBlocker(spin):
                        spin.setValue(n)
        self._actual()

    def _manual(self):
        self.mode = None
        self._actual()

    def mesh(self):
        return tuple(spin.value() for spin in self.counts)

    def _actual(self):
        self._title()
        if self.vectors is not None:
            for label, value in zip(self.values, spacings(self.vectors, self.mesh())):
                label.setText(_number(value/self.factor) if value is not None else '—')

    def _copy(self):
        QApplication.clipboard().setText(' '.join(map(str, self.mesh())))

    def _copy_vectors(self):
        if self.vectors is None:
            return
        lines = [f'Vector ({self.units.currentText()})\tX\tY\tZ\tLength']
        for name, row in zip(('a*', 'b*', 'c*'), self.vectors / self.factor):
            values = (*row, np.linalg.norm(row))
            fields = [f'{x:.15g}' for x in values] if values[-1] else ['—']*4
            lines.append('\t'.join([name, *fields]))
        QApplication.clipboard().setText('\n'.join(lines))

    def _save(self):
        self.sync_kpoint_frame()
        if self.vectors is None:
            return
        content = kpoints_text(self.vectors, self.mesh(), gamma=self.centering.currentIndex() == 0)
        path, _ = QFileDialog.getSaveFileName(self, 'Save uniform KPOINTS',
            str(self.host.doc.path.with_name('KPOINTS')), 'All files (*)')
        if path:
            try:
                Path(path).write_text(content, encoding='ascii')
            except OSError as exc:
                QMessageBox.warning(self, 'Cannot write KPOINTS', str(exc))
