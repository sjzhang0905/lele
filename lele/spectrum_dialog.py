"""IR, Raman and UV-Vis plots with raw-line and broadened-curve exports."""
from pathlib import Path
import csv
from .operations import run_data_task,gui_operation,ui_checkpoint,ui_operation
from .output_text import progress_items
from PySide6.QtWidgets import QVBoxLayout, QGridLayout, QComboBox, QDoubleSpinBox, QLabel, QPushButton, QTableWidget, QTableWidgetItem, QAbstractItemView
from .dialog_policy import QDialog, QFileDialog, QMessageBox


class SpectrumDialog(QDialog):
    def __init__(self,document,kind='IR',parent=None, *, initial_calculation=0):
        super().__init__(parent);self.document=document;self.setWindowTitle('Simulated spectra — '+document.path.name);self.resize(1000,800)
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from .figure_export import FigureExportToolbar as NavigationToolbar2QT
        layout=QVBoxLayout(self);grid=QGridLayout();layout.addLayout(grid)
        self.kind=QComboBox();self.kind.addItems(['IR','Raman','UV-Vis']);self.kind.setCurrentText(kind)
        self.calculation=QComboBox();self.shape=QComboBox();self.shape.addItems(['Gaussian','Lorentzian'])
        self.fwhm=QDoubleSpinBox();self.fwhm.setRange(.001,4000);self.fwhm.setDecimals(3)
        self.scale=QDoubleSpinBox();self.scale.setRange(.1,2);self.scale.setValue(1);self.scale.setDecimals(4)
        self.laser=QDoubleSpinBox();self.laser.setRange(100,2000);self.laser.setValue(532);self.laser.setSuffix(' nm')
        self.temperature=QDoubleSpinBox();self.temperature.setRange(1,2000);self.temperature.setValue(298.15);self.temperature.setSuffix(' K')
        self.fwhm.setPrefix('FWHM ');self.scale.setPrefix('Frequency scale ')
        self.laser.setPrefix('Laser ');self.temperature.setPrefix('T ')
        self.scale.setToolTip('Multiply printed frequencies by this factor; printed intensities are retained.')
        self.laser.setToolTip('Incident laser wavelength for relative Stokes Raman weights.')
        self.axis=QComboBox();self.axis.addItems(['Wavelength (nm)','Energy (eV)'])
        for j,w in enumerate((self.kind,self.calculation,self.shape,self.fwhm)):grid.addWidget(w,0,j)
        for j,w in enumerate((self.scale,self.laser,self.temperature,self.axis)):grid.addWidget(w,1,j)
        self.note=QLabel();self.note.setWordWrap(True);layout.addWidget(self.note)
        from .curve_style import CurveControls
        self.curve_style = CurveControls(layout, self.redraw, 1.3)
        self.figure=Figure(figsize=(8,4),tight_layout=True);self.canvas=FigureCanvasQTAgg(self.figure)
        self.canvas.get_default_filename=lambda:str(document.path.with_name(document.path.stem+'_spectrum.png'))
        layout.addWidget(NavigationToolbar2QT(self.canvas,self));layout.addWidget(self.canvas,2)
        self.table=QTableWidget();self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);layout.addWidget(self.table,1)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        from .state_field_panel import StateFieldPanel
        from PySide6.QtWidgets import QHBoxLayout
        self.spatial = StateFieldPanel(document,self)
        layout.addWidget(self.spatial)
        controls = QHBoxLayout()
        self.details_button = QPushButton("Transition details…")
        self.details_button.clicked.connect(self.open_details)
        controls.addWidget(self.details_button)
        self.save_curve=QPushButton('Save spectrum CSV…');self.save_curve.clicked.connect(self.export_curve);controls.addWidget(self.save_curve,1)
        layout.addLayout(controls)
        self.canvas.mpl_connect('button_press_event',self.pick_state)
        self.table.currentCellChanged.connect(self.select_state)
        self._link_key = None
        self.save_curve.setToolTip('Export the broadened curve. For raw transitions use Analysis → Excited-state transitions.')
        self.kind.currentTextChanged.connect(self._set_kind)
        for widget in (self.calculation,self.shape,self.axis):widget.currentIndexChanged.connect(self.redraw)
        for widget in (self.fwhm,self.scale,self.laser,self.temperature):widget.valueChanged.connect(self.redraw)
        self._set_kind(index=initial_calculation)

    def _set_kind(self,*_,index=None):
        if index is None:
            from .workspace_commands import first_spectrum
            _, index = first_spectrum(self.document, self.kind.currentText())
        from PySide6.QtCore import QSignalBlocker
        uv=self.kind.currentText()=='UV-Vis'
        with QSignalBlocker(self.calculation):
            self.calculation.clear();count=len(self.document.electronic_spectra if uv else self.document.vibrations)
            self.calculation.addItems([f'Calculation {i+1}'+(' · '+self.document.electronic_spectra[i].label
                if uv and self.document.electronic_spectra[i].label else '') for i in range(count)])
            if 0 < index < count:
                self.calculation.setCurrentIndex(index)
        with QSignalBlocker(self.fwhm):self.fwhm.setValue(.3 if uv else 15.);self.fwhm.setSuffix(' eV' if uv else ' cm⁻¹')
        self.scale.setEnabled(not uv);self.laser.setEnabled(self.kind.currentText()=='Raman');self.temperature.setEnabled(self.laser.isEnabled())
        self.axis.setEnabled(uv);self.redraw()

    @gui_operation('Preparing spectrum')
    def redraw(self,*_):
        if not hasattr(self,'canvas'):return
        import numpy as np
        from .spectra import simulated_spectrum,vibrational_lines
        from .gaussian_properties import AU_TO_DEBYE,transition_state_label,contribution_text
        kind=self.kind.currentText();calc=self.calculation.currentIndex();self.figure.clear();ax=self.figure.add_subplot(111)
        old = self._link_key
        self._axis = ax
        self._marker = None
        self._plot_states = []
        self._link_key = None
        self.spatial.setVisible(kind=='UV-Vis')
        self.details_button.setVisible(kind=='UV-Vis')
        self.details_button.setEnabled(False)
        self.table.setRowCount(0)
        self.spatial.activate(-1,-1)
        self._curve=None
        try:
            if calc<0:raise ValueError('This file has no corresponding calculations')
            options=dict(fwhm=self.fwhm.value(),shape=self.shape.currentText(),scale=self.scale.value(),
                laser_nm=self.laser.value(),temperature=self.temperature.value(),wavelength=self.axis.currentIndex()==0)
            x,y,label=run_data_task(self,'Calculating spectrum',lambda:simulated_spectrum(self.document,kind,calc,**options))
            self._curve=(x,y,label);self.curve_style.plot(ax, x, y);ax.set_xlabel(label);ax.set_ylabel('Relative intensity')
            if kind=='UV-Vis':
                columns=['State','Energy (eV)','Wavelength (nm)','Oscillator strength f','μx (au)','μy (au)','μz (au)','Dip. strength (au²)','|μ| (D)','Major transitions (printed coefficients)'];rows=[]
                for t in self.document.electronic_spectra[calc].transitions:
                    mu=t.electric_dipole_au
                    rows.append([f'{t.number} {transition_state_label(t.state)}',t.energy_ev,t.wavelength_nm,t.oscillator_strength,*(['']*3 if mu is None else mu),
                                 t.dipole_strength_au2,'' if mu is None else np.linalg.norm(mu)*AU_TO_DEBYE,contribution_text(t)])
                self.note.setText('Energy-domain broadening; absorption evaluated at E = hc/λ. Transition moments use length-gauge electric au.')
                if any(t.metadata for t in self.document.electronic_spectra[calc].transitions):
                    columns=['State','Energy (eV)','Wavelength (nm)','Oscillator strength f','Printed x (au)','Printed y (au)','Printed z (au)','Dipole form','Source detail']
                    rows=[]
                    for t in self.document.electronic_spectra[calc].transitions:
                        mu=t.electric_dipole_au if t.electric_dipole_au is not None else t.velocity_dipole_au
                        if mu is None:mu=t.metadata.get('component_magnitudes_au',t.metadata.get('printed_components_au'))
                        rows.append([f'{t.number} {t.state}',t.energy_ev,t.wavelength_nm,t.oscillator_strength,
                                     *(['']*3 if mu is None else mu),t.metadata.get('dipole_form',''),t.source_label])
                    self.note.setText('Printed CP2K transition energies and oscillator strengths. Energy-domain broadening is a simulated spectrum. '
                        'Component magnitudes have no vector direction or phase and do not generate dipole arrows. K-point auxiliary fields stay as printed; they are not excitation amplitudes.')
            else:
                units={m.ir_intensity_unit for m in self.document.vibrations[calc].modes if m.ir_intensity is not None}
                ir_unit=next(iter(units)) if len(units)==1 else 'source units'
                columns=['Mode','Frequency (cm⁻¹)','Scaled (cm⁻¹)',f'IR ({ir_unit})','Raman activity (Å⁴/amu)','Relative Stokes weight']
                weights={id(row[2]):row[1] for row in vibrational_lines(self.document.vibrations[calc],'Raman',self.scale.value(),self.laser.value(),self.temperature.value())}
                rows=[[m.number,m.frequency_cm1,m.frequency_cm1*self.scale.value(),m.ir_intensity,m.raman_activity,weights.get(id(m))]
                      for m in self.document.vibrations[calc].modes]
                self.note.setText('Positive modes only in simulated curves. IR uses printed intensities; Raman uses laser/temperature-corrected relative Stokes weights. No experimental fit.')
            if kind == 'UV-Vis':
                self.note.setText(self.note.text()+' Click the plot to select the nearest transition on the displayed axis.')
                self._plot_states = list(self.document.electronic_spectra[calc].transitions)
            self.table.setColumnCount(len(columns));self.table.setHorizontalHeaderLabels(columns);self.table.setRowCount(len(rows))
            for i,row in enumerate(progress_items(rows,'Building spectrum table')):
                for j,value in enumerate(row):
                    if kind=='UV-Vis' and j==3 and isinstance(value,(float,np.floating)):
                        text = f'{value:.9g}'
                    else:
                        text = '' if value is None else f'{value:.6f}' if isinstance(value,(float,np.floating)) else str(value)
                    self.table.setItem(i,j,QTableWidgetItem(text))
            self.table.resizeColumnsToContents()
            if self._plot_states:
                row = old[1] if old and old[0]==calc and old[1]<len(rows) else 0
                self.table.selectRow(row)
        except (ValueError,IndexError) as ex:
            self.note.setText(str(ex));self.table.setRowCount(0)
        ax.set_title(kind+' · '+self.document.path.name);ax.grid(True,alpha=.15);self.canvas.draw()
        self.save_curve.setEnabled(self._curve is not None)

    def coordinate(self,t):
        from .spectra import HC_EV_NM
        if self.axis.currentIndex() or t.energy_ev <= 0:
            return t.energy_ev
        return HC_EV_NM/t.energy_ev

    def pick_state(self,event):
        if (not self._plot_states or event.inaxes is not self._axis or event.xdata is None
                or event.button != 1 or getattr(self.canvas.toolbar,'mode','')):
            return
        row = min(range(len(self._plot_states)),
                  key=lambda i:abs(self.coordinate(self._plot_states[i])-event.xdata))
        self.table.selectRow(row)
        self.table.scrollToItem(self.table.item(row,0))

    def select_state(self,row,*_):
        if not 0 <= row < len(self._plot_states):
            return
        from .state_fields import state_label
        t = self._plot_states[row]
        calc = self.calculation.currentIndex()
        self._link_key = (calc,row)
        self.spatial.activate(calc,row)
        self.details_button.setEnabled(True)
        pos = self.coordinate(t)
        if self._marker is not None:
            for a in self._marker:
                a.remove()
        ax = self._axis
        self._marker = [ax.axvline(pos,color='#ab5423',lw=1,ls='--',alpha=.85),
                        ax.annotate(state_label(t),xy=(pos,.96),xycoords=('data','axes fraction'),
                                    xytext=(4,0),textcoords='offset points',va='top',color='#984015')]
        self.canvas.draw_idle()
        details = getattr(self,'_linked_details',None)
        if details is not None:
            from shiboken6 import isValid
            if isValid(details) and details.isVisible():
                from PySide6.QtCore import QSignalBlocker
                if details.calculation.currentIndex() != calc:
                    with QSignalBlocker(details.calculation):
                        details.calculation.setCurrentIndex(calc)
                    details.redraw(row=row)
                elif details.table.currentRow()!=row:
                    details.table.selectRow(row)

    def open_details(self):
        if self._link_key is None:
            return
        from shiboken6 import isValid
        from .dialog_policy import owner_window
        from .transition_dialog import TransitionDialog
        host = owner_window(self)
        if not hasattr(host,'_show_analysis_window'):
            return
        previous = getattr(self,'_linked_details',None)
        if previous is not None and isValid(previous) and previous.isVisible():
            self.select_state(self.table.currentRow())
            previous.raise_()
            return
        calc,row = self._link_key
        details = TransitionDialog(self.document,host,initial_calculation=calc,initial_row=row)
        self._linked_details = host._show_analysis_window(details)
        details._lele_document = self.document
        details.table.currentCellChanged.connect(self.details_changed)

    def details_changed(self,row,*_):
        calc = self._linked_details.calculation.currentIndex()
        if (self.kind.currentText()=='UV-Vis' and calc==self.calculation.currentIndex()
                and 0 <= row < len(self._plot_states) and self.table.currentRow()!=row):
            self.table.selectRow(row)

    def export_curve(self):
        if self._curve is None:return
        path,_=QFileDialog.getSaveFileName(self,'Save simulated spectrum',str(self.document.path.with_name(self.document.path.stem+'_spectrum.csv')),'CSV (*.csv)')
        if path:
            try:
                x,y,label=self._curve
                with Path(path).open('w',encoding='utf-8-sig',newline='') as f:
                    with ui_operation(self,'Exporting spectrum'):
                        writer=csv.writer(f);writer.writerow([label,'relative_intensity']);writer.writerows(progress_items(zip(x,y),'Writing spectrum CSV',len(x)))
            except OSError as ex:QMessageBox.warning(self,'Export failed',str(ex))
