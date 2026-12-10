"""Projection selector and plot settings for the VASP DOS window."""
import math

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .dos_curves import orbital_name
from .dos_plot import PlotOptions
from .spectrum_widgets import combo, row


class OrbitalPicker(QGroupBox):
    """A shell can select all of its components, but is never counted twice."""
    order = ('s', 'px', 'py', 'pz', 'dxy', 'dxz', 'dyz', 'dz2', 'dx2-y2')

    def __init__(self, orbitals):
        super().__init__('Orbitals')
        self.checks = {}
        self.shells = {}
        grid = QGridLayout(self)
        y = 0
        names = [k for k in self.order if k in orbitals] + [k for k in orbitals if k not in self.order]
        for shell in 'spdf':
            keys = [k for k in names if k.startswith(shell)]
            if not keys:
                continue
            master = QCheckBox(shell)
            self.shells[shell] = master
            grid.addWidget(master, y, 0)
            if keys == [shell]:
                self.checks[shell] = master
            else:
                boxes = []
                for j, key in enumerate(keys):
                    child = QCheckBox(orbital_name(key))
                    child.setToolTip(f'{key} in the original VASP axes')
                    self.checks[key] = child
                    boxes.append(child)
                    grid.addWidget(child, y+j//3, 1+j%3)
                master.setToolTip('Check or clear all '+shell+' components')
                master.clicked.connect(lambda checked, b=boxes: self._set(b, checked))
                for child in boxes:
                    child.toggled.connect(lambda _, b=boxes, p=master: self._sync(p, b))
            y += (len(keys)+2)//3
        if names:
            all_button = QPushButton('All orbitals')
            clear = QPushButton('Clear')
            all_button.clicked.connect(lambda: self._set(self.checks.values(), True))
            clear.clicked.connect(lambda: self._set(self.checks.values(), False))
            grid.addLayout(row(all_button, clear), y, 0, 1, 4)

    @staticmethod
    def _set(boxes, checked):
        for box in boxes:
            box.setChecked(checked)

    @staticmethod
    def _sync(parent, boxes):
        n = sum(cb.isChecked() for cb in boxes)
        with QSignalBlocker(parent):
            parent.setTristate(0 < n < len(boxes))
            parent.setCheckState(Qt.CheckState.Unchecked if n == 0 else
                                 Qt.CheckState.Checked if n == len(boxes) else Qt.CheckState.PartiallyChecked)

    def keys(self):
        return tuple(k for k, button in self.checks.items() if button.isChecked())


class PlotControls(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        self.arrangement = combo([('panels', 'Group by panel number'), ('overlay', 'Overlay all'),
                                  ('single', 'One panel per curve')])
        self.energy = combo([(True, 'E − Fermi energy'), (False, 'File energy')])
        self.energy.setToolTip('Each calculation has its own Fermi energy and shift.')
        self.limits = {}
        form.addRow('Layout', self.arrangement)
        form.addRow('Energy', self.energy)
        for name in ('X (eV)', 'Y'):
            pair = QLineEdit(), QLineEdit()
            self.limits[name[0]] = pair
            for edit, end in zip(pair, ('Min', 'Max')):
                edit.setPlaceholderText(end+' · auto')
                edit.setAccessibleName(name+' '+end)
                edit.editingFinished.connect(self.changed)
            form.addRow(name, row(*pair))
        full = QPushButton('Auto limits')
        near = QPushButton('−6 to +4 eV')
        full.clicked.connect(self.reset_limits)
        near.clicked.connect(self.near_fermi)
        form.addRow(row(full, near))
        self.sigma = QDoubleSpinBox()
        self.sigma.setDecimals(4)
        self.sigma.setRange(0, 1000.)
        self.sigma.setSingleStep(.1)
        self.sigma.setValue(1.)
        self.sigma.setToolTip('Standard deviation of the display broadening. Set to zero for raw DOS.')
        self.sigma_unit = combo([('grid', 'grid steps'), ('eV', 'eV')])
        self.sigma_unit.currentIndexChanged.connect(lambda _: self.changed.emit())
        form.addRow('Gaussian σ', row(self.sigma, self.sigma_unit))
        self.sigma_equivalent = QLabel()
        self.sigma_equivalent.setWordWrap(True)
        self.sigma_equivalent.setToolTip('For the active DOSCAR. Each source uses its own energy grid.')
        form.addRow('', self.sigma_equivalent)
        self.width = QDoubleSpinBox()
        self.width.setRange(.2, 6.)
        self.width.setDecimals(1)
        self.width.setSingleStep(.1)
        self.width.setValue(1.3)
        self.font = QSpinBox()
        self.font.setRange(7, 24)
        self.font.setValue(10)
        form.addRow('Line width', self.width)
        form.addRow('Label size', self.font)
        self.flags = {}
        for key, text in [('share_y', 'Use the same Y scale'), ('fermi', 'Fermi reference lines'),
                          ('legend', 'Show legend'), ('fill', 'Fill under curves')]:
            box = QCheckBox(text)
            box.setChecked(key != 'share_y')
            layout.addWidget(box)
            self.flags[key] = box
            box.toggled.connect(lambda _: self.changed.emit())
        self.arrangement.currentIndexChanged.connect(lambda _: self.changed.emit())
        self.energy.currentIndexChanged.connect(self.reset_limits)
        for spin in (self.font, self.width, self.sigma):
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda _: self.changed.emit())
        layout.addStretch()

    def show_sigma_equivalent(self, source):
        if source is None:
            self.sigma_equivalent.clear()
            return
        energy = source.data.energy
        step = (energy[-1] - energy[0]) / max(1, len(energy) - 1)
        if self.sigma.value() == 0:
            text = 'Raw DOS'
        elif step > 0 and self.sigma_unit.currentData() == 'grid':
            text = f'σ = {self.sigma.value() * step:.5g} eV for this source'
        elif step > 0:
            text = f'σ = {self.sigma.value() / step:.5g} grid steps for this source'
        else:
            text = ''
        self.sigma_equivalent.setText(text)

    def reset_limits(self):
        for pair in self.limits.values():
            for edit in pair:
                edit.clear()
        self.changed.emit()

    def near_fermi(self):
        self.energy.setCurrentIndex(0)
        self.limits['X'][0].setText('-6')
        self.limits['X'][1].setText('4')
        self.changed.emit()

    def _bounds(self, axis):
        values = [e.text().strip().replace('−', '-') for e in self.limits[axis]]
        if not any(values):
            return None
        try:
            a, b = map(float, values)
            if math.isfinite(a) and math.isfinite(b) and a < b:
                return a, b
        except ValueError:
            pass
        raise ValueError(f'Enter both {axis} limits (min < max), or leave both empty.')

    def options(self):
        return PlotOptions(layout=self.arrangement.currentData(), relative=self.energy.currentData(),
                           font=self.font.value(), width=self.width.value(),
                           sigma=self.sigma.value(), sigma_unit=self.sigma_unit.currentData(),
                           xlim=self._bounds('X'), ylim=self._bounds('Y'),
                           **{k: b.isChecked() for k, b in self.flags.items()})
