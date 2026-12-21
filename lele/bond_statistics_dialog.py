from PySide6.QtCore import QAbstractTableModel,QModelIndex,Qt,QTimer,Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QSpinBox,
                               QApplication, QLabel, QPushButton, QTableView, QToolTip, QVBoxLayout)
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .bond_statistics import bond_sample, export_bond_csv
from .operations import run_data_task
from .output_text import LoadCancelled
from .site_occupancy import site_species
import numpy as np


class SummaryLine(QLabel):
    copyRequested = Signal()

    def __init__(self):
        super().__init__()
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip('Click to copy all statistics. Enter or Space also copies.')
        self.setAccessibleName('Copy bond-length statistics')

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.copyRequested.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.copyRequested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class BondRows(QAbstractTableModel):
    def __init__(self,parent):
        super().__init__(parent);self.rows=[]
    def rowCount(self,parent=QModelIndex()):return 0 if parent.isValid() else len(self.rows)
    def columnCount(self,parent=QModelIndex()):return 0 if parent.isValid() else 4
    def headerData(self,section,orientation,role=Qt.ItemDataRole.DisplayRole):
        if role==Qt.ItemDataRole.DisplayRole and orientation==Qt.Orientation.Horizontal:
            return ('Atom 1','Atom 2','Image of atom 2','Length (Å)')[section]
        return super().headerData(section,orientation,role)
    def data(self,index,role=Qt.ItemDataRole.DisplayRole):
        if index.isValid() and role==Qt.ItemDataRole.DisplayRole:
            i,j,s,d=self.rows[index.row()]
            return (str(i+1),str(j+1),str(s),f'{d:.6f}')[index.column()]
        return None

