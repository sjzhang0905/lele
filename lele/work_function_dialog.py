"""LOCPOT / VASPKIT work functions. Imported only from the Analysis action."""
from functools import partial
from pathlib import Path

import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSpinBox, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT
from .plot_canvas import PlotCanvas, PlotSize
from matplotlib.figure import Figure

from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .figure_export import FILTERS, RASTER_FORMATS, export_figure, figure_output_path
from .operations import run_data_task, ui_operation
from .output_text import LoadCancelled
from .png_export import PngSettings
from .work_function import PotentialSource, analyze, export_data, read_fermi, read_locpot, read_planar_table
from .work_function_plot import plot_potential


class _Navigation(NavigationToolbar2QT):
    # Saving needs both inputs. There is one explicitly gated export action.
    toolitems = tuple(t for t in NavigationToolbar2QT.toolitems if t[3] in
                      ('home', 'back', 'forward', 'pan', 'zoom'))

    def save_figure(self, *args):
        self.parent().save_plot()


def _label():
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _group(layout, name):
    box = QGroupBox(name)
    layout.addWidget(box)
    return QVBoxLayout(box)


def _row(layout, *widgets):
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(QLabel(widget) if isinstance(widget, str) else widget)
    layout.addLayout(row)


def _entry(text):
    entry = QLineEdit()
    entry.setPlaceholderText(text)
    entry.setAccessibleName(text)
    return entry


def _number(widget, what):
    try:
        value = float(widget.text().strip().replace('−', '-'))
        if np.isfinite(value):
            return value
    except ValueError:
        pass
    raise ValueError('Enter a finite number for ' + what + '.')


