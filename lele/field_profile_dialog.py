"""Read-only field plots with independent geometry, sampling and view controls."""
from dataclasses import replace
from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .boundary_selection import AtomImage
from .core import Frame
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .field_profiles import (atom_line, export_profile_csv, grid_average, grid_families, parallel_average,
                             MAX_LINE_SAMPLES, MAX_PLANES, MAX_SUBDIVISIONS)
from .operations import run_data_task
from .output_text import LoadCancelled
from .periodic_geometry import periodic_basis


def _spin(low, high, value):
    widget = QSpinBox()
    widget.setKeyboardTracking(False)
    widget.setRange(low, high)
    widget.setValue(value)
    return widget


def _row(layout):
    row = QHBoxLayout()
    layout.addLayout(row)
    return row


def _add(row, caption, control):
    row.addWidget(QLabel(caption))
    row.addWidget(control)


class FieldProfileDialog(QDialog):
    def __init__(self, volume, frame, mode, parent=None, *, source=None, fitted=None, picks=None):
        super().__init__(parent)
        if mode not in ('planes', 'line'):
            raise ValueError('Choose a plane or atom-to-atom field profile.')
        self.mode = mode
        self.source = Path(source) if source else Path('Field')
        self.original_frame = frame
        self.original_volume = volume
        self.picks = picks
        # Freeze the geometry of this analysis without copying a large data grid.
        self.volume = replace(volume, origin=volume.origin.copy(), voxel_vectors=volume.voxel_vectors.copy())
        self.fit = (fitted.normal.copy(), fitted.center.copy()) if fitted is not None else None
        self.profile = None
        self.dirty = False
        kind = 'Planar average' if mode == 'planes' else 'Line between atoms'
        self.setWindowTitle(kind + ' · ' + self.source.name)
        self.resize(890, 665)
        layout = QVBoxLayout(self)
        dataset = QLabel(f'{self.source.name}   ·   {volume.label or "Scalar field"}   ·   '
                         + ' × '.join(map(str, volume.data.shape)))
        dataset.setTextFormat(Qt.TextFormat.PlainText)
        dataset.setWordWrap(True)
        layout.addWidget(dataset)
        if mode == 'planes':
            self._plane_controls(layout)
        else:
            self.frame = Frame(list(frame.symbols), frame.positions.copy(), frame.cell.copy(), frame.pbc)
            self._line_controls(layout)
        self._plot_controls(layout)
        if mode == 'line' and picks:
            initial = picks()
            if len(initial) == 2:
                self._set_endpoints(initial)
        self.calculate()

    def _plane_controls(self, layout):
        row = _row(layout)
        self.family = QComboBox()
        self.family.addItems(grid_families(self.volume, self.original_frame) +
                             ['Custom Cartesian normal', 'Parallel to fitted plane'])
        self.family.setCurrentIndex(2)
        self.family.model().item(4).setEnabled(self.fit is not None)
        self.family.setToolTip('Grid 1–2 is XY for an XYZ-aligned grid. To use a fit, create it before opening this plot.')
        _add(row, 'Plane', self.family)
        self.distance_mode = QComboBox()
        self.distance_mode.addItems(['Perpendicular distance', 'Along remaining grid vector'])
        row.addWidget(self.distance_mode)
        self.normal = QLineEdit('0 0 1')
        self.normal.setPlaceholderText('Cartesian normal, e.g. 1 0 1')
        self.normal.setToolTip('Three Cartesian components in the coordinate system of the structure.')
        row.addWidget(self.normal)
        self.normal.hide()
        row.addStretch()
        self.refinement = QWidget()
        fine = QHBoxLayout(self.refinement)
        fine.setContentsMargins(0, 0, 0, 0)
        self.planes = _spin(2, MAX_PLANES, 121)
        self.divisions = _spin(2, MAX_SUBDIVISIONS, 24)
        self.divisions.setToolTip('Subdivisions along each triangle edge. Double this value to check convergence.')
        _add(fine, 'Planes', self.planes)
        _add(fine, 'Triangle subdivisions', self.divisions)
        fine.addStretch()
        layout.addWidget(self.refinement)
        self.refinement.hide()
        self.family.currentIndexChanged.connect(self._plane_options)
        for signal in (self.distance_mode.currentIndexChanged, self.planes.valueChanged,
                       self.divisions.valueChanged, self.normal.textChanged):
            signal.connect(self._mark_dirty)

    def _plane_options(self, index):
        self.distance_mode.setVisible(index < 3)
        self.normal.setVisible(index == 3)
        self.refinement.setVisible(index >= 3)
        self._mark_dirty()

    def _line_controls(self, layout):
        row = _row(layout)
        count = len(self.frame.symbols)
        self.atoms = [_spin(1, count, 1), _spin(1, count, min(count, 2))]
        self.endpoints = [AtomImage(w.value()-1) for w in self.atoms]
        for i, (label, widget) in enumerate(zip(('From atom', 'To atom'), self.atoms)):
            _add(row, label, widget)
            widget.setToolTip('1-based atom index. Typing an index selects its original, untranslated position.')
            widget.valueChanged.connect(partial(self._edit_endpoint, i))
        self.use_selection = QPushButton('Use canvas selection')
        self.use_selection.setAutoDefault(False)
        self.use_selection.setEnabled(self.picks is not None)
        self.use_selection.clicked.connect(self._use_selection)
        row.addWidget(self.use_selection)
        row.addStretch()
        row = _row(layout)
        self.samples = _spin(2, MAX_LINE_SAMPLES, 401)
        _add(row, 'Samples', self.samples)
        self.shortest = QCheckBox('Shortest periodic segment')
        self.shortest.setToolTip('By default the segment joins the exact two images picked on the canvas.')
        self.shortest.setEnabled(periodic_basis(self.frame) is not None)
        row.addWidget(self.shortest)
        row.addStretch()
        self.samples.valueChanged.connect(self._mark_dirty)
        self.shortest.toggled.connect(self._mark_dirty)

    def _edit_endpoint(self, i, number):
        self.endpoints[i] = AtomImage(number-1)
        self._mark_dirty()

    def _set_endpoints(self, pair):
        self.dirty = True
        self.endpoints = list(pair)
        for widget, item in zip(self.atoms, pair):
            with QSignalBlocker(widget):
                widget.setValue(item.index+1)

    def _use_selection(self):
        try:
            chosen = self.picks()
            f, v = self.original_frame, self.original_volume
            if (f.symbols != self.frame.symbols or f.pbc != self.frame.pbc
                    or not np.array_equal(f.positions, self.frame.positions)
                    or not np.array_equal(f.cell, self.frame.cell)
                    or not np.array_equal(v.origin, self.volume.origin)
                    or not np.array_equal(v.voxel_vectors, self.volume.voxel_vectors)):
                raise ValueError('The source geometry changed. Reopen the line plot to use the new coordinates.')
            if len(chosen) != 2:
                raise ValueError('Select exactly two atom positions on the canvas, in order.')
            self._set_endpoints(chosen)
            self.calculate()
        except ValueError as error:
            self.note.setText(str(error))

    def _plot_controls(self, layout):
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from .figure_export import FigureExportToolbar
        row = _row(layout)
        self.auto_y = QCheckBox('Auto Y range')
        self.auto_y.setChecked(True)
        row.addWidget(self.auto_y)
        self.y_min, self.y_max = QLineEdit(), QLineEdit()
        for label, widget in (('Y min', self.y_min), ('Y max', self.y_max)):
            widget.setMaximumWidth(125)
            widget.setEnabled(False)
            widget.setToolTip('Decimal or scientific notation, e.g. −0.02 or 5e-3.')
            _add(row, label, widget)
            widget.editingFinished.connect(self._scale_y)
        row.addStretch()
        self.plot_button = QPushButton('Update curve')
        self.plot_button.setDefault(True)
        self.plot_button.clicked.connect(self.calculate)
        row.addWidget(self.plot_button)
        self.auto_y.toggled.connect(self._scale_y)
        from .curve_style import CurveControls
        self.curve_style = CurveControls(layout, self._draw_profile, 1.65)
        self.figure = Figure(figsize=(7, 4), layout='constrained', facecolor='white')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.axes = self.figure.add_subplot(111)
        self.toolbar = FigureExportToolbar(self.canvas, self)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.note)
        row = _row(layout)
        row.addStretch()
        self.export = QPushButton('Export CSV…')
        self.export.setAutoDefault(False)
        self.export.clicked.connect(self.export_csv)
        row.addWidget(self.export)

    def _mark_dirty(self, *_):
        self.dirty = True
        self.export.setEnabled(False)
        self.toolbar.setEnabled(False)
        self.note.setText('Sampling settings changed. Click Update curve to apply them.')

    def _task(self):
        # Read controls on the GUI thread. Only numerical work runs on the worker.
        if self.mode == 'line':
            return partial(atom_line, self.volume, self.frame, *self.endpoints,
                           samples=self.samples.value(), shortest=self.shortest.isChecked())
        which = self.family.currentIndex()
        if which < 3:
            return partial(grid_average, self.volume, which, along_vector=self.distance_mode.currentIndex() == 1)
        if which == 3:
            parts = self.normal.text().replace(',', ' ').replace('−', '-').split()
            try:
                normal, center = [float(p) for p in parts], None
            except ValueError:
                raise ValueError('Enter three Cartesian normal components, e.g. 1 0 1.') from None
        else:
            if self.fit is None:
                raise ValueError('Fit a plane before opening this dialog.')
            normal, center = self.fit
        return partial(parallel_average, self.volume, normal, center,
                       planes=self.planes.value(), subdivisions=self.divisions.value())

    def calculate(self):
        if self.profile is not None and not self.dirty:
            self._scale_y()
            return
        self._mark_dirty()
        try:
            profile = run_data_task(self, 'Calculating field profile', self._task(), cancellable=True)
        except LoadCancelled:
            self.note.setText('Calculation cancelled. Click Update curve to retry.')
            return
        except (ValueError, MemoryError, OSError, OverflowError) as error:
            self.note.setText(str(error) or 'Insufficient memory for this field profile.')
            return
        self.profile = profile
        self.dirty = False
        self.export.setEnabled(True)
        self.toolbar.setEnabled(True)
        self.toolbar.update()
        self._draw_profile()

    def _draw_profile(self):
        profile = self.profile
        if profile is None or self.dirty:
            return
        ax = self.axes
        ax.clear()
        ax.set_axisbelow(True)
        ax.grid(True, alpha=.24)
        self.curve_style.plot(ax, profile.distance, profile.values, color='#146597',
                marker='o' if np.isfinite(profile.values).sum() <= 60 else None, markersize=3.4)
        if self.mode == 'planes' and self.family.currentIndex() == 4 and np.any(profile.distance == 0):
            ax.axvline(0, color='#566677', linewidth=1., linestyle='--')
        ax.set_xlim(profile.distance[0], profile.distance[-1])
        ax.set_xlabel(profile.x_label)
        unit = profile.unit or 'source-file units'
        quantity = 'Field value' if self.mode == 'line' else 'Plane mean'
        ax.set_ylabel(f'{quantity} ({unit})', parse_math=False)
        ax.set_title(f'{self.volume.label or "Scalar field"} · {profile.title}', parse_math=False)
        ax.ticklabel_format(axis='y', style='sci', scilimits=(-3, 4), useOffset=False)
        self._scale_y()
        self.canvas.draw_idle()

    def _scale_y(self, *_):
        automatic = self.auto_y.isChecked()
        self.y_min.setEnabled(not automatic)
        self.y_max.setEnabled(not automatic)
        if self.profile is None:
            return
        if automatic:
            self.axes.autoscale(axis='y')
            lo, hi = self.axes.get_ylim()
            self.y_min.setText(f'{lo:.12g}')
            self.y_max.setText(f'{hi:.12g}')
        else:
            try:
                lo, hi = (float(w.text().strip().replace('−', '-')) for w in (self.y_min, self.y_max))
                if not (-1.e100 < lo < hi < 1.e100):
                    raise ValueError
                self.axes.set_ylim(lo, hi)
            except ValueError:
                self.note.setText('Enter finite limits with Y min < Y max. The requested range was not applied.')
                return
        if not self.dirty:
            data = self.profile.values
            self.note.setText(f'{data.size:,} samples · min {np.nanmin(data):.6g} · '
                              f'max {np.nanmax(data):.6g}\n{self.profile.detail}')
        self.canvas.draw_idle()

    def export_csv(self):
        profile = self.profile
        if profile is None or self.dirty:
            return
        default = self.source.with_name(f'{self.source.stem}_{self.mode}.csv')
        filename, _ = QFileDialog.getSaveFileName(self, 'Export field profile', str(default), 'CSV (*.csv)')
        if filename:
            try:
                run_data_task(self, 'Exporting field profile',
                              partial(export_profile_csv, profile, filename), cancellable=True)
            except LoadCancelled:
                return
            except (ValueError, OSError) as error:
                QMessageBox.warning(self, 'Could not export field profile', str(error))
