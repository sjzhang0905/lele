"""Nonmodal inspector linking sampled VASP eigenstates to the structure canvas."""
from dataclasses import replace
from pathlib import Path
import numpy as np
from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QSplitter, QTabWidget, QVBoxLayout, QWidget
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure

from . import band_controls
from .band_analysis import (atom_shares, band_weights, export_bands, main_sites, path_gap, reference)
from .band_plot import Style, draw_bands, nearest_states
from .band_workflow import activate
from .dialog_policy import QFileDialog, QMessageBox, QDialog
from .dos_curves import resolve_sites
from .figure_export import save_figure_dialog
from .operations import run_data_task
from .output_text import LoadCancelled
from .spectrum_widgets import Navigation, button, label, row


def compact(values, limit=5):
    return ', '.join(str(v) for v in values[:limit])+(' …' if len(values)>limit else '')


class BandDialog(QDialog):
    def __init__(self, owner, document, link):
        super().__init__(owner)
        self.owner, self.band_document, self.link = owner, document, link
        self.data = data = link.data
        self.state = self.ax = self.weights = self.style = None
        self.selected = self.hits = ()
        self._picked_sites = None
        self._render_key = self._weight_key = None
        self._reset = True
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.setWindowTitle(f'Band structure · {document.path.name} · VASP')
        self.resize(1180,720)
        base = QVBoxLayout(self)
        _, nk, nb = data.energies.shape
        spin = 'Spinor · charge only' if data.spinor else ' / '.join(data.spins)
        method = 'OUTCAR' if data.outcar is not None else 'manual'
        ef = f'EF  {data.fermi:.6f} eV  ({method})' if data.fermi is not None else 'No EF supplied'
        head = label(f'{document.path.name}    ·    Frame {link.frame_index+1}    ·    '
                     f'{nk} k points    ·    {nb} bands    ·    {spin}    ·    {ef}')
        head.setToolTip('\n'.join(str(p) for p in (data.poscar,data.kpoints,data.procar,data.outcar) if p))
        base.addWidget(head)
        body = QSplitter(Qt.Orientation.Horizontal)
        base.addWidget(body,1)
        body.setChildrenCollapsible(False)
        side = QWidget()
        left = QVBoxLayout(side)
        left.setContentsMargins(0,0,0,0)
        self.context = label()
        left.addWidget(self.context)
        self.weighting = QCheckBox('Thicken bands from selected atoms / orbitals')
        self.weighting.setChecked(True)
        self.weighting.toggled.connect(self.queue)
        left.addWidget(self.weighting)
        left.addLayout(row(button('Show structure',self.show_structure),
                           button('Clear atoms',lambda: self.select_sites(()))))
        self.tabs = QTabWidget()
        left.addWidget(self.tabs,1)
        band_controls.inspector(self)
        band_controls.projection(self)
        band_controls.settings(self)
        body.addWidget(side)

        self.figure = Figure(layout='constrained',facecolor='white')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.navigator = Navigation(self.canvas, self, coordinates=False)
        right = QWidget()
        plot = QVBoxLayout(right)
        plot.setContentsMargins(0,0,0,0)
        plot.addWidget(self.canvas,1)
        tools = row(self.navigator)
        tools.addStretch()
        tools.addWidget(button('Save figure…',self.save_plot))
        tools.addWidget(button('Export CSV…',self.csv))
        tools.addWidget(button('Close',self.close))
        plot.addLayout(tools)
        body.addWidget(right)
        body.setSizes([360,820])
        self.footer = label()
        base.addWidget(self.footer)
        self.canvas.mpl_connect('button_press_event',self.clicked)
        self.canvas.mpl_connect('draw_event',self.viewport)
        self.owner.selection_panel.contextChanged.connect(self.queue)
        self.finished.connect(self.release)
        self.channel_changed()
        self.render()

    def release(self):
        self.owner.selection_panel.contextChanged.disconnect(self.queue)
        self.timer.stop()

    def queue(self, *_):
        self.timer.start(60)

    def channel_changed(self):
        self.gap = path_gap(self.data,self.spin.currentData())
        valid = self.gap.v is not None
        self.vbutton.setEnabled(valid)
        self.cbutton.setEnabled(valid)
        self.zero.model().item(1).setEnabled(valid)
        if not self.zero.model().item(self.zero.currentIndex()).isEnabled():
            self.zero.setCurrentIndex(1 if valid else 2)
        self.clear_pick()
        self.reset_zero()

    def reset_zero(self):
        self.offset = reference(self.data,self.gap,self.zero.currentData())[0]
        self.range_preset(4)
        if self.hits:
            self.fill_choices(self.hits,self.nearby.currentIndex())

    def range_preset(self, half):
        e = self.data.energies
        if half is None or (self.zero.currentData()=='raw'
                            and self.data.fermi is None and self.gap.v is None):
            a,b = e.min()-self.offset,e.max()-self.offset
            pad = max(.05,.03*(b-a))
            lo,hi = a-pad,b+pad
        else:
            center = 0.
            if self.zero.currentData()=='raw':
                center = self.data.fermi if self.data.fermi is not None else self.gap.vbm
            lo,hi = center-half,center+half
        self.low.setValue(lo)
        self.high.setValue(hi)
        self._reset = True
        self.queue()

    def mapping(self):
        w = self.owner
        if (w.doc is not self.band_document or w.frame_index != self.link.frame_index
                or w._active_vibration is not None):
            self.context.setText('Canvas link paused · Show structure to return to the linked frame.')
            return None
        indices = self.link.mapping(w.frame)
        if indices is None:
            self.context.setText('Geometry changed · Restore the linked structure to select atoms.')
        return indices

    def show_structure(self):
        # A queued plot update can otherwise see the transient empty selection
        # while the linked document's controls and camera are being restored.
        with QSignalBlocker(self.timer):
            try:
                activate(self.owner, self.band_document, self.link)
            except ValueError as exc:
                self.context.setText(str(exc))
                return
            if self.state is not None:
                self.apply_state()
        self.queue()

    def select_sites(self, sites, *, from_band=False):
        indices = self.mapping()
        if indices is not None:
            self.owner._pause_selection_playback()
            if from_band:
                self._picked_sites = tuple(sorted(sites))
            else:
                self.clear_pick()
            self.owner.select_named_fragment([indices[i] for i in sites])
        self.queue()

    def pick_sites(self):
        try:
            self.select_sites(resolve_sites(self.sites.text(),self.data.frame.symbols))
        except ValueError as exc:
            QMessageBox.warning(self,'Atom selection',str(exc))

    def orbitals(self):
        keys = self.orb.keys()
        return None if len(keys)==len(self.data.orbitals) else keys

    def clear_pick(self):
        self._picked_sites = None
        self.hits = ()
        self.nearby.clear()
        self.ranking.clear()
        self.detail.clear()
        self.state = None
        self.main_button.setEnabled(False)
        self.queue()

    def format_state(self, state):
        s,k,b = state
        channel = self.data.spins[s]+'  ' if len(self.data.spins)>1 else ''
        return f'{channel}Band {b+1}  ·  k{k+1}  ·  {self.data.energies[state]-self.offset:+.6f} eV'

    def fill_choices(self, hits, index=0):
        self.hits = tuple(hits)
        with QSignalBlocker(self.nearby):
            self.nearby.clear()
            self.nearby.addItems([self.format_state(h) for h in self.hits])
            self.nearby.setCurrentIndex(index)

    def pick_choice(self, index):
        self.tabs.setCurrentIndex(0)
        self.state = self.hits[index]
        self.apply_state()

    def clicked(self, event):
        if (event.button != 1 or event.inaxes != self.ax or self.navigator.mode
                or self._reset or not self.ax):
            return
        hits = nearest_states(self.ax,self.data,self.offset,event.x,event.y,self.spin.currentData())
        if hits:
            self.fill_choices(hits)
            self.pick_choice(0)

    def inspect_edge(self, state):
        if state is None:
            return
        s,k,b = state
        energies = self.data.energies[s,k]
        neighbors = np.argsort(np.abs(energies-energies[b]),kind='stable')
        hits = [state]+[(s,k,int(i)) for i in neighbors if i!=b and abs(energies[i]-energies[b])<=.1]
        self.fill_choices(hits)
        self.pick_choice(0)

    def rank(self):
        if self.state is None:
            return ()
        s,k,b = self.state
        tol = self.tolerance.value()*.001 if self.group.isChecked() else 0.
        shares, ids = atom_shares(self.data,self.state,self.orbitals(),tol)
        main = main_sites(shares,self.coverage.value()/100)
        info = (f'{self.data.path.label(k)}   ·   '
                f'k = ({", ".join(f"{v:.4f}" for v in self.data.path.points[k])})\n'
                f'E = {self.data.energies[s,k,b]:.7f} eV    ·    occ. {self.data.occupations[s,k,b]:.4g}')
        if self.group.isChecked():
            info += '\nCombined bands  '+compact([i+1 for i in ids])
        self.detail.setText(info)
        lines = [' POSCAR  Element    Share  Main']
        rows = np.argsort(-shares,kind='stable')
        marks = set(main)
        for i in rows[:300]:
            lines.append(f'{i+1:7d}  {self.data.frame.symbols[i]:<5s}   {shares[i]:7.2%}   '
                         +('*' if i in marks else ''))
        if len(rows)>300:
            lines.append('Showing the top 300 sites')
        noun = 'atom' if len(main)==1 else 'atoms'
        lines.append(f'\n{len(main)} main {noun}   {sum(shares[i] for i in main):.2%}')
        self.ranking.setPlainText('\n'.join(lines) if main else 'No weight in the checked orbitals.')
        self.main_button.setEnabled(bool(main) and self.mapping() is not None)
        return main

    def apply_state(self, *_):
        main = self.rank()
        if self.state is not None:
            self.select_sites(main, from_band=True)
        self.queue()

    def selection(self):
        mapping = self.mapping()
        if mapping is not None:
            sites = set(self.owner.selection)
            self.selected = tuple(i for i,j in enumerate(mapping) if j in sites)
            if self._picked_sites is not None and self.selected != self._picked_sites:
                self.clear_pick()
            msg = 'Canvas  ·  '+(self.site_note() if self.selected else 'No atoms selected')
            self.context.setText(msg)
        # Retain the previous projections when the canvas switches to another document.
        keys = self.orbitals()
        ids = self.selected
        if not ids and keys:
            ids = tuple(range(len(self.data.frame.symbols)))
        if self._picked_sites is not None or not self.weighting.isChecked() or keys == ():
            ids = ()
        key = ids,keys
        if key != self._weight_key:
            self.weights = band_weights(self.data,ids,keys)
            self._weight_key = key
        return self.selected,key,mapping is not None,self._picked_sites

    def site_note(self):
        if len(self.selected)>5:
            return f'{len(self.selected)} atoms'
        return compact([f'{self.data.frame.symbols[i]}{i+1}' for i in self.selected])

    def viewport(self, _event):
        if self.ax is not None and self.weights is not None:
            low,high = self.ax.get_ylim()
            if low < self._drawn[0]-1.e-9 or high > self._drawn[1]+1.e-9:
                self._render_key = None
                self.queue()

    def render(self):
        self.timer.stop()
        style = Style(self.zero.currentData(), (self.low.value(), self.high.value()),
                      self.spin.currentData(),self.colored.isChecked(),self.edges.isChecked(),
                      self.ef_line.isChecked(),self.font_size.value(),self.stroke.value(),self.boost.value(),
                      legend=self.legend.isChecked(), sigma=self.sigma.value())
        if style.limits[1] <= style.limits[0]:
            self.footer.setText('Maximum energy must exceed the minimum.')
            self._render_key = None
            return False
        key = self.selection(),style,self.state
        if not self._reset and self._render_key == key:
            return True
        self._render_key = key
        self.rank()
        reset = self._reset or self.style is None or self.style.limits!=style.limits
        limits = style.limits if reset else self.ax.get_ylim()
        xrange = None if reset else self.ax.get_xlim()
        self.style = style
        self._reset = False
        note = ''
        if self.weights is not None:
            fields = self.orbitals()
            note = f'Projected weight   ·   {self.site_note() or "All atoms"}   ·   '
            note += compact(fields) if fields else 'All orbitals'
        self._drawn = limits
        self.ax = draw_bands(self.figure,self.data,self.gap,replace(style,limits=limits),
                             self.weights,note,self.state,ax=self.ax)
        if xrange:
            self.ax.set_xlim(*xrange)
        if reset:
            self.navigator.update()
        self.canvas.draw_idle()
        message = self.gap.label(self.data.path)
        if self.gap.v is not None:
            message += (f'    |    VBM  {self.gap.vbm-self.offset:+.5f} eV'
                        f'    |    CBM  {self.gap.cbm-self.offset:+.5f} eV')
            if self.data.fermi is not None and not self.gap.vbm<=self.data.fermi<=self.gap.cbm:
                message += '    ·    EF outside the path gap'
        if self.orbitals() == ():
            message += '    ·    Check orbitals to inspect weights'
        self.footer.setText(message)
        return True

    def save_plot(self):
        if self.render():
            save_figure_dialog(self,self.figure,'bands')

    def csv(self):
        name, _ = QFileDialog.getSaveFileName(self,'Save raw band samples',
            str(self.data.procar.with_name('bands.csv')),'CSV (*.csv)')
        if not name or not self.render():
            return
        path = Path(name)
        if not path.suffix:
            path = path.with_suffix('.csv')
        params = (self.data,self.offset,*self._weight_key,self.weights,self.style.spin)
        try:
            run_data_task(self,'Exporting bands',lambda: export_bands(path,*params),cancellable=True)
        except LoadCancelled:
            pass
        except (OSError,ValueError,RuntimeError) as exc:
            QMessageBox.warning(self,'Cannot save bands',str(exc))
