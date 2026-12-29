"""Nonmodal DOS workspace. Only imported by the Density of states command."""
from pathlib import Path

from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget)
from .plot_canvas import PlotCanvas
from matplotlib.figure import Figure

from .dialog_policy import QDialog, QFileDialog, QInputDialog, QColorDialog, QMessageBox
from .dos_controls import OrbitalPicker, PlotControls
from .spectrum_widgets import Navigation as _Navigation, label as _label, button as _button, combo, row
from .dos_curves import (F_NAMES, MAX_CURVES, SPIN_MODES, Source, export_csv, orbital_hint,
                         orbital_name, projection_curves, resolve_sites, total_curve)
from .dos_link import canvas_sites, show_structure
from .dos_plot import COLORS, TOTAL_COLOR, MAX_PANELS, draw_dos, panel_groups, reflow_legends
from .figure_export import save_figure_dialog
from .operations import run_data_task
from .output_text import LoadCancelled
from .saved_fragments import index_summary
from .dos_workflow import activate, read_pair


class DensityOfStatesDialog(QDialog):
    def __init__(self, window, document=None, link=None):
        super().__init__(window)
        self.owner = window
        self.dos_document, self.link = document, link
        self.sources, self.curves = [], []
        self.artists = {}
        self.serial = 0
        self.directory = window.doc.path.parent if window.doc else Path.home()
        self.setWindowTitle('Density of states · VASP')
        self.resize(1150, 735)
        self.setAcceptDrops(True)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        base = QVBoxLayout(self)
        self.source_box = QComboBox()
        self.source_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.source_box.setMinimumContentsLength(10)
        self.source_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.open_button = _button('Open DOSCAR…', self.choose_pair,
                                   'Use POSCAR from the same folder, or choose a file. Open another pair to compare.')
        self.manual = QCheckBox('Choose POSCAR manually')
        self.remove_source = _button('Unload', self.unload, 'Remove this source and its curves from this window.')
        base.addLayout(row(self.open_button, self.manual, self.source_box, self.remove_source))
        self.info = _label()
        base.addWidget(self.info)
        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        base.addWidget(body, 1)
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(315)
        body.addWidget(self.tabs)
        self.build_projection_tab()
        self.build_curve_tab()
        self.plot = PlotControls()
        self.add_tab(self.plot, 'Plot')
        self.plot.changed.connect(self.schedule)
        right = QWidget()
        view = QVBoxLayout(right)
        view.setContentsMargins(4, 0, 0, 0)
        body.addWidget(right)
        self.figure = Figure(figsize=(7, 5), facecolor='white')
        self.canvas = PlotCanvas(self.figure, self.plot.plot_size)
        self.canvas.mpl_connect('pick_event', self.on_pick)
        self.canvas.mpl_connect('motion_notify_event', self.legend_hover)
        self.canvas.axesSizeChanged.connect(self.fit_legends)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.canvas)
        self.scroll.setMinimumWidth(305)
        self.toolbar = _Navigation(self.canvas, self)
        view.addWidget(self.toolbar)
        view.addWidget(self.scroll, 1)
        body.setStretchFactor(1, 1)
        body.setSizes([368, 766])
        self.centers = _label()
        self.centers.setToolTip('Raw first moments relative to each Fermi level, over the complete grid and up to Ef. Each site and orbital counts once. Plot limits, shifts and smoothing do not affect these values.')
        view.addWidget(self.centers)
        self._center_key = None
        self._densities = {}
        self.message = _label()
        self.message.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.save = _button('Save plot…', self.save_plot)
        self.csv = _button('Export CSV…', self.save_data, 'Raw visible curves on E − Ef grids. Spin columns are up and negative down. No smoothing or plot offsets.')
        base.addLayout(row(self.message, self.save, self.csv))
        self.source_box.currentIndexChanged.connect(self.source_changed)
        self.finished.connect(self.release_data)
        self.source_changed()
        self.render()
        if link is not None:
            self.add_source(link.data)

    def release_data(self, _=0):
        self.timer.stop()
        self.artists.clear()
        self._center_key = None
        self._densities.clear()
        self.curves.clear()
        self.sources.clear()

    def add_tab(self, contents, name):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(contents)
        self.tabs.addTab(scroll, name)

    def build_projection_tab(self):
        page = QWidget()
        box = QVBoxLayout(page)
        form = QFormLayout()
        self.spin = QComboBox()
        self.shift = QDoubleSpinBox()
        self.shift.setDecimals(5)
        self.shift.setRange(-100000, 100000)
        self.shift.setSuffix(' eV')
        self.shift.setKeyboardTracking(False)
        form.addRow('Spin display', self.spin)
        form.addRow('Energy shift', self.shift)
        self.spin.currentIndexChanged.connect(self.update_source)
        self.shift.valueChanged.connect(self.update_source)
        box.addLayout(form)
        box.addLayout(row(_button('Show POSCAR', self.show_poscar),
                          _button('Show total DOS', self.add_total)))
        self.projection = QGroupBox('Projected DOS')
        box.addWidget(self.projection)
        self.proj_box = QVBoxLayout(self.projection)
        self.elements = QComboBox()
        self.elements.activated.connect(self.choose_element)
        self.sites = QLineEdit()
        self.sites.setPlaceholderText('All, Fe, 1-4, 7')
        self.sites.setMaxLength(2000000)
        self.sites.setToolTip('POSCAR order, starting at 1. Combine elements, indices and inclusive ranges.')
        self.sites.textEdited.connect(lambda _: self.elements.setCurrentIndex(0))
        self.proj_box.addLayout(row(self.elements, _button('Use canvas selection', self.use_canvas)))
        self.proj_box.addWidget(self.sites)
        self.picker = None
        form = QFormLayout()
        self.by_site = combo([('combined','All selected sites'), ('element','By element'), ('atom','By atom')])
        self.by_orbital = combo([('component','Each component'), ('shell','By shell (s, p, d, f)'),
                                 ('combined','Combine checked orbitals')])
        form.addRow('Group sites', self.by_site)
        form.addRow('Orbitals', self.by_orbital)
        self.proj_box.addLayout(form)
        self.mean = QCheckBox('Average per atom in each group')
        self.proj_box.addWidget(self.mean)
        self.add = _button('Add projected curves', self.add_projections)
        self.proj_box.addWidget(self.add)
        box.addStretch()
        self.add_tab(page, 'Projections')

    def build_curve_tab(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.addWidget(_label('Tick to show. Double-click a name to edit it.'))
        self.items = QListWidget()
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.items.itemChanged.connect(self.edit_curve)
        self.items.currentRowChanged.connect(self.update_panel)
        box.addWidget(self.items, 1)
        self.panel = QSpinBox()
        self.panel.setRange(1, MAX_PANELS)
        self.panel.valueChanged.connect(self.assign_panel)
        box.addLayout(row('Panel', self.panel, _button('Color…', self.change_color),
                          _button('Locate atoms', self.locate_current)))
        box.addLayout(row(_button('Show all', lambda: self.visibility(True)),
                          _button('Hide all', lambda: self.visibility(False)),
                          _button('Remove', self.remove_curves)))
        self.details = _label()
        box.addWidget(self.details)
        self.add_tab(page, 'Curves')

    def source(self):
        i = self.source_box.currentIndex()
        return self.sources[i] if 0 <= i < len(self.sources) else None

    def choose_pair(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose VASP DOSCAR', str(self.directory),
                                              'VASP DOSCAR (DOSCAR* doscar*);;All files (*)')
        if path:
            self.open_pair(Path(path))

    def dragEnterEvent(self, event):
        if any(u.isLocalFile() and Path(u.toLocalFile()).name.upper() == 'DOSCAR'
               for u in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        dos = [p for p in paths if p.name.upper() == 'DOSCAR']
        pos = [p for p in paths if p.name.upper() == 'POSCAR']
        if len(dos) != 1 or len(pos) > 1:
            self.message.setText('Drop one DOSCAR / POSCAR pair at a time.')
            return
        event.acceptProposedAction()
        self.open_pair(dos[0], next(iter(pos), None))

    def open_pair(self, doscar, poscar=None):
        doscar = Path(doscar)
        if poscar is None:
            adjacent = doscar.with_name('POSCAR')
            if not adjacent.is_file():
                adjacent = doscar.with_name('poscar')
            if adjacent.is_file() and not self.manual.isChecked():
                poscar = adjacent
            else:
                poscar, _ = QFileDialog.getOpenFileName(self, 'Choose matching POSCAR',
                    str(doscar.parent), 'VASP POSCAR (POSCAR* poscar* *.vasp);;All files (*)')
                if not poscar:
                    return
        try:
            if len(self.curves) >= MAX_CURVES:
                raise ValueError('Remove a curve before opening another pair.')
            data = read_pair(self, doscar, poscar)
            if data is None:
                return
        except LoadCancelled:
            return
        except (OSError, ValueError, MemoryError, IndexError, RuntimeError, OverflowError) as exc:
            QMessageBox.warning(self, 'Cannot read DOS pair', str(exc))
            return
        self.add_source(data)

    def add_source(self, data):
        doscar = data.path
        self.directory = doscar.parent
        self.serial += 1
        src = Source(data, f'#{self.serial}')
        self.sources.append(src)
        self.source_box.addItem(f'{src.name}   {doscar.parent.name} / {doscar.name} + {data.poscar.name}')
        self.source_box.setCurrentIndex(len(self.sources)-1)
        self.add_total()
        self.tabs.setCurrentIndex(0)
        self.message.setText('Use the POSCAR from the same calculation. DOSCAR does not identify the elements or verify atom order.')

    def unload(self):
        src = self.source()
        if src is None:
            return
        self.curves = [c for c in self.curves if c.source is not src]
        self.sources.remove(src)
        self.source_box.removeItem(self.source_box.currentIndex())
        self.source_changed()
        self.fill_list()
        if not self.sources:
            self.plot.reset_limits()
        self.render()

    def source_changed(self, *_):
        src = self.source()
        self.plot.show_sigma_equivalent(src)
        self.tabs.setEnabled(src is not None)
        self.remove_source.setEnabled(src is not None and (self.link is None or src.data is not self.link.data))
        if self.picker is not None:
            self.proj_box.removeWidget(self.picker)
            self.picker.hide()
            self.picker.deleteLater()
            self.picker = None
        self.message.clear()
        if src is None:
            self.info.setText('Open a DOSCAR and its matching POSCAR. You can also drop the pair here.')
            self.source_box.setToolTip('')
            return
        data = src.data
        self.source_box.setToolTip(f'{data.path}\n{data.poscar}')
        self.info.setText(f'{len(data.frame.symbols)} atoms   ·   {len(data.energy)} energies   ·   '
                          f'Fermi energy {data.fermi:.6f} eV   ·   {data.note}')
        with QSignalBlocker(self.spin), QSignalBlocker(self.shift):
            self.spin.clear()
            for value, label in SPIN_MODES[len(data.channels)].items():
                self.spin.addItem(label, value)
            self.spin.setCurrentIndex(self.spin.findData(src.mode))
            self.shift.setValue(src.shift)
        self.elements.clear()
        self.elements.addItems(['Atoms…', 'All'] + list(dict.fromkeys(data.frame.symbols)))
        self.sites.setText('All')
        self.projection.setEnabled(data.layout is not None)
        if data.layout:
            self.picker = OrbitalPicker(data.layout.orbitals)
            self.proj_box.insertWidget(2, self.picker)

    def update_source(self, *_):
        src = self.source()
        if src:
            src.shift, src.mode = self.shift.value(), self.spin.currentData()
            self.schedule()

    def choose_element(self, index):
        if index:
            self.sites.setText(self.elements.currentText())

    def show_poscar(self):
        self.locate(self.source(), ())

    def use_canvas(self):
        try:
            data = self.source().data
            if self.link is not None and self.link.data is data:
                if self.owner.doc is not self.dos_document or self.owner.frame_index != self.link.frame_index or self.owner._active_vibration is not None:
                    raise ValueError('Return to the linked frame using Show POSCAR.')
                mapping = self.link.mapping(self.owner.frame)
                if mapping is None or not self.owner.selection:
                    raise ValueError('Select atoms on the matching linked structure.')
                picked = set(self.owner.selection)
                atoms = tuple(i for i, j in enumerate(mapping) if j in picked)
            else:
                atoms = canvas_sites(self.owner, data)
            self.elements.setCurrentIndex(0)
            self.sites.setText(index_summary(atoms))
            self.message.setText(f'Captured {len(atoms)} sites in POSCAR order. Later selections leave existing curves unchanged.')
        except ValueError as exc:
            self.message.setText(str(exc))

    def add_total(self):
        src = self.source()
        if src is None:
            return
        curve = next((c for c in self.curves if c.source is src and not c.atoms), None)
        if curve is None:
            if len(self.curves) >= MAX_CURVES:
                self.message.setText('Remove a curve before adding another.')
                return
            curve = total_curve(src)
            curve.color = TOTAL_COLOR if len(self.sources) == 1 else self.next_color()
            self.curves.append(curve)
        curve.visible = True
        self.fill_list(self.curves.index(curve))
        self.render()

    def next_color(self):
        used = [c.color for c in self.curves]
        return min(COLORS, key=used.count)

    def add_projections(self):
        src = self.source()
        if not src or not self.picker:
            return
        try:
            sites = resolve_sites(self.sites.text(), src.data.frame.symbols)
            keys = self.picker.keys()
            options = dict(by_site=self.by_site.currentData(), by_orbital=self.by_orbital.currentData(),
                           mean=self.mean.isChecked(), remaining=MAX_CURVES-len(self.curves))
            new = run_data_task(self, 'Building projected DOS curves',
                lambda: projection_curves(src, sites, keys, **options), cancellable=True)
        except LoadCancelled:
            return
        except (ValueError, MemoryError) as exc:
            self.message.setText(str(exc))
            return
        for curve in new:
            curve.color = self.next_color()
            self.curves.append(curve)
        self.fill_list(len(self.curves)-len(new))
        self.render()

    def fill_list(self, current=0):
        with QSignalBlocker(self.items):
            self.items.clear()
            for c in self.curves:
                item = QListWidgetItem(c.label)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEditable)
                item.setCheckState(Qt.CheckState.Checked if c.visible else Qt.CheckState.Unchecked)
                item.setToolTip(f'{c.source.name} · {c.source.data.path}\n'
                                + ('Sites ' + index_summary(c.atoms) + '\n' + ', '.join(map(orbital_hint, c.orbitals))
                                   if c.atoms else 'System total DOS'))
                swatch = QPixmap(16, 10)
                swatch.fill(QColor(c.color))
                item.setIcon(QIcon(swatch))
                self.items.addItem(item)
            self.items.setCurrentRow(min(current, len(self.curves)-1))
        self.update_panel(self.items.currentRow())
        self.tabs.setTabText(1, f'Curves ({len(self.curves)})')

    def edit_curve(self, item):
        c = self.curves[self.items.row(item)]
        c.label = item.text().strip() or c.label
        c.visible = item.checkState() == Qt.CheckState.Checked
        with QSignalBlocker(self.items):
            item.setText(c.label)
        self.schedule()

    def update_panel(self, index):
        self.panel.setEnabled(index >= 0)
        if index < 0:
            self.details.clear()
            return
        c = self.curves[index]
        with QSignalBlocker(self.panel):
            self.panel.setValue(c.panel)
        text = f'{c.source.name} · {c.source.data.path.parent.name}'
        if c.atoms:
            text += f'\n{len(c.atoms)} sites · ' + ', '.join(map(orbital_name, c.orbitals))
            text += ' · per atom' if c.mean else ' · sum'
        self.details.setText(text)

    def selected_curves(self):
        return [self.curves[self.items.row(i)] for i in self.items.selectedItems()]

    def assign_panel(self, value):
        for c in self.selected_curves():
            c.panel = value
        self.plot.arrangement.setCurrentIndex(0)
        self.schedule()

    def change_color(self):
        chosen = self.selected_curves()
        if not chosen:
            return
        color = QColorDialog.getColor(QColor(chosen[0].color), self, 'Curve color')
        if color.isValid():
            for c in chosen:
                c.color = color.name()
            self.fill_list(self.items.currentRow())
            self.schedule()

    def visibility(self, visible):
        for c in self.curves:
            c.visible = visible
        self.fill_list(self.items.currentRow())
        self.render()

    def remove_curves(self):
        chosen = set(self.selected_curves())
        self.curves = [c for c in self.curves if c not in chosen]
        self.fill_list(self.items.currentRow())
        self.render()

    def locate(self, src, atoms):
        if not src:
            return
        try:
            if self.link is not None and src.data is self.link.data:
                activate(self.owner, self.dos_document, self.link)
                mapping = self.link.mapping(self.owner.frame)
                if mapping is None:
                    raise ValueError('Geometry changed. Restore the linked frame to locate these atoms.')
                if atoms:
                    self.owner.select_named_fragment([mapping[i] for i in atoms])
            else:
                show_structure(self.owner, src.data, atoms)
            self.message.setText(f'{src.name} · ' + (f'{len(atoms)} selected atom(s).' if atoms else
                                'Select atoms on the canvas, then use “Use canvas selection”.'))
        except (ValueError, MemoryError, RuntimeError) as exc:
            self.message.setText(str(exc))

    def locate_current(self):
        i = self.items.currentRow()
        if i >= 0:
            c = self.curves[i]
            self.locate(c.source, c.atoms)

    def fit_legends(self):
        reflow_legends(self.figure, self.artists)

    def legend_hover(self, event):
        hint = ''
        for axis in self.figure.axes:
            legend = axis.get_legend()
            if legend is None or not legend.contains(event)[0]:
                continue
            for line, text in zip(legend.get_lines(), legend.get_texts()):
                curve = self.artists.get(text)
                if curve and (text.contains(event)[0] or line.contains(event)[0]):
                    hint = '\n'.join(orbital_hint(k) for k in curve.orbitals if k in F_NAMES)
                    break
            break
        if hint != self.canvas.toolTip():
            self.canvas.setToolTip(hint)

    def on_pick(self, event):
        c = self.artists.get(event.artist)
        mouse = event.mouseevent
        if (not c or c not in self.curves or not c.visible or self.toolbar.mode or mouse.button != 1
                or getattr(mouse, '_lele_dos_handled', False)):
            return
        mouse._lele_dos_handled = True
        self.items.setCurrentRow(self.curves.index(c))
        if c.atoms:
            self.locate(c.source, c.atoms)
        else:
            self.message.setText(f'{c.source.name} · Total DOS belongs to the entire system.')

    def schedule(self):
        self.timer.start(60)

    def render(self):
        self.timer.stop()
        self.artists = {}
        self.canvas.setToolTip('')
        try:
            opt = self.plot.options()
            self.plot.show_sigma_equivalent(self.source())
            groups = panel_groups(self.curves, opt.layout)
            self.artists = draw_dos(self.figure, groups, opt)
            self.plot.show_energy_limits(self.figure.axes[-1].get_xlim() if groups else None)
            self._update_centers()
            if not self.sources:
                self.figure.texts[0].set_text('Open DOSCAR + POSCAR')
            self.toolbar.update()
            self.canvas.draw_idle()
            self.save.setEnabled(bool(groups))
            self.csv.setEnabled(bool(groups))
            self.message.setText('Click a projected curve or its legend to select its atoms.' if groups else '')
        except (ValueError, MemoryError) as exc:
            self.save.setEnabled(False)
            self.csv.setEnabled(False)
            self.message.setText(str(exc))
            self.figure.clear()
            self.centers.clear()
            self.canvas.draw_idle()

    def _update_centers(self):
        from .dos_moments import describe_centers, shell_densities
        visible = tuple(c for c in self.curves if c.visible and c.atoms)
        key = (visible, tuple((c.source.mode, c.source.name) for c in visible))
        if key != self._center_key:
            self._densities = shell_densities(visible, 0., 'grid')
            self._center_key = key
        self.centers.setText(describe_centers(self._densities))

    def save_plot(self):
        if self.timer.isActive():
            self.render()
        if self.save.isEnabled():
            save_figure_dialog(self, self.figure, self.directory / 'DOS')

    def save_data(self):
        if self.timer.isActive():
            self.render()
        if not self.csv.isEnabled():
            return
        name, _ = QFileDialog.getSaveFileName(self, 'Export visible DOS curves',
                                               str(self.directory / 'DOS.csv'), 'CSV (*.csv)')
        if not name:
            return
        path = Path(name) if name.lower().endswith('.csv') else Path(name + '.csv')
        try:
            run_data_task(self, 'Exporting DOS data',
                          lambda: export_csv(path, self.curves), cancellable=True)
        except LoadCancelled:
            return
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Could not export DOS', str(exc))