class BondStatistics(QDialog):
    index_hint = 'Enter the original 1-based atom index, or choose zero to include all atoms of the element.'

    def __init__(self,frame,cutoff,context,parent):
        super().__init__(parent)
        self.frame=frame.clone();self.cutoff=cutoff
        self.window = parent
        self.document = parent.doc
        self.frame_index = parent.frame_index
        vibration = parent._active_vibration
        self.vibration = None if vibration is None else vibration[1:]
        self.setWindowTitle('Bond-length statistics — '+context);self.resize(640,540)
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        elements=list(dict.fromkeys(s for i in range(len(frame.symbols)) for s in site_species(frame,i)))
        self.first=QComboBox();self.second=QComboBox()
        for box in (self.first,self.second):box.addItems(elements)
        self.second.setCurrentIndex(min(1,len(elements)-1))
        self.low=QDoubleSpinBox();self.high=QDoubleSpinBox()
        for spin in (self.low,self.high):
            spin.setDecimals(4);spin.setRange(0,100);spin.setSuffix(' Å');spin.setKeyboardTracking(False)
        self.high.setValue(3)
        self.bonded=QCheckBox('Only bonds from current bonding rules and edits')
        self.atom_filters = []
        self.selection_buttons = []
        self.picked_images = None
        self.selection_error = ''
        for n, element in enumerate((self.first, self.second), 1):
            spin = QSpinBox()
            spin.setRange(0, len(frame.symbols))
            spin.setSpecialValueText('All of element')
            spin.setPrefix('#')
            spin.setKeyboardTracking(False)
            spin.setToolTip(self.index_hint)
            def pick(value, box=element):
                if value:
                    box.setCurrentText(self.frame.symbols[value-1])
                box.setEnabled(not value)
                self._schedule_refresh()
            spin.valueChanged.connect(pick)
            use = QPushButton('Use selected atoms')
            use.setToolTip('One atom sets this endpoint. Multiple atoms limit both endpoints to the selection.')
            use.setAutoDefault(False)
            self.selection_buttons.append(use)
            use.clicked.connect(lambda checked=False, target=spin: self.use_selected_atom(target))
            self.atom_filters.append(spin)
            row = QHBoxLayout()
            for widget in (element, spin, use):
                row.addWidget(widget)
            form.addRow(f'Endpoint {n}', row)
        self.clear_filter = QPushButton('Clear selection filter')
        self.clear_filter.setAutoDefault(False)
        self.clear_filter.clicked.connect(self.clear_selection_filter)
        self.clear_filter.hide()
        form.addRow(self.clear_filter)
        for label,w in [('Minimum',self.low),('Maximum',self.high)]:
            form.addRow(label,w)
        form.addRow(self.bonded)
        self.canvas_lengths = QCheckBox('Show the selected pair distance on canvas')
        self.canvas_lengths.toggled.connect(self.toggle_canvas_lengths)
        form.addRow(self.canvas_lengths)
        self.summary=SummaryLine()
        self.summary.copyRequested.connect(self.copy_summary)
        layout.addWidget(self.summary)
        self.table=QTableView();self.model=BondRows(self);self.table.setModel(self.model);layout.addWidget(self.table,1)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.clicked.connect(self.select_pair)
        self.export_button = QPushButton('Export CSV…')
        self.export_button.clicked.connect(self.export_csv)
        layout.addWidget(self.export_button, 0, Qt.AlignmentFlag.AlignRight)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(150);self.timer.timeout.connect(self.refresh)
        for sig in (self.first.currentIndexChanged,self.second.currentIndexChanged,self.low.valueChanged,self.high.valueChanged,self.bonded.toggled):
            sig.connect(self._schedule_refresh)
        self.refresh()

    def _set_selection_filter(self, images, error=''):
        self.picked_images = images
        self.selection_error = error
        self.clear_filter.setVisible(images is not None)
        for spin in self.atom_filters:
            if images is not None:
                spin.setValue(0)
            else:
                spin.setSpecialValueText('All of element')
            spin.setReadOnly(images is not None)
            spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons if images is not None
                                  else QSpinBox.ButtonSymbols.UpDownArrows)
            spin.setToolTip(self.index_hint if images is None else
                            'Number of selected atoms of this element. Clear the filter to enter an index.')

    def clear_selection_filter(self):
        self._set_selection_filter(None)
        self.refresh()

    def use_selected_atom(self, spin):
        from .atom_indices import atom_mapping
        from .boundary_selection import AtomImage, selected_images
        window = self.window
        if window.doc is not self.document or window.frame is None or not window.selection:
            self._set_selection_filter((), 'Select atoms on the source canvas first.')
        else:
            mapping = atom_mapping(window.frame, self.frame, allow_partial=True)
            picks = selected_images(window)
            if mapping is None or any(not 0 <= p.index < len(mapping) or mapping[p.index] is None
                                      for p in picks):
                self._set_selection_filter((), 'Some selected atoms are missing from this snapshot. '
                                               'Reopen the statistics window for the current structure.')
            elif len(picks) == 1:
                self._set_selection_filter(None)
                spin.setValue(mapping[picks[0].index] + 1)
            else:
                # A row click highlights just two atoms. Keep the original set
                # until the user explicitly takes another snapshot or clears it.
                self._set_selection_filter(tuple(AtomImage(mapping[p.index], p.shift) for p in picks))
        self.refresh()

    def toggle_canvas_lengths(self, enabled):
        window = self.window
        index = window._document_index(self.document)
        if index is None:
            return
        if enabled:
            self.select_pair(self.table.currentIndex())
        elif window.doc is self.document:
            window._statistics_pair = None
            window.refresh_scene()

    def copy_summary(self):
        if self.timer.isActive():
            self.refresh()
        QApplication.clipboard().setText(self.summary.text())
        QToolTip.showText(self.summary.mapToGlobal(self.summary.rect().bottomLeft()),
                          'Statistics copied', self.summary, self.summary.rect(), 1400)

    def _schedule_refresh(self):
        self.table.setEnabled(False)
        self.export_button.setEnabled(True)
        self.timer.start()

    def refresh(self):
        self.timer.stop()
        args=(self.first.currentText(),self.second.currentText(),self.low.value(),self.high.value())
        bonded=self.bonded.isChecked()
        indices = [spin.value() - 1 if spin.value() else None for spin in self.atom_filters]
        picks = self.picked_images
        if picks is not None:
            for element, spin in zip(args[:2], self.atom_filters):
                count = sum(element in site_species(self.frame, p.index) for p in picks)
                spin.setSpecialValueText(f'{count} selected')
        try:
            if self.selection_error:
                raise ValueError(self.selection_error)
            rows = run_data_task(self, 'Measuring element pairs', lambda: bond_sample(
                self.frame, *args, bonded=bonded, cutoff=self.cutoff, first_atom=indices[0],
                second_atom=indices[1], selected_images=picks), cancellable=True)
            ds=np.array([r[-1] for r in rows])
            label = 'bond' if len(rows) == 1 else 'bonds'
            message=(f'{len(rows)} {label} · Min {ds.min():.5f} · Max {ds.max():.5f} · Mean {ds.mean():.5f} · '
                     f'Median {np.median(ds):.5f} · Population SD {ds.std():.5f} Å') if rows else '0 bonds in this range.'
        except (ValueError,MemoryError,LoadCancelled) as exc:
            rows=[];message=str(exc) or 'Measurement cancelled.'
        self.model.beginResetModel();self.model.rows=rows;self.model.endResetModel();self.summary.setText(message)
        self.measured_elements = args[:2]
        self.table.setEnabled(True)
        self.export_button.setEnabled(bool(rows))
        counting = ('Each pair and lattice shift is counted once per cell.' if all(i is None for i in indices)
                    else 'Opposite periodic neighbours of a fixed atom are listed separately.')
        if picks is not None:
            counting = 'Only selected atom pairs and images are included. Click Use selected atoms to update the selection.'
        self.note.setText(f'Click the summary to copy it. Click a row to select its atoms. {counting} Site occupancies are unweighted.')

    def select_pair(self, index):
        if not index.isValid() or self.timer.isActive():
            return
        from .atom_indices import atom_mapping
        from .boundary_selection import select_bond_images
        window = self.window
        doc_index = window._document_index(self.document)
        if doc_index is None:
            return
        if self.vibration is None:
            frames = self.document.frames
            live = frames[self.frame_index] if self.frame_index < len(frames) else None
        else:
            live = window._vibration_references.get((doc_index, self.vibration[0]))
        i, j, shift, distance = self.model.rows[index.row()]
        mapping = atom_mapping(self.frame, live, allow_partial=True) if live is not None else None
        if (mapping is None or mapping[i] is None or mapping[j] is None
                or any(step and not periodic for step, periodic in zip(shift, live.pbc))):
            self.table.clearSelection()
            self.note.setText('This atom pair or its periodic image is no longer present in the source frame.')
            return
        i, j = mapping[i], mapping[j]
        if self.vibration is not None:
            window.select_vibration(doc_index, *self.vibration, autoplay=False)
        else:
            window._pause_selection_playback()
            if window.doc is not self.document or window.frame_index != self.frame_index or window._active_vibration is not None:
                window.change_frame(self.frame_index, switch_doc=doc_index)
        select_bond_images(window, i, j, shift, measure=self.canvas_lengths.isChecked())
        current = np.linalg.norm(live.positions[j] + np.asarray(shift) @ live.cell - live.positions[i])
        self.note.setText(f'Selected atoms {i + 1} and {j + 1} · {current:.6f} Å'
                          + (f' (snapshot {distance:.6f} Å)' if not np.isclose(current, distance, rtol=0, atol=5e-7) else ''))

    def export_csv(self):
        from pathlib import Path
        if self.timer.isActive():
            self.refresh()
        rows, elements = self.model.rows, self.measured_elements
        if not rows:
            return
        source = self.document.path
        filename, _ = QFileDialog.getSaveFileName(self, 'Export bond lengths',
            str(source.with_name(source.stem + '_bond_lengths.csv')), 'CSV (*.csv)')
        if filename:
            path = Path(filename)
            if not path.suffix:
                path = path.with_suffix('.csv')
            try:
                run_data_task(self, 'Exporting bond lengths', lambda: export_bond_csv(path, elements, rows), cancellable=True)
            except LoadCancelled:
                return
            except OSError as exc:
                QMessageBox.warning(self, 'Could not export bond lengths', str(exc))
