"""Inspect atom pairs in their original molecular calculation."""
import numpy as np
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSignalBlocker
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox,
    QHBoxLayout, QHeaderView, QLabel, QPushButton, QSpinBox, QTableView, QVBoxLayout)

from .analysis_targets import reference_mapping
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .molecular_bonds import (BondOrders, MAYER, NAO, LOWDIN, companion, export_orders,
    load_orbitals, printed_orders, reconstructed_orders)
from .operations import run_data_task
from .output_text import LoadCancelled


def validate_saved(collection,frame):
    from .core import Frame
    if not isinstance(collection,tuple) or len(collection)!=3:
        raise ValueError("Invalid molecular data in the saved project.")
    source,records,notes = collection
    if (not isinstance(source,Frame) or reference_mapping(source,frame,tolerance=2.e-5) is None
            or not isinstance(records,list) or not isinstance(notes,list)):
        raise ValueError("Bond orders belong to the original molecular geometry.")
    n = len(frame.symbols)
    for record in records:
        if (not isinstance(record,BondOrders) or not isinstance(record.values,dict)
                or any(not isinstance(p,tuple) or len(p)!=2 or not all(isinstance(i,int) for i in p)
                       or not 0 <= p[0] < p[1] < n or not isinstance(v,(int,float))
                       or not np.isfinite(v) for p,v in record.values.items())):
            raise ValueError("Invalid atom pair in the saved project.")


def _collect(document, index):
    """Read lazily. Keep each printed table within its own frame interval."""
    from .formats import load_document
    if document.modified:
        raise ValueError("Reopen the original structure to analyze the electronic calculation.")
    if document.wavefunction is not None:
        ref = document.frames[index].clone()
        if not np.allclose(ref.positions, document.wavefunction.positions, atol=2.e-5, rtol=0):
            raise ValueError("Wavefunction coordinates differ from the structure.")
        return ref, reconstructed_orders(document), []
    original = load_document(document.path)
    if index >= len(original.frames):
        raise ValueError("Source frame unavailable.")
    ref = original.frames[index]
    if reference_mapping(ref, document.frames[index], tolerance=2.e-5) is None:
        raise ValueError("Source geometry or atom order changed. Reopen the calculation.")
    first = ref.info.get("source_line",1)
    stop = original.frames[index+1].info.get("source_line") if index+1 < len(original.frames) else None
    data, warnings = printed_orders(document.path, ref.symbols, first=first, stop=stop)
    data.sort(key=lambda rec: (rec.method not in (MAYER,NAO), rec.method != LOWDIN, -rec.line))
    if len(original.frames) == 1:
        suffixes = (".fchk",".fch") if ref.info.get("source_kind") == "gaussian_out" else (".molden",".molden.input")
        path = companion(document.path, suffixes)
        if path:
            try:
                data.extend(reconstructed_orders(load_orbitals(path,ref)))
            except (ValueError, OSError, np.linalg.LinAlgError, MemoryError, OverflowError) as exc:
                warnings.append(f"{path.name} · {exc}")
    return ref, data, warnings


