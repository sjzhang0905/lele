"""Electronic states and all printed orbital contributions, including signs."""
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QTableWidget, QTableWidgetItem, QAbstractItemView, QPushButton
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .gaussian_properties import contribution_text,transition_state_label
from .operations import run_data_task,gui_operation
from .output_text import progress_items


class TransitionDialog(QDialog):
    def __init__(self,document,parent=None,*,initial_calculation=None,initial_row=0):
        super().__init__(parent);self.document=document
        self.setWindowTitle('Excited-state transitions — '+document.path.name);self.resize(1100,750)
        layout=QVBoxLayout(self);self.calculation=QComboBox()
        self.calculation.addItems([f'Calculation {i+1}'+(' · '+s.label if s.label else '')+
            f' · line {s.source_line}' for i,s in enumerate(document.electronic_spectra)])
        initial = next((i for i, s in enumerate(document.electronic_spectra) if s.transitions), 0)
        if initial_calculation is not None:
            initial = initial_calculation
        self.calculation.setCurrentIndex(initial)
        layout.addWidget(self.calculation)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['State','Energy (eV)','Wavelength (nm)','Oscillator strength','Major transitions (printed c)'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);layout.addWidget(self.table,1)
        from .state_field_panel import StateFieldPanel
        self.spatial = StateFieldPanel(document,self)
        layout.addWidget(self.spatial)
        self.details=QTableWidget(0,7);self.details.setHorizontalHeaderLabels(['From MO','Spin','Direction','To MO','Spin','Signed coefficient','Printed weight (if available)'])
        self.details.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);layout.addWidget(self.details,1)
        note=QLabel('Orbital numbers and signed coefficients are preserved as printed. Gaussian forward/backward rows remain separate.\n'
            'The table shows printed terms. Automatic ORCA TDA fields use the complete binary vector.')
        note.setWordWrap(True);layout.addWidget(note)
        controls = QHBoxLayout()
        self.export_scope = QComboBox()
        self.export_scope.addItems(['Current calculation', 'All calculations'])
        self.export_scope.setVisible(len(document.electronic_spectra) > 1)
        self.export_scope.currentIndexChanged.connect(self._sync_export)
        controls.addWidget(self.export_scope)
        self.export_button = QPushButton('Export transitions + contributions CSV…')
        self.export_button.clicked.connect(self.export_data)
        controls.addWidget(self.export_button, 1)
        layout.addLayout(controls)
        self.calculation.currentIndexChanged.connect(self.redraw)
        self.table.itemSelectionChanged.connect(self.show_details)
        self.redraw(row=initial_row)

    @gui_operation('Preparing transition table')
    def redraw(self,*_,row=0):
        index=self.calculation.currentIndex();self.details.setRowCount(0)
        self.table.setRowCount(0)
        self.spatial.activate(-1,-1)
        self.transitions=[] if index<0 else self.document.electronic_spectra[index].transitions
        self.table.setRowCount(len(self.transitions))
        for i,t in enumerate(progress_items(self.transitions,'Building transition table')):
            for j,value in enumerate([f'{t.number} {transition_state_label(t.state)}',f'{t.energy_ev:.6f}',f'{t.wavelength_nm:.4f}',
                                     t.oscillator_strength,contribution_text(t)]):
                self.table.setItem(i,j,QTableWidgetItem('Not printed' if value is None else str(value)))
        self.table.resizeColumnsToContents()
        if self.transitions:self.table.selectRow(min(row,len(self.transitions)-1))
        self._sync_export()

    def _sync_export(self, *_):
        all_records = self.export_scope.currentIndex() == 1
        available = any(s.transitions for s in self.document.electronic_spectra) if all_records else self.transitions
        self.export_button.setEnabled(bool(available))

    @gui_operation('Preparing transition contributions')
    def show_details(self):
        i=self.table.currentRow()
        self.spatial.activate(self.calculation.currentIndex(),i)
        if not 0<=i<len(self.transitions):return
        rows=sorted(self.transitions[i].contributions,key=lambda c:abs(c.coefficient or 0),reverse=True)
        self.details.setRowCount(len(rows))
        for i,c in enumerate(progress_items(rows,'Building contribution table')):
            values=[c.from_orbital,c.from_spin,c.direction,c.to_orbital,c.to_spin,c.coefficient,c.printed_weight]
            for j,value in enumerate(values):self.details.setItem(i,j,QTableWidgetItem('' if value is None else str(value)))
        self.details.resizeColumnsToContents()

    def export_data(self):
        from .property_export import export_transitions
        index = None if self.export_scope.currentIndex() == 1 else self.calculation.currentIndex()
        suffix = f'_td_{index+1}' if index is not None and len(self.document.electronic_spectra) > 1 else ''
        target = self.document.path.with_name(self.document.path.stem + suffix + '_transitions.csv')
        path, _ = QFileDialog.getSaveFileName(self, 'Export transitions', str(target), 'CSV (*.csv)')
        if path:
            try:
                run_data_task(self, 'Exporting transitions',
                              lambda: export_transitions(path, self.document, index))
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, 'Export failed', str(exc))
