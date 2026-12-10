"""Modeless COHP analysis of one linked VASP structure."""
from pathlib import Path
import math

from PySide6.QtCore import Qt, QSignalBlocker, QTimer
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QFormLayout, QGroupBox, QScrollArea,
                                QSizePolicy, QSpinBox, QSplitter, QTabWidget, QVBoxLayout, QWidget)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from .cohp_controls import BondPicker, OrbitalPicker
from .cohp_curves import export_csv, make_curve, projection_text, terms
from .cohp_plot import PAGE_SIZE, Options, draw_cohp, individual_svgs
from .cohp_structure import MAX_LABELS
from .cohp_workflow import activate
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .figure_export import save_figure_dialog
from .operations import run_data_task
from .output_text import LoadCancelled
from .spectrum_widgets import Navigation, button, combo, label, row


def _number(low, high, value, digits=0):
    box = QDoubleSpinBox() if digits else QSpinBox()
    if digits:
        box.setDecimals(digits)
        box.setSingleStep(.1)
    box.setRange(low, high)
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


class CohpDialog(QDialog):
    def __init__(self, owner, document, link):
        super().__init__(owner)
        self.owner, self.cohp_document = owner, document
        self.link = link
        data = link.data
        self.ids = ()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.setWindowTitle(f'COHP · {document.path.name} · LOBSTER')
        self.resize(1200, 760)
        base = QVBoxLayout(self)
        spin = 'Spin sum ↑ + ↓' if data.spins == 2 else 'Single spin channel'
        count = sum(len(b.orbitals) for b in data.bonds)
        info = label(f'{document.path.name}   ·   Frame {link.frame_index+1}   ·   '
                     f'{spin}   ·   {len(data.energy)} energies   ·   '
                     f'EF = {data.fermi:.5f} eV   ·   {count} orbital pairs')
        info.setToolTip(f'{data.car}\n{data.listing}')
        base.addWidget(info)
        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        base.addWidget(body, 1)
        self.mode = combo([('separate', 'Individual bonds'), ('mean', 'Mean of selected bonds')])
        self.projection = combo([('total', 'Bond totals'), ('pairs', 'Orbital pairs')])
        side = QWidget()
        left = QVBoxLayout(side)
        left.setContentsMargins(0, 0, 0, 0)
        left.addLayout(row(self.mode, self.projection))
        self.tabs = QTabWidget()
        left.addWidget(self.tabs, 1)
        self.bonds = BondPicker(data)
        self.tabs.addTab(self.bonds, 'Bonds')
        self.orbitals = OrbitalPicker()
        self.tabs.addTab(self.orbitals, 'Orbitals')
        self._build_settings()
        body.addWidget(side)
        side.setMinimumWidth(325)

        panel = QWidget()
        view = QVBoxLayout(panel)
        view.setContentsMargins(4, 0, 0, 0)
        self.figure = Figure(figsize=(7.4, 5.9), layout='constrained', facecolor='white')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.canvas)
        self.toolbar = Navigation(self.canvas, self)
        self.page = _number(1, 1, 1)
        self.page.setPrefix('Page ')
        self.page.valueChanged.connect(self.schedule)
        view.addLayout(row(self.toolbar, self.page))
        view.addWidget(self.scroll, 1)
        body.addWidget(panel)
        body.setStretchFactor(1, 1)
        body.setSizes([410, 772])

        self.summary = label()
        self.summary.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.canvas_note = label()
        self.save = button('Save plot…', self.save_plot, 'Export the page shown in this window.')
        self.svgs = button('Individual SVGs…', self.save_each, 'One portrait SVG per selected bond.')
        self.csv = button('Export CSV…', self.save_data, 'Full unsmoothed curves for the selected bonds or mean.')
        base.addLayout(row(self.summary, self.save, self.svgs, self.csv))
        base.addWidget(self.canvas_note)

        self.bonds.changed.connect(self.sync_selection)
        self.bonds.locate.connect(self.locate)
        self.bonds.use_canvas.connect(self.from_canvas)
        self.orbitals.changed.connect(self._choose_pairs)
        self.mode.currentIndexChanged.connect(self.schedule)
        self.projection.currentIndexChanged.connect(self._choose_projection)
        self.finished.connect(self._release)
        self.bonds.select(link.selected)
        self.sync_selection()
        self.render()

    def _build_settings(self):
        body = QWidget()
        settings = QVBoxLayout(body)
        graph = QGroupBox('Curves')
        f = QFormLayout(graph)
        low, high = self.link.data.energy[[0, -1]]
        self.lo = _number(-1.e6, 1.e6, low, 6)
        self.hi = _number(-1.e6, 1.e6, high, 6)
        self.sigma = _number(0., 30., .5, 2)
        self.sigma.setToolTip('Gaussian width in sample steps. Set to zero for the raw curves.')
        self.font_box = _number(8, 24, 10)
        self.stroke_box = _number(.4, 6., 1.45, 2)
        self.integrated = QCheckBox('−ICOHP on upper axis')
        self.integrated.setChecked(True)
        self.integrated.toggled.connect(self.schedule)
        for title, widget in [('E − EF min (eV)', self.lo), ('E − EF max (eV)', self.hi),
                              ('Smoothing σ (points)', self.sigma), ('Font size', self.font_box),
                              ('Line width', self.stroke_box)]:
            f.addRow(title, widget)
            widget.valueChanged.connect(self.schedule)
        f.addRow(self.integrated)
        f.addRow(button('Full energy range', lambda: (self.lo.setValue(low), self.hi.setValue(high))))
        settings.addWidget(graph)

        group = QGroupBox('Main canvas · −ICOHP(EF) in eV')
        f = QFormLayout(group)
        self.labels = combo([('all', 'All bonds'), ('selected', 'Selected bonds'), ('off', 'Hide')])
        can_show_all = len(self.link.data.bonds) <= MAX_LABELS
        self.labels.model().item(0).setEnabled(can_show_all)
        self.labels.setCurrentIndex(self.labels.findData(self.link.label_mode))
        self.precision = _number(0, 5, self.link.decimals)
        self.label_size = _number(9, 32, self.link.font)
        f.addRow('Show totals for', self.labels)
        f.addRow('Decimal places', self.precision)
        f.addRow('Font size', self.label_size)
        f.addRow(label(f'Up to {MAX_LABELS} labels. Canvas values always use bond totals from ICOHPLIST.'))
        self.labels.currentIndexChanged.connect(self._canvas_settings)
        self.precision.valueChanged.connect(self._canvas_settings)
        self.label_size.valueChanged.connect(self._canvas_settings)
        settings.addWidget(group)
        settings.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        self.tabs.addTab(scroll, 'Plot and labels')

    def _release(self, _=0):
        self.timer.stop()
        self.link = None

    def _canvas_settings(self):
        link = self.link
        link.label_mode = self.labels.currentData()
        link.decimals, link.font = self.precision.value(), self.label_size.value()
        self.refresh_labels()

    def update_canvas_note(self):
        link = self.link
        doc = self.cohp_document
        if link is None:
            return
        if link.frame_index >= len(doc.frames) or link.mapping(doc.frames[link.frame_index]) is None:
            note = 'Structure changed. Canvas labels are hidden until the original frame is restored.'
        elif link.label_mode == 'selected' and len(link.selected) > MAX_LABELS:
            note = f'Choose at most {MAX_LABELS} bonds to display labels on the canvas.'
        else:
            note = (f'{link.data.car.name}  +  {link.data.listing.name}   ·   '
                    'Canvas labels and the bond table always show −ICOHP(EF) for the whole bond.')
        self.canvas_note.setText(note)

    def refresh_labels(self):
        if self.owner.doc is self.cohp_document and self.owner.frame_index == self.link.frame_index:
            self.owner.refresh_scene()
        self.update_canvas_note()

    def sync_selection(self):
        if self.link is None:
            return
        self.ids = self.bonds.indices()
        changed = self.link.selected != self.ids
        self.link.selected = self.ids
        self.bonds.locate_button.setEnabled(len(self.ids) == 1)
        self.orbitals.set_bonds([self.link.data.bonds[i] for i in self.ids])
        has_pairs = bool(self.orbitals.keys)
        self.tabs.setTabEnabled(1, has_pairs)
        self.projection.model().item(1).setEnabled(has_pairs)
        if not has_pairs:
            self.projection.setCurrentIndex(0)
        self.page.setValue(1)
        if changed and self.link.label_mode == 'selected':
            self.refresh_labels()
        self.schedule()

    def _choose_projection(self, index):
        if index:
            self.tabs.setCurrentIndex(1)
            if not self.orbitals.pairs() and self.orbitals.keys:
                self.orbitals.search.clear()
                self.orbitals.items.setCurrentRow(0)
        self.schedule()

    def _choose_pairs(self):
        if self.orbitals.pairs():
            self.projection.setCurrentIndex(1)
        self.schedule()

    def locate(self, index):
        from .boundary_selection import select_bond_images
        try:
            activate(self.owner, self.cohp_document, self.link)
            mapping = self.link.mapping(self.owner.frame)
            if mapping is None:
                raise ValueError('The geometry or atom numbering has changed.')
            b = self.link.data.bonds[index]
            i, j = (mapping[a.index] for a in b.atoms)
            select_bond_images(self.owner, i, j, b.shift)
        except ValueError as error:
            self.canvas_note.setText(str(error))

    def from_canvas(self):
        from .boundary_selection import selected_images
        from .cohp_structure import matching_bonds
        w = self.owner
        if (w.doc is not self.cohp_document or self.link.frame_index != w.frame_index
                or w._active_vibration is not None or not w.selection):
            self.canvas_note.setText('Select atoms on the associated structure and frame first.')
            return
        images = selected_images(w)
        exact = images if len(images) == 2 and w._selected_atom_images is not None else None
        ids = matching_bonds(self.link, w.frame, set(w.selection), exact)
        if ids:
            self.bonds.select(ids)
        else:
            self.canvas_note.setText('No computed bond matches this selection and geometry.')

    def schedule(self, *_):
        self.timer.start(70)

    def options(self):
        return Options(self.sigma.value(), (self.lo.value(), self.hi.value()),
                       self.integrated.isChecked(), self.font_box.value(), self.stroke_box.value())

    @property
    def pairs(self):
        return self.orbitals.pairs() if self.projection.currentIndex() else None

    @property
    def mean(self):
        return self.mode.currentData() == 'mean'

    def render(self):
        self.timer.stop()
        if self.link is None:
            return
        self.update_canvas_note()
        ids, data, pairs = self.ids, self.link.data, self.pairs
        pages = 1 if self.mean else max(1, math.ceil(len(ids)/PAGE_SIZE))
        with QSignalBlocker(self.page):
            self.page.setMaximum(pages)
            self.page.setSuffix(f' / {pages}')
            self.page.setVisible(pages > 1)
        first = (self.page.value()-1) * PAGE_SIZE
        options = self.options()
        ok = False
        try:
            if not ids or pairs == ():
                raise ValueError('Select bonds to plot' if not ids else 'Select orbital pairs or switch to Bond totals')
            if self.mean:
                curves = [make_curve(data, ids, pairs, mean=True)]
                ef = curves[0].ef
            else:
                curves = [make_curve(data, (i,), pairs) for i in ids[first:first+PAGE_SIZE]]
                ef = math.fsum(t.ef for i in ids for t in terms(data.bonds[i], pairs)) / len(ids)
            self.canvas.setMinimumWidth(24 * options.font * len(curves))
            self.canvas.setMinimumHeight(42 * options.font)
            draw_cohp(self.figure, data.energy, curves, options)
            average = 'Mean ' if len(ids) > 1 else ''
            self.summary.setText(f'{len(ids)} of {len(data.bonds)} selected   ·   {projection_text(pairs)}'
                                 f'   ·   {average}−ICOHP(EF)  {ef:.5f} eV')
            ok = True
        except (ValueError, MemoryError) as error:
            self.canvas.setMinimumWidth(220)
            draw_cohp(self.figure, data.energy, [], options, empty=str(error))
            self.summary.setText(str(error))
        self.save.setEnabled(ok)
        self.svgs.setEnabled(ok and not self.mean)
        self.csv.setEnabled(ok)
        self.toolbar.update()
        self.canvas.draw_idle()

    def save_plot(self):
        if self.timer.isActive():
            self.render()
        if self.save.isEnabled():
            stem = 'COHP_mean' if self.mean else f'COHP_page_{self.page.value()}'
            # Preserve zoom limits while sizing each exported panel like the portrait SVGs.
            options = self.options()
            count = len(self.figure.axes) // (2 if options.integrated else 1)
            first = (self.page.value()-1) * PAGE_SIZE
            data = self.link.data
            groups = [self.ids] if self.mean else [(i,) for i in self.ids[first:first+count]]
            plots = [make_curve(data, g, self.pairs, mean=self.mean) for g in groups]
            fig = Figure(figsize=(5*count, 10), layout='constrained', facecolor='white')
            draw_cohp(fig, data.energy, plots, options)
            for source, target in zip(self.figure.axes, fig.axes):
                target.set_xlim(source.get_xlim())
                target.set_ylim(source.get_ylim())
            save_figure_dialog(self, fig, data.car.parent / stem)

    def save_each(self):
        if self.timer.isActive():
            self.render()
        if not self.svgs.isEnabled():
            return
        folder = QFileDialog.getExistingDirectory(self, 'Save individual SVGs', str(self.link.data.car.parent))
        if folder:
            args = (folder, self.link.data, self.ids, self.pairs, self.options())
            self._export(lambda: individual_svgs(*args))

    def save_data(self):
        if self.timer.isActive():
            self.render()
        if not self.csv.isEnabled():
            return
        filename, _ = QFileDialog.getSaveFileName(self, 'Export unsmoothed COHP curves',
                            str(self.link.data.car.parent / 'COHP.csv'), 'CSV (*.csv)')
        if filename:
            path = Path(filename if filename.lower().endswith('.csv') else filename + '.csv')
            args, mean = (path, self.link.data, self.ids, self.pairs), self.mean
            self._export(lambda: export_csv(*args, mean=mean))

    def _export(self, task):
        try:
            run_data_task(self, 'Exporting COHP', task, cancellable=True)
        except LoadCancelled:
            return
        except (OSError, RuntimeError, MemoryError, ValueError) as error:
            QMessageBox.warning(self, 'Could not export COHP', str(error))