class PairModel(QAbstractTableModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.rows = []
        self.record = None
        self.frame = parent.reference
        self.sort_key = (3,Qt.SortOrder.DescendingOrder)

    def rowCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else 4

    def headerData(self,section,orientation,role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return ("Atom 1", "Atom 2", "Length (Å)", self.record.method if self.record else "Value")[section]
        return super().headerData(section,orientation,role)

    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role == Qt.ItemDataRole.DisplayRole:
            i,j = self.rows[index.row()]
            sym, pos = self.frame.symbols, self.frame.positions
            return (f"{sym[i]}{i+1}", f"{sym[j]}{j+1}", f"{np.linalg.norm(pos[i]-pos[j]):.5f}",
                    format(self.record.values[i,j], ".4f" if self.record.line else ".7f"))[index.column()]
        return None

    def sort(self,column,order):
        if column < 0:
            return
        self.sort_key = (column,order)
        if self.record is None:
            return
        self.beginResetModel()
        pos = self.frame.positions
        key = (lambda p:p[0],lambda p:p[1],lambda p:np.linalg.norm(pos[p[0]]-pos[p[1]]),
               self.record.values.__getitem__)[column]
        self.rows.sort(key=key,reverse=order == Qt.SortOrder.DescendingOrder)
        self.endResetModel()


class BondOrderDialog(QDialog):
    def __init__(self,document,index,collection,parent):
        super().__init__(parent)
        self.host, self.document, self.index = parent,document,index
        self.reference, self.records, warnings = collection
        self.setWindowTitle(f"Molecular bond orders — {document.path.name} · frame {index+1}")
        self.resize(800,575)
        layout = QVBoxLayout(self)
        source = QHBoxLayout()
        self.method = QComboBox()
        self.method.addItems([rec.label for rec in self.records])
        self.method.setMinimumContentsLength(15)
        self.method.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        source.addWidget(self.method,1)
        add = QPushButton("Add FCHK / Molden…")
        add.clicked.connect(self.add_wavefunction)
        source.addWidget(add)
        layout.addLayout(source)
        filters = QHBoxLayout()
        self.cut = QDoubleSpinBox()
        self.cut.setRange(0,100)
        self.cut.setDecimals(4)
        self.cut.setValue(.1)
        self.cut.setSingleStep(.05)
        filters.addWidget(QLabel("Min. |value|"))
        filters.addWidget(self.cut)
        self.atoms = []
        for title in ("Atom", "and"):
            spin = QSpinBox()
            spin.setRange(0,len(self.reference.symbols))
            spin.setSpecialValueText("Any")
            filters.addWidget(QLabel(title))
            filters.addWidget(spin)
            spin.valueChanged.connect(self.refresh)
            self.atoms.append(spin)
        selected = QPushButton("Use selection")
        selected.clicked.connect(self.selected)
        filters.addWidget(selected)
        reset = QPushButton("Show all")
        reset.clicked.connect(lambda: self.filter_atoms([],0))
        filters.addWidget(reset)
        filters.addStretch()
        layout.addLayout(filters)
        self.table = QTableView()
        self.model = PairModel(self)
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3,Qt.SortOrder.DescendingOrder)
        self.table.selectionModel().currentRowChanged.connect(self.locate)
        layout.addWidget(self.table,1)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        if warnings:
            warning = QLabel("  ·  ".join(warnings[:3]))
            warning.setWordWrap(True)
            layout.addWidget(warning)
        bottom = QHBoxLayout()
        self.labels = QCheckBox("Label filtered pairs on canvas")
        self.labels.toggled.connect(self.overlay)
        bottom.addWidget(self.labels)
        bottom.addStretch()
        self.save = QPushButton("Export displayed pairs CSV…")
        self.save.clicked.connect(self.export)
        bottom.addWidget(self.save)
        layout.addLayout(bottom)
        self.method.currentIndexChanged.connect(self.refresh)
        self.cut.valueChanged.connect(self.refresh)
        self.finished.connect(self.clear_overlay)
        self.refresh()

    def add_wavefunction(self):
        path,_ = QFileDialog.getOpenFileName(self,"Add matching wavefunction",str(self.document.path.parent),
                                              "Wavefunctions (*.fchk *.fch *.molden *.molden.input *.mol);;All files (*)")
        if not path:
            return
        try:
            data = run_data_task(self,"Computing molecular bond orders",
                lambda:reconstructed_orders(load_orbitals(path,self.reference)),cancellable=True)
            start = len(self.records)
            self.records.extend(data)
            view = self.host._document_views.get(id(self.document))
            if view is not None and self.index not in view.bond_order_tables:
                view.bond_order_tables[self.index] = (self.reference,self.records,[])
            self.method.addItems([rec.label for rec in data])
            self.method.setCurrentIndex(start)
        except LoadCancelled:
            return
        except (OSError,ValueError,np.linalg.LinAlgError,MemoryError,OverflowError) as exc:
            QMessageBox.warning(self,"Cannot reconstruct bond orders",str(exc))

    def filter_atoms(self,indices,minimum):
        for box,value in zip(self.atoms,list(indices)+[-1,-1]):
            with QSignalBlocker(box):
                box.setValue(value+1)
        with QSignalBlocker(self.cut):
            self.cut.setValue(minimum)
        self.refresh()

    def selected(self):
        host = self.host
        if (host.doc is self.document and host.frame is self.document.frames[self.index]
                and len(host.selection) in (1,2)):
            mapping = reference_mapping(self.reference,host.frame,tolerance=2.e-5)
            if mapping is not None:
                self.filter_atoms([mapping.index(i) for i in host.selection],0)
                return
        self.note.setText("Select one or two atoms on the original source frame first.")

    def refresh(self,*_):
        k = self.method.currentIndex()
        if k < 0:
            self.save.setEnabled(False)
            self.note.setText("No supported table in this frame. Add a matching complete closed-shell FCHK or Molden file.")
            return
        rec = self.records[k]
        filt = {a.value()-1 for a in self.atoms if a.value()}
        minimum = self.cut.value()
        self.model.beginResetModel()
        self.model.record = rec
        self.model.rows = [p for p,v in rec.values.items() if abs(v) >= minimum and filt.issubset(p)]
        self.model.endResetModel()
        self.model.sort(*self.model.sort_key)
        self.save.setEnabled(bool(self.model.rows))
        text = f"{len(self.model.rows)} / {len(rec.values)} pairs  ·  1-based atom numbers. Select a row to highlight both atoms."
        if rec.line:
            if rec.threshold is not None:
                text += f" Source threshold {rec.threshold:g}."
            text += " Unprinted pairs have no assigned value."
        else:
            text += " Reconstructed from the complete closed-shell MO matrix."
        if rec.method == LOWDIN:
            text += " Löwdin-orthogonalized AOs and NBO natural atomic orbitals define different indices."
        self.note.setText(text)
        self.overlay()

    def locate(self,index,*_):
        if not index.isValid() or index.row() >= len(self.model.rows):
            return
        host = self.host
        if host._document_index(self.document) is None or self.index >= len(self.document.frames):
            return
        mapping = reference_mapping(self.reference,self.document.frames[self.index],tolerance=2.e-5)
        if mapping is None:
            self.note.setText("The original geometry changed. Canvas highlighting is unavailable.")
            return
        host._jump_to_result_frame(self.document,self.index)
        host.selection = [mapping[a] for a in self.model.rows[index.row()]]
        host.renderer.periodic_preview = None
        host._sync_selection_to_table()
        host.refresh_scene()

    def overlay(self,*_):
        if not self.labels.isChecked():
            self.clear_overlay()
            return
        if len(self.model.rows) > 1000:
            self.labels.setChecked(False)
            self.note.setText("Narrow the filter to 1,000 pairs or fewer for canvas labels.")
            return
        previous = getattr(self.host,"_bond_order_dialog",None)
        if previous is not None and previous is not self:
            with QSignalBlocker(previous.labels):
                previous.labels.setChecked(False)
        self.host._bond_order_dialog = self
        self.host.refresh_scene()

    def canvas_rows(self,state):
        if (self.document is state.document and state.vibration is None and self.index < len(self.document.frames)
                and self.document.frames[self.index] is state.frame and self.model.record is not None):
            mapping = reference_mapping(self.reference, state.frame, tolerance=2.e-5)
            if mapping is not None:
                return [(mapping[i],mapping[j],self.model.record.values[i,j]) for i,j in self.model.rows]
        return []

    def clear_overlay(self,*_):
        if getattr(self.host,"_bond_order_dialog",None) is self:
            self.host._bond_order_dialog = None
            if not self.host._closing:
                self.host.refresh_scene()

    def export(self):
        record, pairs = self.model.record, list(self.model.rows)
        target = self.document.path.with_name(self.document.path.stem+"_bond_orders.csv")
        path,_ = QFileDialog.getSaveFileName(self,"Export bond orders",str(target),"CSV (*.csv)")
        if path:
            try:
                run_data_task(self,"Exporting bond orders",lambda:export_orders(path,record,pairs,self.reference))
            except (ValueError,OSError) as exc:
                QMessageBox.warning(self,"Export failed",str(exc))