class WorkFunctionDialog(QDialog):
    def __init__(self, parent=None, *, document=None):
        super().__init__(parent)
        self.setWindowTitle('Work function')
        self.resize(1070, 665)
        self.source = self.result = self._pair = None
        self.directory = Path(document.path).parent if document else Path.home()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.refresh)
        layout = QHBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setFixedWidth(max(280, self.fontMetrics().horizontalAdvance('0') * 35))
        settings = QWidget()
        scroll.setWidget(settings)
        left = QVBoxLayout(settings)
        left.setContentsMargins(0, 0, 6, 0)
        layout.addWidget(scroll)
        self._controls(left)
        right = QVBoxLayout()
        layout.addLayout(right, 1)
        from .curve_style import CurveControls
        self.curve_style = CurveControls(right, self.refresh, 1.65)
        self.figure = Figure(facecolor='white', figsize=(8.2, 5.2))
        self.canvas = PlotCanvas(self.figure, self.plot_size)
        self.nav = _Navigation(self.canvas, self)
        right.addWidget(self.nav)
        right.addWidget(self.canvas, 1)
        self.prompt = _label()
        self.prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.prompt.setStyleSheet('font-size: 16px; padding: 15px;')
        right.addWidget(self.prompt, 1)
        self.summary, self.warning = _label(), _label()
        self.warning.setStyleSheet('color: #96480f;')
        right.addWidget(self.summary)
        right.addWidget(self.warning)
        self.export_button = QPushButton('Export planar data…')
        self.save_button = QPushButton('Save work function…')
        self.export_button.clicked.connect(self.save_data)
        self.save_button.clicked.connect(self.save_plot)
        _row(right, self.export_button, self.save_button)
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

        self._empty('Choose a LOCPOT or PLANAR_AVERAGE.dat, then supply E-fermi from the same calculation.')
        if document and document.format_name == 'VASP LOCPOT':
            try:
                self.set_source(PotentialSource.from_document(document))
            except ValueError as exc:
                self._empty(str(exc))

    def _controls(self, layout):
        pot = _group(layout, '1   Planar potential')
        self.locpot = QPushButton('LOCPOT…')
        self.table = QPushButton('PLANAR_AVERAGE.dat…')
        self.table.setToolTip('Read distance (Å) and potential (eV) from PLANAR_AVERAGE.dat.')
        self.locpot.clicked.connect(lambda: self.choose_source(True))
        self.table.clicked.connect(lambda: self.choose_source(False))
        _row(pot, self.locpot, self.table)
        self.source_label = _label()
        pot.addWidget(self.source_label)
        self.axis, self.channel = QComboBox(), QComboBox()
        self.axis.setToolTip('The distance is perpendicular to each plane, including in a skew cell.')
        for combo in (self.axis, self.channel):
            pot.addWidget(combo)
            combo.hide()
            combo.currentIndexChanged.connect(self._resample)
        ef = _group(layout, '2   Fermi energy (eV)')
        self.fermi_box = ef.parentWidget()
        self.fermi_box.setEnabled(False)
        self.fermi = _entry('Type E-fermi')
        self.fermi.setClearButtonEnabled(True)
        self.outcar = QPushButton('OUTCAR…')
        self.outcar.clicked.connect(self.choose_outcar)
        _row(ef, self.fermi, self.outcar)
        self.fermi_source = _label()
        ef.addWidget(self.fermi_source)
        self.fermi.textChanged.connect(self._manual_fermi)

        vac = _group(layout, 'Vacuum reference')
        self.auto_vac = QCheckBox('Automatic interval (Å)')
        self.auto_vac.setChecked(True)
        self.auto_vac.setToolTip('Check the highlighted region. For inequivalent slab faces, '
                                'set a separate interval on each side.')
        self.xmin, self.xmax = _entry('Start (Å)'), _entry('End (Å)')
        vac.addWidget(self.auto_vac)
        _row(vac, self.xmin, self.xmax)
        self.window_size = QSpinBox()
        self.window_size.setRange(1, 999999)
        self.window_size.setValue(21)
        self.window_size.setSingleStep(2)
        self.window_size.setToolTip('Odd moving window for the vacuum mean. Set to 1 to use raw data.')
        self.window_size.setKeyboardTracking(False)
        _row(vac, 'Smoothing (points)', self.window_size)
        self.smoothed = QCheckBox('Show smoothed curve')
        vac.addWidget(self.smoothed)

        self.plot_size = PlotSize()
        layout.addWidget(self.plot_size)
        plot = _group(layout, 'Figure')
        self.title = _entry('Optional title')
        plot.addWidget(self.title)
        self.auto_y = QCheckBox('Automatic Y limits (eV)')
        self.auto_y.setChecked(True)
        self.ymin, self.ymax = _entry('Min (eV)'), _entry('Max (eV)')
        plot.addWidget(self.auto_y)
        _row(plot, self.ymin, self.ymax)
        self.fontsize = QDoubleSpinBox()
        self.fontsize.setRange(7, 28)
        self.fontsize.setDecimals(1)
        self.fontsize.setValue(13)
        self.dpi = QSpinBox()
        self.dpi.setRange(50, 1200)
        self.dpi.setValue(300)
        _row(plot, 'Font', self.fontsize, 'DPI', self.dpi)
        layout.addStretch()
        for field in (self.xmin, self.xmax, self.ymin, self.ymax):
            field.setEnabled(False)
            field.textChanged.connect(self._schedule)
        for control in (self.auto_vac, self.smoothed, self.auto_y):
            control.toggled.connect(self._schedule)
        for spin in (self.fontsize, self.window_size):
            spin.valueChanged.connect(self._schedule)
        self.title.textChanged.connect(self._schedule)

    def _empty(self, message):
        self._timer.stop()
        self.result = None
        self.save_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.nav.hide()
        self.canvas.hide()
        self.summary.clear()
        self.warning.clear()
        self.prompt.setText(message)
        self.prompt.show()

    def choose_source(self, grid):
        description = 'LOCPOT' if grid else 'PLANAR_AVERAGE.dat'
        file_filter = 'Local potential (*LOCPOT*)' if grid else 'Planar potential (*.dat *.txt)'
        name, _ = QFileDialog.getOpenFileName(self, 'Choose ' + description, str(self.directory),
                                              file_filter + ';;All files (*)')
        if not name:
            return
        task = partial(read_locpot if grid else read_planar_table, name)
        try:
            source = run_data_task(self, 'Reading ' + description, task, cancellable=True)
        except LoadCancelled:
            return
        except Exception as exc:
            QMessageBox.warning(self, 'Could not open potential', str(exc))
            return
        self.set_source(source)

    def set_source(self, source):
        # Never carry E-fermi or a vacuum interval over to another file.
        self.source, self.directory = source, source.path.parent
        self._pair = None
        self._empty('Reading potential…')
        self.source_label.setText(source.path.name)
        self.source_label.setToolTip(str(source.path))
        self.setWindowTitle('Work function · ' + source.path.name)
        for combo, choices, default in ((self.axis, source.planes, 2),
                                         (self.channel, source.channels, 0)):
            with QSignalBlocker(combo):
                combo.clear()
                combo.addItems(choices)
                combo.setCurrentIndex(default)
                combo.setVisible(len(choices) > 1)
        self.auto_y.setChecked(True)
        self.title.clear()
        self.fermi_box.setEnabled(True)
        self.fermi.clear()
        self._manual_fermi()
        self._resample()
        sibling = source.path.with_name('OUTCAR')
        if sibling.is_file() and self._pair is not None:
            self.load_outcar(sibling)

    def _resample(self):
        self._pair = None
        self._empty('Averaging planes…')
        self.auto_vac.setChecked(True)
        task = partial(self.source.profile, self.axis.currentIndex(), self.channel.currentIndex())
        try:
            self._pair = (run_data_task(self, 'Averaging the local potential', task, cancellable=True)
                          if self.source.grids else task())
            self.refresh()
        except LoadCancelled:
            self._empty('Averaging cancelled. Choose another axis or reopen the potential.')
        except (OSError, ValueError, MemoryError) as exc:
            self._empty(str(exc))

    def choose_outcar(self):
        name, _ = QFileDialog.getOpenFileName(self, 'Choose OUTCAR from the same calculation',
                                              str(self.directory), 'VASP output (*OUTCAR*);;All files (*)')
        if name:
            self.load_outcar(Path(name))

    def load_outcar(self, path):
        self.fermi.clear()
        self._empty('Reading E-fermi…')
        try:
            task = partial(read_fermi, path, self.source.frame)
            value = run_data_task(self, 'Reading E-fermi', task, cancellable=True)
            self.fermi.setText(str(value))
            self.fermi_source.setText(f'{Path(path).name} · last E-fermi. Verify the same run.')
        except LoadCancelled:
            self.fermi_source.setText('Read cancelled. Enter E-fermi or retry.')
        except (OSError, ValueError, MemoryError) as exc:
            self.fermi_source.setText(str(exc))
        self.fermi_source.setToolTip(str(path))
        self.refresh()

    def _manual_fermi(self):
        self.fermi_source.setToolTip('')
        self.fermi_source.setText('Manual value. Use the same run.' if self.fermi.text().strip()
                                  else 'Required to calculate Φ.')
        self._schedule()

    def _schedule(self, *_):
        for control, auto in ((self.xmin, self.auto_vac), (self.xmax, self.auto_vac),
                              (self.ymin, self.auto_y), (self.ymax, self.auto_y)):
            control.setEnabled(not auto.isChecked())
        self.result = None
        self.export_button.setEnabled(False)
        self.save_button.setEnabled(False)
        if self._pair is not None:
            self._timer.start(160)

    def refresh(self):
        self._timer.stop()
        if self._pair is None:
            return
        try:
            bounds = None if self.auto_vac.isChecked() else (
                _number(self.xmin, 'interval start'), _number(self.xmax, 'interval end'))
            ylim = None if self.auto_y.isChecked() else (
                _number(self.ymin, 'Y min'), _number(self.ymax, 'Y max'))
            fermi = _number(self.fermi, 'E-fermi') if self.fermi.text().strip() else None
            result = analyze(*self._pair, window=self.window_size.value(), bounds=bounds, fermi=fermi)
            ax = plot_potential(self.figure, result, smoothed=self.smoothed.isChecked(),
                                title=self.title.text().strip(), ylim=ylim, fontsize=self.fontsize.value(),
                                width=self.curve_style.width.value(), sigma=self.curve_style.sigma.value())
        except (ValueError, OverflowError, MemoryError) as exc:
            self._empty(str(exc))
            return
        if self.auto_vac.isChecked():
            a, b = result.distance[result.selected][[0, -1]]
            # Preserve inclusive endpoints when switching to manual mode.
            for control, v in ((self.xmin, np.floor(a*1e6)), (self.xmax, np.ceil(b*1e6))):
                with QSignalBlocker(control):
                    control.setText('' if result.method == 'Top 5%' else f'{v*1e-6:.6f}')
        if self.auto_y.isChecked():
            for control, value in zip((self.ymin, self.ymax), ax.get_ylim()):
                with QSignalBlocker(control):
                    control.setText(f'{value:.6g}')
        self.result = result
        self.prompt.hide()
        self.nav.show()
        self.canvas.show()
        self.nav.update()
        self.canvas.draw_idle()
        self.export_button.setEnabled(True)
        self.save_button.setEnabled(result.phi is not None)
        self.save_button.setToolTip('Supply E-fermi to save the work function.' if fermi is None
                                    else 'Export SVG, PDF or a raster image at the selected DPI.')
        levels = f'E_vac ≈ {result.vacuum:.5f} eV'
        if fermi is not None:
            levels += f'    ·    E_F = {fermi:.5f} eV    ·    Φ ≈ {result.phi:.5f} eV'
        slope = '' if result.slope is None else f'    ·    Slope {result.slope:+.4f} eV/Å'
        self.summary.setText(f'{levels}\n{result.method}    ·    Window {result.window} points'
                             f'    ·    Raw spread {result.spread:.4f} eV{slope}')
        issues = list(result.warnings)
        if fermi is None:
            issues.append('Preview only. Choose OUTCAR or enter E-fermi to calculate Φ')
        if issues:
            self.warning.setText('. '.join(issues) + '.')
        else:
            self.warning.setText('Check that the shaded interval lies in vacuum on the intended slab face.')

    def save_data(self):
        result = self.result
        if result is None:
            return
        default = self.directory / 'PLANAR_AVERAGE.dat'
        if default == self.source.path:
            default = default.with_name('PLANAR_AVERAGE_LELE.dat')
        name, file_filter = QFileDialog.getSaveFileName(
            self, 'Export planar data', str(default), 'Planar potential (*.dat);;CSV with smoothed values (*.csv)')
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() not in ('.csv', '.dat'):
            path = Path(name + ('.csv' if '*.csv' in file_filter else '.dat'))
        try:
            run_data_task(self, 'Exporting planar data', partial(export_data, path, result), cancellable=True)
        except LoadCancelled:
            pass
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Could not export data', str(exc))

    def save_plot(self):
        if self.result is None or self.result.phi is None:
            return
        name, file_filter = QFileDialog.getSaveFileName(self, 'Save work function',
                                                        str(self.directory / 'work_function.svg'), FILTERS)
        if not name or self.result is None or self.result.phi is None:
            return
        try:
            path = figure_output_path(name, file_filter)
            dpi = self.dpi.value()
            settings = None
            if path.suffix.lower() in RASTER_FORMATS:
                self.canvas.draw()
                w, h = self.figure.get_size_inches()
                settings = PngSettings(round(w*dpi), round(h*dpi), supersample=1)
            with ui_operation(self, 'Exporting work function'):
                export_figure(path, self.figure, settings, raster_dpi=dpi)
        except Exception as exc:
            QMessageBox.warning(self, 'Could not save work function', str(exc))
