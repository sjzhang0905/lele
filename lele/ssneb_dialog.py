"""Variable-cell SSNEB energy, lattice and convergence plots linked to the main canvas."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .dialog_policy import QDialog
from .result_widgets import export_rows, figure, fill, selected_row, table


class SolidBandDialog(QDialog):
    def __init__(self, document, window, *, energy="TOTEN"):
        super().__init__(window)
        self.document, self.window = document, window
        self.band = document.ssneb
        self.setWindowTitle('Solid-state NEB — '+document.path.name)
        self.resize(1130, 870)
        layout = QVBoxLayout(self)
        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.step = QComboBox()
        for step in self.band.steps:
            self.step.addItem(str(step), step)
        self.step.setCurrentIndex(self.step.findData(document.frames[0].info['ssneb_step']))
        self.energy = QComboBox()
        self.energy.addItems(['TOTEN','E0'])
        self.energy.setCurrentText(energy)
        self.axis = QComboBox()
        self.axis.addItems(['Image number','Cumulative NEBCELL distance'])
        self.view = QComboBox()
        self.view.addItems(['Energy and volume','Lattice lengths and angles','Perpendicular force history','Unit-cell overlay (3D)'])
        for title, control in [('Ionic step',self.step), ('Energy',self.energy), ('Axis',self.axis), ('View',self.view)]:
            controls.addWidget(QLabel(title))
            controls.addWidget(control)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.note)
        self.fig,self.canvas = figure(layout)
        self.canvas.mpl_connect('pick_event', self.picked)
        self.table = table(self, [])
        layout.addWidget(self.table,1)
        self.table.cellDoubleClicked.connect(lambda *_: self.open_selection())
        row = QHBoxLayout()
        layout.addLayout(row)
        btn = QPushButton('Show selected image on main canvas')
        btn.clicked.connect(self.open_selection)
        row.addWidget(btn)
        self.overlay_label = QLabel('Compare with image')
        self.overlay = QComboBox()
        for number in self.band.numbers:
            self.overlay.addItem(str(number),number)
        self.overlay.setCurrentIndex(self.overlay.count()-1)
        row.addWidget(self.overlay_label)
        row.addWidget(self.overlay)
        self.overlay.currentIndexChanged.connect(self.redraw)
        self.csv = QPushButton('Export this step to CSV…')
        self.csv.clicked.connect(lambda: export_rows(self,document,f'_ssneb_step{self.step.currentData()}.csv',self.headers,self.rows))
        row.addWidget(self.csv)
        row.addStretch()
        for combo in (self.step,self.view,self.axis,self.energy):
            combo.currentIndexChanged.connect(self.redraw)
        self.redraw()

    def redraw(self, *_):
        step = self.step.currentData()
        band = self.band
        self.data = data = band.path_data(step, self.energy.currentText())
        n = np.asarray(data['numbers'])
        dist_ok = np.isfinite(data['distance']).all()
        self.axis.model().item(1).setEnabled(bool(dist_ok))
        if self.axis.currentIndex() and not dist_ok:
            self.axis.setCurrentIndex(0)
            return
        x = data['distance'] if self.axis.currentIndex() else n
        self.fig.clear()
        mode = self.view.currentIndex()
        self.axis.setEnabled(mode in (0,1))
        self.overlay_label.setVisible(mode == 3)
        self.overlay.setVisible(mode == 3)
        self.artists = {}
        notice = list(band.notices)
        if data['barriers'] is not None:
            f,r = data['barriers']
            notice.append(f'Sampled forward / reverse barriers ({data["label"]}): {f:.5f} / {r:.5f} eV.')
        if not np.isfinite(data['energy']).all():
            notice.append('Some images lack the selected energy convention.')
        self.note.setText(' '.join(notice))
        if mode == 3:
            self._cell_overlay(step, self.overlay.currentData())
        elif mode == 2:
            ax = self.fig.add_subplot()
            for image in (i for i in n if 1 <= i <= band.images):
                values = [band.at(image,s).info.get('ssneb_perp_force',np.nan) for s in band.steps]
                if np.isfinite(values).any():
                    line, = ax.plot(band.steps,values,label=f'Image {image}',picker=5)
                    self.artists[line] = ('history',int(image))
            ax.axvline(step,color='0.45',linestyle=':',linewidth=1)
            if self.artists:
                ax.legend(ncol=min(4,len(self.artists)))
            else:
                ax.text(.5,.5,'No printed NEBCELL perpendicular force',ha='center',transform=ax.transAxes)
            ax.set(xlabel='Printed ionic step',ylabel='NEBCELL perpendicular force (VTST units)')
        else:
            upper,lower = self.fig.subplots(2,1,sharex=True)
            segments = np.split(np.arange(len(n)), np.flatnonzero(np.diff(n)!=1)+1)
            def draw(ax, values, label, color):
                for i,ids in enumerate(segments):
                    line, = ax.plot(x[ids],values[ids],'o-',markersize=4,linewidth=1.5,color=color,
                                    label=label if i==0 else '_nolegend_',picker=5)
                    self.artists[line] = ('images',n[ids])
            if mode == 0:
                draw(upper,data['relative'],None,'#196885')
                draw(lower,data['volume'],None,'#ad5938')
                upper.set_ylabel(f'ΔE from image {n[0]} (eV)')
                upper.set_title(data['label']+' · sampled images')
                lower.set_ylabel('Cell volume (Å³)')
            else:
                for j,color in enumerate(('#196885','#b95632','#557c51')):
                    draw(upper,data['cell'][:,j],('a','b','c')[j],color)
                    draw(lower,data['cell'][:,j+3],('α','β','γ')[j],color)
                upper.set_ylabel('Cell lengths (Å)')
                lower.set_ylabel('Cell angles (°)')
                for ax in (upper,lower):
                    ax.legend(ncol=3)
            for ax in (upper,lower):
                ax.grid(axis='y',alpha=.16)
            lower.set_xlabel(self.axis.currentText() + (' (as printed)' if self.axis.currentIndex() else ''))
            if not self.axis.currentIndex() and band.images < 40:
                lower.set_xticks(range(band.images+2))
                if band.missing:
                    for missing in band.missing:
                        lower.axvline(missing,color='0.7',linestyle=':',linewidth=1)
        self.headers = ['Image','Band step','Source ionic step','Source','Energy convention','Energy (eV)',
                        f'ΔE from image {n[0]} (eV)','NEBCELL distance','V (Å³)',
                        'a (Å)','b (Å)','c (Å)','α (°)','β (°)','γ (°)','NEBCELL perp. force']
        self.rows = []
        for j,image in enumerate(n):
            frame = data['frames'][j]
            row = [int(image),step,frame.info.get('vasp_ionic_step'),band.files[image],
                   data['label'],data['energy'][j],data['relative'][j],data['distance'][j],
                   data['volume'][j],*data['cell'][j],data['force'][j]]
            self.rows.append([None if isinstance(v,float) and not np.isfinite(v) else v for v in row])
        fill(self.table,self.headers,self.rows)
        if mode == 3:
            target = self.overlay.currentData()
            row = next(i for i in range(self.table.rowCount()) if int(self.table.item(i,0).text()) == target)
            self.table.selectRow(row)
        else:
            self.table.selectRow(0)
        self.canvas.draw_idle()

    def _cell_overlay(self, step, number):
        from ase.data import atomic_numbers
        from ase.data.colors import jmol_colors
        from .core import unit_cell_edges
        from .plot_layout import Panel3D
        ax = self.fig.add_subplot(axes_class=Panel3D)
        first = self.band.numbers[0]
        selected = self.band.at(number,step)
        corners = []
        outlines = [(number,'#1e6980','-')]
        if first != number:
            outlines.insert(0,(first,'#69767e','--'))
        for n,color,style in outlines:
            frame = self.band.at(n,step)
            for i,(p,q) in enumerate(unit_cell_edges(frame.cell, frame.pbc)):
                ax.plot(*np.stack((p,q)).T, color=color,linestyle=style,linewidth=1.15,
                        label=f'Image {n} cell' if i==0 else '_nolegend_')
                corners.extend((p,q))
        fractional = np.linalg.solve(selected.cell.T,selected.positions.T).T
        positions = (fractional % 1.) @ selected.cell
        symbols = np.asarray(selected.symbols)
        for symbol in dict.fromkeys(selected.symbols):
            ax.scatter(*positions[symbols==symbol].T, color=jmol_colors[atomic_numbers[symbol]],
                       edgecolors='#56636b',linewidths=.35,s=24,label=symbol)
        spans = np.ptp(corners,axis=0)
        ax.set_box_aspect(np.maximum(spans,1e-5))
        ax.set(xlabel='x (Å)',ylabel='y (Å)',zlabel='z (Å)',
               title=f'Cell at a common origin · sites in image {number}')
        ax.legend(loc='upper left',bbox_to_anchor=(1.,1.))

    def picked(self, event):
        target = self.artists.get(event.artist)
        if target is None or not len(event.ind):
            return
        kind, indices = target
        idx = int(event.ind[0])
        if kind == 'history':
            self.step.setCurrentIndex(idx)
            self.open_image(indices)
        else:
            self.open_image(int(indices[idx]))

    def open_selection(self):
        row = selected_row(self.table)
        if row is not None:
            self.open_image(self.rows[row][0])

    def open_image(self, number):
        step = self.step.currentData()
        window = self.window
        doc = next((d for d in window.documents if d.ssneb is self.band and not d.modified and d.frames
                    and d.frames[0].info.get('ssneb_step') == step), None)
        if doc is None:
            doc = self.band.document(step)
            window._attach_loaded_document(doc)
        window._jump_to_result_frame(doc,self.band.numbers.index(number))
        return doc

