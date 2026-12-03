"""Read-only planar scalar-field inspection; never changes source grids."""
import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QComboBox, QDoubleSpinBox, QCheckBox, QLabel, QPushButton, QLineEdit
from .dialog_policy import QDialog, QFileDialog, QMessageBox
from .field_mapping import is_esp_field
from .field_slice import grid_plane_slice, export_slice_csv, display_slice_samples, contour_levels, contour_labels
from .plane_field_controls import contour_count_spin
from .slice_colors import DIVERGING, FIELD_PALETTES, PALETTE_HINT, slice_colormap, slice_norm
from .operations import run_data_task
from .output_text import LoadCancelled


class FieldSliceDialog(QDialog):
    def __init__(self, volume, parent=None):
        super().__init__(parent)
        self.volume=volume;self.section=None
        self.setWindowTitle('Scalar field slice — '+(volume.label or 'Field'));self.resize(920,760)
        from matplotlib.figure import Figure
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from .figure_export import FigureExportToolbar as NavigationToolbar2QT
        layout=QVBoxLayout(self);row=QHBoxLayout();layout.addLayout(row)
        self.axis=QComboBox();self.axis.addItems(['Grid plane 2–3 (fixed index 1)',
            'Grid plane 1–3 (fixed index 2)','Grid plane 1–2 (fixed index 3)']);self.axis.setCurrentIndex(2)
        row.addWidget(self.axis)
        self.position=QDoubleSpinBox();self.position.setRange(0,100);self.position.setDecimals(2)
        self.position.setSuffix(' %');self.position.setKeyboardTracking(False);self.position.setValue(50);row.addWidget(QLabel('Position'));row.addWidget(self.position)
        self.symmetric=QCheckBox('Symmetric color range');self.symmetric.setChecked(True);row.addWidget(self.symmetric)
        contour_row=QHBoxLayout();layout.addLayout(contour_row)
        self.contours=QCheckBox('Contour lines');contour_row.addWidget(self.contours)
        self.contour_count=contour_count_spin()
        contour_row.addWidget(QLabel('Contour levels'));contour_row.addWidget(self.contour_count)
        self.contour_labels=QCheckBox('Show contour values');self.contour_labels.setChecked(True)
        contour_row.addWidget(self.contour_labels);contour_row.addStretch()
        ranges=QHBoxLayout();layout.addLayout(ranges)
        self.manual_range=QCheckBox('Fixed color range');ranges.addWidget(self.manual_range)
        self.range_min=QLineEdit('-0.1');self.range_max=QLineEdit('0.1')
        ranges.addWidget(QLabel('Min'));ranges.addWidget(self.range_min);ranges.addWidget(QLabel('Max'));ranges.addWidget(self.range_max)
        self.range_min.editingFinished.connect(self.redraw);self.range_max.editingFinished.connect(self.redraw)
        self.manual_range.toggled.connect(self.redraw)
        from PySide6.QtWidgets import QSpinBox
        legend_row = QHBoxLayout()
        layout.addLayout(legend_row)
        self.palette_combo = QComboBox()
        self.palette_combo.addItems(FIELD_PALETTES)
        self.palette_combo.setToolTip(PALETTE_HINT)
        legend_row.addWidget(QLabel('Slice colors'))
        legend_row.addWidget(self.palette_combo)
        self.palette_combo.currentTextChanged.connect(self._select_palette)
        self.legend_side = QComboBox()
        self.legend_side.addItems(['Right', 'Left', 'Top', 'Bottom'])
        self.legend_size = QSpinBox()
        self.legend_size.setRange(6, 72)
        self.legend_size.setValue(10)
        for label, control in (('Color bar position', self.legend_side), ('Font (pt)', self.legend_size)):
            legend_row.addWidget(QLabel(label))
            legend_row.addWidget(control)
        legend_row.addStretch(1)
        self.legend_side.currentIndexChanged.connect(self.redraw)
        self.legend_size.valueChanged.connect(self.redraw)
        self.figure=Figure(figsize=(8,5),tight_layout=True);self.canvas=FigureCanvasQTAgg(self.figure)
        layout.addWidget(NavigationToolbar2QT(self.canvas,self));layout.addWidget(self.canvas,1)
        self.note=QLabel();self.note.setWordWrap(True);layout.addWidget(self.note)
        self.export=QPushButton('Export slice samples CSV…');self.export.clicked.connect(self.export_csv);layout.addWidget(self.export)
        for signal in (self.axis.currentIndexChanged,self.position.valueChanged,self.contours.toggled,self.symmetric.toggled,
                       self.contour_count.valueChanged,self.contour_labels.toggled):
            signal.connect(self.redraw)
        self.redraw()

    def _select_palette(self, name):
        with QSignalBlocker(self.symmetric):
            self.symmetric.setChecked(name == 'Auto' or name in DIVERGING)
        self.redraw()

    def redraw(self,*_):
        self.contour_count.setEnabled(self.contours.isChecked())
        self.contour_labels.setEnabled(self.contours.isChecked())
        self.figure.clear();self.section=None
        try:section=grid_plane_slice(self.volume,self.axis.currentIndex(),self.position.value()/100)
        except ValueError as exc:
            self.note.setText(str(exc));self.export.setEnabled(False);self.canvas.draw_idle();return
        self.section=section;self.export.setEnabled(True)
        ax=self.figure.add_subplot(111);lo,hi=section.minimum,section.maximum
        if self.symmetric.isChecked():
            bound=max(abs(lo),abs(hi),1e-30);vmin,vmax=-bound,bound
        else:
            vmin,vmax=lo,hi
            if vmin==vmax:delta=max(abs(vmin)*1e-6,1e-12);vmin-=delta;vmax+=delta
        if self.manual_range.isChecked():
            try:
                vmin,vmax=float(self.range_min.text()),float(self.range_max.text())
                if not np.isfinite([vmin,vmax]).all() or vmin>=vmax:raise ValueError
            except ValueError:
                self.note.setText('Enter finite color limits with Min < Max.');self.canvas.draw_idle();return
        display_x,display_y,display_values,reduced=display_slice_samples(section)
        name = self.palette_combo.currentText()
        if name == 'Auto':
            name = 'Blue-white-red' if self.symmetric.isChecked() else 'Viridis'
        mesh = ax.pcolormesh(display_x, display_y, display_values, shading='gouraud',
                            cmap=slice_colormap(name), norm=slice_norm(name, (vmin, vmax)))
        if self.contours.isChecked():
            levels=contour_levels(display_values, self.contour_count.value(), (vmin,vmax))
            if len(levels):
                lines=ax.contour(display_x,display_y,display_values,levels=levels,colors='black',linewidths=.5)
                if self.contour_labels.isChecked():
                    ax.clabel(lines,inline=True,fontsize=8,fmt=contour_labels(levels))
        ax.set_aspect('equal');ax.set_xlabel('In-plane u (Å)');ax.set_ylabel('In-plane v (Å)')
        ax.set_title(self.volume.label or 'Scalar field')
        length = .5 if is_esp_field(self.volume) else 1.
        bar = self.figure.colorbar(mesh, ax=ax, location=self.legend_side.currentText().lower(),
                                   shrink=length, aspect=20*length)
        bar.set_label(self.volume.unit or 'source-file units', size=self.legend_size.value())
        bar.ax.tick_params(labelsize=self.legend_size.value())
        origin=', '.join(f'{x:.5g}' for x in section.origin)
        self.note.setText(f'Slice origin (Å): ({origin}); grid index {section.sample_index:.5g}. '
            f'Sample min {lo:.6g}; max {hi:.6g}; mean {section.mean:.6g}.\n'
            f'Cartesian u unit vector {np.array2string(section.u,precision=4)}; v {np.array2string(section.v,precision=4)}.\n'
            'Planes follow the grid vectors, including skew cells. Position is linear between adjacent grid planes. '
            'The color plot interpolates sample colors; it does not add computed data. '
            +('Display reduced to at most 201 samples per axis; fine features can be missed. Statistics and CSV retain all slice samples. ' if reduced else '')
            +('100% spans a full periodic cell; duplicated display edges are excluded from statistics.' if self.volume.periodic else
              '100% is the last sampled plane, not an inferred cell boundary.'))
        self.canvas.draw_idle()

    def export_csv(self):
        if self.section is None:return
        path,_=QFileDialog.getSaveFileName(self,'Export slice samples','field_slice.csv','CSV (*.csv)')
        if not path:return
        try:
            section=self.section
            unit=self.volume.unit or 'source-file units'
            run_data_task(self,'Exporting slice samples',lambda:export_slice_csv(section,path,unit),cancellable=True)
        except LoadCancelled:return
        except (OSError,ValueError) as exc:QMessageBox.warning(self,'Could not export slice',str(exc))
