"""Spin-resolved state energies and ligand-field analysis of a single source at a time."""
import numpy as np
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .dialog_policy import QDialog
from .result_widgets import export_rows, figure, fill, table


class MultireferenceDialog(QDialog):
    def __init__(self, document, parent=None):
        super().__init__(parent)
        self.document = document
        self.setWindowTitle('ORCA multireference analysis — '+document.path.name)
        self.resize(1060, 810)
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        layout.addLayout(row)
        self.source = QComboBox()
        for record in document.multireference:
            label = record.source.name
            for key in ('Job', 'CASSCF calculation', 'Geometry index'):
                if key in record.setup:
                    label += f' · {key} {record.setup[key]}'
            self.source.addItem(label)
        self.view = QComboBox()
        for title, control in [('Source', self.source), ('View', self.view)]:
            row.addWidget(QLabel(title))
            row.addWidget(control, 1)
        self.level_label = QLabel('Level')
        self.level = QComboBox()
        row.addWidget(self.level_label)
        row.addWidget(self.level)
        self.level.currentIndexChanged.connect(self.redraw)
        self.note = QLabel()
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        self.note.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.note)
        self.fig, self.canvas = figure(layout)
        self.table = table(self, [])
        layout.addWidget(self.table, 1)
        export = QPushButton('Export displayed table to CSV…')
        export.clicked.connect(lambda: export_rows(self, document, '_multireference.csv', self.headers, self.rows))
        layout.addWidget(export)
        self.source.currentIndexChanged.connect(self.change_source)
        self.view.currentIndexChanged.connect(self.redraw)
        self.change_source()

    def change_source(self, *_):
        self.record = data = self.document.multireference[self.source.currentIndex()]
        with QSignalBlocker(self.view):
            self.view.clear()
            if any(key != 'Initial CI' for key in data.roots):
                self.view.addItem('State energies', 'states')
            if {'CASSCF','NEVPT2'} <= data.roots.keys():
                self.view.addItem('CASSCF → NEVPT2 by root', 'correction')
            for name, field in data.ligand_fields.items():
                if field.levels:
                    self.view.addItem(f'{name} · ligand-field levels', ('field', name))
                if field.levels and field.has_d_basis:
                    self.view.addItem(f'{name} · angular d orbital (3D)', ('angular', name))
                if field.matrix:
                    self.view.addItem(f'{name} · ligand-field matrix', ('matrix', name))
                if field.fitted_states:
                    self.view.addItem(f'{name} · ab initio and fitted states', ('fit', name))
                if field.parameters or field.rms_ev is not None:
                    self.view.addItem(f'{name} · fit parameters', ('parameters', name))
            if data.occupations or data.avas:
                self.view.addItem('Active-space occupations / AVAS', 'occupations')
            if data.iterations:
                self.view.addItem('CASSCF iterations', 'iterations')
            if 'Initial CI' in data.roots:
                self.view.addItem('Initial CI state check', 'initial')
            for name in data.spectra:
                self.view.addItem(name, ('spectrum', name))
            self.view.addItem('Calculation settings and status', 'settings')
        self.redraw()

    def redraw(self, *_):
        data = self.record
        self.fig.clear()
        view = self.view.currentData()
        note = [data.status]
        nel = data.setup.get('Active electrons')
        norb = data.setup.get('Active orbitals')
        if nel is not None and norb is not None:
            note.append(f'CAS({nel},{norb})')
        angular = isinstance(view, tuple) and view[0] == 'angular'
        self.level.setVisible(angular)
        self.level_label.setVisible(angular)
        if angular:
            note.append('Model d angular component in the reported axes. Radius is normalized for display.')
            count = len(data.ligand_fields[view[1]].levels)
            if self.level.count() != count:
                with QSignalBlocker(self.level):
                    self.level.clear()
                    self.level.addItems([str(i+1) for i in range(count)])
        self.canvas.setVisible(view != 'settings' and not (isinstance(view, tuple) and view[0]=='parameters'))
        if view in ('states', 'initial'):
            self.headers = ['Method','Block','Multiplicity','Root','E (Eh)','ΔE (eV)','Printed configuration (weight)']
            self.rows = [r for r in data.state_rows() if (r[0] == 'Initial CI') == (view == 'initial')]
            ax = self.fig.add_subplot()
            groups = sorted({(r[0], r[2]) for r in self.rows})
            colors = dict(zip(sorted({g[1] for g in groups}), ('#126889','#ae5935','#4f7553','#7c5894')))
            for j,(name,mult) in enumerate(groups):
                energies = [r[5] for r in self.rows if r[0]==name and r[2]==mult]
                ax.hlines(energies,j-.31,j+.31,color=colors.get(mult,'#596879'),linewidth=1.8)
            ax.set_xticks(range(len(groups)), [f'{n}\nM = {m}' for n,m in groups])
            ax.set_xlim(-.55, len(groups)-.45)
            ax.set_ylabel('Energy above lowest reported state of each method (eV)')
            for method in dict.fromkeys(r[0] for r in self.rows):
                ground = next(r for r in self.rows if r[0] == method)
                note.append(f'{method} lowest reported: M={ground[2]}, root {ground[3]}')
        elif view == 'correction':
            self.headers = ['Block','Multiplicity','Root','CASSCF (Eh)','NEVPT2 (Eh)','E(PT2) − E(CAS) (Eh)',
                            'Relative CASSCF (eV)','Relative NEVPT2 (eV)']
            states = data.state_rows()
            reference = {r[1:4]: r for r in states if r[0]=='CASSCF'}
            self.rows = [(*r[1:4], original[4], r[4], r[4]-original[4], original[5], r[5])
                         for r in states if r[0]=='NEVPT2' and (original := reference.get(r[1:4]))]
            ax = self.fig.add_subplot()
            for m in sorted({r[1] for r in self.rows}):
                values = [r for r in self.rows if r[1]==m]
                lines = ax.plot([0,1],np.asarray([[r[-2],r[-1]] for r in values]).T,
                                color='#196885' if m==1 else '#b65938',alpha=.7,marker='.')
                lines[0].set_label(f'M={m}')
            if self.rows:
                ax.legend()
            ax.set_xticks([0,1],['CASSCF','NEVPT2'])
            ax.set(xlim=(-.25,1.25),ylabel='Energy above each method’s lowest reported state (eV)')
            note.append('Lines join matching block, multiplicity and root indices.')
        elif view == 'occupations':
            origin = data.setup.get('Active MO range (ORCA)')
            first = int(origin.split('–')[0]) if origin else None
            self.headers = ['ORCA MO' if first is not None or data.avas else 'Active index',
                            'N(occ), state average', 'AVAS space', 'P eigenvalue', 'AVAS selected']
            values = {mo: (kind, p, selected) for mo,kind,p,selected in data.avas}
            occ = {(first or 0)+i: v for i,v in enumerate(data.occupations)}
            self.rows = [(mo, occ.get(mo), *values.get(mo,(None,None,None))) for mo in sorted(values.keys()|occ.keys())]
            ax = self.fig.add_subplot()
            if occ:
                ax.bar(list(occ), list(occ.values()), width=.62, color='#26778a', label='N(occ)')
            if values:
                ax.scatter(list(values), [row[1] for row in values.values()], color='#aa582f',label='AVAS P eigenvalue')
            ax.set_xlabel(self.headers[0])
            ax.set_ylabel('Occupation / projector eigenvalue')
            ax.legend()
        elif view == 'iterations':
            self.headers = ['Macroiteration', 'E(CAS) (Eh)', 'Gradient norm']
            self.rows = data.iterations
            ax = self.fig.add_subplot()
            rows = [r for r in self.rows if r[1] is not None]
            ax.plot([r[0] for r in rows],[r[1] for r in rows],'o-',color='#26778a')
            ax.set(xlabel='CASSCF macroiteration',ylabel='E(CAS) (Eh)')
        elif view == 'settings':
            self.headers = ['Quantity','Value']
            self.rows = [('Status',data.status),*data.setup.items(),*((k+' (Eh)',v) for k,v in data.averages.items())]
        elif isinstance(view, tuple):
            kind,name = view
            if kind == 'spectrum':
                self._spectrum(name)
            else:
                self._field(kind, data.ligand_fields[name])
        self.note.setText(' · '.join(note) + ('\n'+'\n'.join(data.notices) if data.notices else ''))
        fill(self.table, self.headers, self.rows)
        self.canvas.draw_idle()

    def _spectrum(self, name):
        absorption = name.endswith('absorption')
        intensity = 'Oscillator strength' if absorption else 'R (10⁻⁴⁰ cgs)'
        self.headers = ['Initial state', 'Final state', 'Energy (eV)', 'Wavenumber (cm⁻¹)', 'Wavelength (nm)', intensity]
        self.rows = self.record.spectra[name]
        ax = self.fig.add_subplot()
        x = [r[2] for r in self.rows]
        y = [r[5] for r in self.rows]
        ax.vlines(x, 0, y, color='#26778a', linewidth=1.8)
        ax.scatter(x,y,s=12,color='#26778a')
        ax.set(xlabel='Transition energy (eV)', ylabel=intensity)

    def _field(self, kind, field):
        if kind == 'angular':
            level = self.level.currentIndex()
            n, energy, _, coeff = field.levels[level]
            self.headers = ['Orbital basis','Signed coefficient','Squared coefficient']
            self.rows = [(b,c,c*c) for b,c in zip(field.basis,coeff)]
            theta,phi = np.meshgrid(np.linspace(0,np.pi,61),np.linspace(0,2*np.pi,101))
            x,y,z = np.sin(theta)*np.cos(phi), np.sin(theta)*np.sin(phi), np.cos(theta)
            amplitude = field.angular_amplitude(level,x,y,z)
            radius = np.abs(amplitude)/np.max(np.abs(amplitude))
            from matplotlib.colors import to_rgba
            from matplotlib.patches import Patch
            colors = np.where((amplitude>=0)[...,None],to_rgba('#246eae'),to_rgba('#d76a3a'))
            from .plot_layout import Panel3D
            ax = self.fig.add_subplot(axes_class=Panel3D)
            ax.plot_surface(radius*x,radius*y,radius*z,facecolors=colors,linewidth=0,antialiased=True)
            ax.set(xlim=(-1,1), ylim=(-1,1), zlim=(-1,1), xlabel='x',ylabel='y',zlabel='z',
                   xticks=[-1,0,1],yticks=[-1,0,1],zticks=[-1,0,1])
            ax.set_box_aspect((1,1,1))
            ax.set_title(f'Level {n} · {energy:.3f} eV · normalized angular amplitude |Y|')
            ax.legend(handles=[Patch(color='#246eae',label='Positive phase'), Patch(color='#d76a3a',label='Negative phase')],
                      loc='upper left',bbox_to_anchor=(1.,1.))
        elif kind == 'fit':
            self.headers = ['Printed fit block','AI root','AI (eV)','LF root','LF (eV)','Overlap S','AI − LF (eV)']
            self.rows = field.fitted_states
            ax = self.fig.add_subplot()
            for b in sorted({r[0] for r in self.rows}):
                rows = [r for r in self.rows if r[0]==b]
                ax.scatter([r[2] for r in rows],[r[6] for r in rows],label=f'Fit block {b}',s=26)
            ax.axhline(0,color='.5',linestyle=':',linewidth=1)
            ax.set(xlabel='Ab initio relative energy (eV)',ylabel='Ab initio − ligand-field energy (eV)')
            ax.legend()
        elif kind == 'parameters':
            self.headers = ['Quantity','Value']
            self.rows = list(field.parameters.items())
            if field.rms_ev is not None:
                self.rows.append(('Total fit RMS error (eV)', field.rms_ev))
        elif kind == 'matrix':
            self.headers = ['VLFT ('+field.matrix_unit+')', *field.basis]
            self.rows = [(label,*row) for label,row in zip(field.basis,field.matrix)]
            ax = self.fig.add_subplot()
            im = ax.imshow(field.matrix, cmap='viridis')
            ax.set_xticks(range(len(field.basis)),field.basis)
            ax.set_yticks(range(len(field.basis)),field.basis)
            self.fig.colorbar(im, ax=ax,label='VLFT ('+field.matrix_unit+')')
        else:
            self.headers = ['Level','ΔE (eV)','ΔE (cm⁻¹)', *('c('+b+')' for b in field.basis)]
            self.rows = [(n,e,cm,*coeff) for n,e,cm,coeff in field.levels]
            ax, hm = self.fig.subplots(1,2,gridspec_kw={'width_ratios':[1,2]})
            ax.hlines([r[1] for r in self.rows], 0, 1, color='#26778a', linewidth=1.9)
            ax.set(xticks=[], ylabel='Ligand-field splitting (eV)', title='One-electron levels')
            weights = np.square([r[3] for r in field.levels])
            im = hm.imshow(weights, vmin=0,vmax=1, cmap='Blues', aspect='auto',origin='lower')
            hm.set_xticks(range(len(field.basis)),field.basis)
            hm.set_yticks(range(len(field.levels)),[r[0] for r in field.levels])
            hm.set(ylabel='Level',title='Orbital composition')
            self.fig.colorbar(im,ax=hm,label='Squared coefficient |c|²')

