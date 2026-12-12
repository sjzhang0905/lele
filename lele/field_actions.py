"""Volumetric field selection and explicit molecular-orbital evaluation."""
from PySide6.QtCore import Qt, QSignalBlocker
from .edit_history import record_edit
from .panel_controls import PanelComboBox, compact_panel_editors, compact_panel_sliders
from .numeric_controls import IsovalueSpinBox
from PySide6.QtWidgets import (QLabel, QDoubleSpinBox, QPushButton, QHBoxLayout, QVBoxLayout,
                               QGroupBox, QFormLayout, QCheckBox, QSlider)
from .dialog_policy import QMessageBox, QColorDialog, QDialog
from .operations import run_data_task
from .output_text import LoadCancelled
from .color_controls import set_color_swatch


def field_reference(document, volume):
    """Retain source geometry so channel changes follow display geometry edits."""
    return volume.reference_origin, volume.reference_voxel_vectors


def select_field(document, index):
    """Select without resurrecting detached fields or losing shared transforms."""
    if document.volume is None:
        raise ValueError('The volumetric fields were detached by a structure edit.')
    import numpy as np
    target = document.volumes[index]
    old = document.volume
    if target is old:
        return target
    original_origin, original_basis = field_reference(document, old)
    target_origin, target_basis = field_reference(document, target)
    transform = np.linalg.solve(original_basis, old.voxel_vectors)
    translation = old.origin - original_origin @ transform
    target.origin = target_origin @ transform + translation
    target.voxel_vectors = target_basis @ transform
    document.volume = target
    return target


class FieldActions:
    def show_work_function(self):
        from .work_function_dialog import WorkFunctionDialog
        return self._show_analysis_window(WorkFunctionDialog(self, document=self.doc))

    def open_field_pair(self, mode):
        from pathlib import Path
        from .field_pair_dialog import FieldPairDialog
        directory = self.doc.path.parent if self.doc is not None else Path.home()
        dialog = FieldPairDialog(mode, directory, self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or dialog.result_pair is None:
                return
            document, layers = dialog.result_pair
            self._document_views[id(document)] = self._new_document_view(document, surface_layers=layers)
            self._document_labels[id(document)] = ' + '.join(source.path.name for source in dialog.sources)
            self._attach_loaded_document(document)
            warnings = getattr(self.renderer, 'field_warnings', ())
            if warnings:
                self.statusBar().showMessage(' '.join(warnings), 12000)
        finally:
            dialog.deleteLater()

    def _ensure_field_panel(self):
        field_outer = getattr(self, '_pending_field_layout', None)
        if field_outer is None:
            return
        self._pending_field_layout = None
        volume_group = QGroupBox('Volumetric fields / orbitals')
        volume_form = QFormLayout(volume_group)
        self._build_field_controls(volume_form)
        self.volume_check = QCheckBox('Show isosurfaces')
        self.volume_check.setChecked(True)
        self.volume_check.toggled.connect(lambda v: self._set_option('show_volume', v))
        self.surface_form.insertRow(0, self.volume_check)
        self.iso_spin = IsovalueSpinBox()
        self.iso_spin.setValue(.035)
        self.iso_spin.valueChanged.connect(lambda v: self._set_option('volume_iso', v))
        iso_row = QHBoxLayout()
        iso_row.addWidget(self.iso_spin)
        self.iso_apply_button = QPushButton('Apply')
        self.iso_apply_button.setFixedWidth(60)
        self.iso_apply_button.clicked.connect(self.iso_spin.interpretText)
        iso_row.addWidget(self.iso_apply_button)
        iso_row.addStretch(1)
        level_label = QLabel('Positive / shared |isovalue|')
        level_label.setBuddy(self.iso_spin)
        self.surface_form.insertRow(1, level_label, iso_row)
        iso_hint = QLabel('Type a value (e.g. 1.25e-5), then Enter or Apply.')
        iso_hint.setWordWrap(True)
        self.surface_form.insertRow(2, iso_hint)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(5, 100)
        self.opacity_slider.setValue(round(self.render_options.volume_opacity * 100))
        self.opacity_slider.valueChanged.connect(lambda v: self._set_option('volume_opacity', v / 100))
        opacity = QHBoxLayout()
        opacity.setSpacing(5)
        opacity_label = QLabel('Positive/shared opacity')
        opacity_label.setBuddy(self.opacity_slider)
        opacity.addWidget(opacity_label)
        opacity.addWidget(self.opacity_slider, 1)
        self.surface_form.insertRow(3, opacity)
        field_outer.addWidget(volume_group)

        field_outer.addStretch(1)
        # Field now lives in the narrow sidebar: stack form labels above
        # editors, keeping scientific-number input and Apply fully visible.
        field_body = field_outer.parentWidget()
        compact_panel_editors(field_body)
        for field_form in field_body.findChildren(QFormLayout):
            field_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        for field_label in field_body.findChildren(QLabel):
            field_label.setWordWrap(field_label.buddy() is None)

        compact_panel_sliders(field_body)

    def _build_field_controls(self, form):
        self.field_combo = PanelComboBox()
        self.field_combo.currentIndexChanged.connect(self._select_field)
        form.addRow('Dataset', self.field_combo)
        self.field_import_button = QPushButton('Import another\nfield file…')
        self.field_import_button.setAccessibleName('Import another field file…')
        self.field_import_button.clicked.connect(self._import_field_file)
        self.field_arithmetic_button = QPushButton('Add / subtract\nfields…')
        self.field_arithmetic_button.setAccessibleName('Add / subtract fields…')
        self.field_arithmetic_button.clicked.connect(self._field_arithmetic)
        files = QHBoxLayout()
        files.addWidget(self.field_import_button)
        files.addWidget(self.field_arithmetic_button)
        form.addRow(files)
        self.field_note = QLabel('No volumetric field loaded.')
        self.field_note.setWordWrap(True); form.addRow(self.field_note)
        self.field_signs = PanelComboBox(); self.field_signs.addItems(['Both', 'Positive', 'Negative', 'None'])
        self.field_signs.setToolTip('None hides all isosurface layers; datasets remain available for plane slices. With custom layers, the other choices retain those layer settings.')
        self.field_signs.currentTextChanged.connect(lambda value: self._set_option('volume_signs', value))
        signs = QHBoxLayout()
        signs_label = QLabel('Isosurface signs')
        signs_label.setBuddy(self.field_signs)
        signs.addWidget(signs_label)
        signs.addWidget(self.field_signs)
        signs.addStretch()
        form.addRow(signs)
        self._build_isosurface_style_controls(form)
        self.mo_select = QPushButton('Select orbital…')
        self.mo_select.clicked.connect(self._choose_orbital)
        self.mo_selected = QLabel()
        self.mo_selected.setWordWrap(True)
        form.addRow(self.mo_select, self.mo_selected)
        self.mo_spacing = QDoubleSpinBox(); self.mo_spacing.setRange(.08, 1.)
        self.mo_spacing.setDecimals(2); self.mo_spacing.setSingleStep(.05); self.mo_spacing.setValue(.25)
        self.mo_spacing.setSuffix(' Å'); form.addRow('Grid spacing', self.mo_spacing)
        self.mo_generate = QPushButton('Calculate orbital grid')
        self.mo_generate.clicked.connect(self._generate_orbital_grid); form.addRow(self.mo_generate)
        self._field_document = None
        self._orbital_choice = None
        self._build_wavecar_controls(form)

    def _edit_field_legend(self):
        from PySide6.QtWidgets import QSpinBox, QDialogButtonBox
        dialog = QDialog(self)
        dialog.setWindowTitle('Color bar')
        form = QFormLayout(dialog)
        options = self.render_options
        from .esp_units import recognized, UnitControls
        from .field_mapping import is_esp_field
        fields = [v for v in self.doc.volumes if is_esp_field(v)] if self.doc else []
        units = None
        if fields:
            declared = [recognized(v.unit) for v in fields]
            units = UnitControls(form, options.esp_source_unit, options.esp_legend_unit, file_units=all(declared))
            if all(declared):
                if len(set(declared)) == 1:
                    units.set_source(declared[0], declared=True)
                else:
                    units.source.setEnabled(False)
                    units.source.setToolTip('Each field uses its own declared unit.')
        font = QSpinBox()
        font.setRange(6, 72)
        font.setValue(options.field_legend_font_size)
        form.addRow('Font size (px)', font)
        def percent(label, value, maximum):
            spin = QDoubleSpinBox()
            spin.setRange(0, maximum)
            spin.setValue(100*value)
            spin.setSuffix(' %')
            form.addRow(label, spin)
            return spin
        x = percent('Horizontal center', options.field_legend_x, 100)
        y = percent('Height above bottom', options.field_legend_y, 92)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() and options is self.render_options:
            if units is not None:
                if units.source.isEnabled():
                    options.esp_source_unit = units.source.currentData()
                options.esp_legend_unit = units.display.currentData()
            options.field_legend_x = x.value()/100
            options.field_legend_y = y.value()/100
            self._set_option('field_legend_font_size', font.value())

    def _build_isosurface_style_controls(self, form):
        from .numeric_controls import IsovalueSpinBox
        self.surface_group = QGroupBox('Isosurface appearance')
        appearance = QFormLayout(self.surface_group)
        appearance.setContentsMargins(7, 8, 7, 7)
        self.surface_form = appearance
        self.negative_independent = QCheckBox('Independent negative level')
        self.negative_independent.toggled.connect(lambda value:self._set_surface_option('volume_independent_negative',value))
        appearance.addRow(self.negative_independent)
        self.negative_iso = IsovalueSpinBox();self.negative_iso.setValue(.035)
        self.negative_iso.valueChanged.connect(lambda value:self._set_surface_option('volume_negative_iso',value))
        appearance.addRow('Negative |isovalue|',self.negative_iso)
        self.positive_color = QPushButton();self.negative_color = QPushButton()
        set_color_swatch(self.positive_color, self.render_options.volume_positive_color, 'Positive color')
        set_color_swatch(self.negative_color, self.render_options.volume_negative_color, 'Negative color')
        self.positive_color.clicked.connect(lambda:self._pick_surface_color('volume_positive_color'))
        self.negative_color.clicked.connect(lambda:self._pick_surface_color('volume_negative_color'))
        colors = QHBoxLayout()
        for label, button in (('Positive color', self.positive_color), ('Negative color', self.negative_color)):
            colors.addWidget(QLabel(label))
            colors.addWidget(button)
        colors.addStretch()
        appearance.addRow(colors)
        self.negative_opacity_independent = QCheckBox('Independent negative opacity')
        self.negative_opacity_independent.toggled.connect(lambda value:self._set_surface_option('volume_independent_opacity',value))
        appearance.addRow(self.negative_opacity_independent)
        self.negative_opacity = QDoubleSpinBox();self.negative_opacity.setRange(0,1)
        self.negative_opacity.setDecimals(2);self.negative_opacity.setSingleStep(.05);self.negative_opacity.setValue(self.render_options.volume_negative_opacity)
        self.negative_opacity.valueChanged.connect(lambda value:self._set_surface_option('volume_negative_opacity',value))
        appearance.addRow('Negative opacity',self.negative_opacity)
        self.surface_style = PanelComboBox();self.surface_style.addItems(['Surface','Wireframe','Points'])
        self.surface_style.currentTextChanged.connect(lambda value:self._set_surface_option('volume_representation',value))
        row = QHBoxLayout()
        row.addWidget(QLabel('Representation'))
        row.addWidget(self.surface_style)
        row.addStretch()
        appearance.addRow(row)
        self.surface_line_width = QDoubleSpinBox();self.surface_line_width.setRange(.1,10.)
        self.surface_line_width.setSingleStep(.5);self.surface_line_width.setValue(1.)
        self.surface_line_width.valueChanged.connect(lambda value:self._set_surface_option('volume_line_width',value))
        row = QHBoxLayout()
        row.addWidget(QLabel('Line / point size'))
        row.addWidget(self.surface_line_width)
        row.addStretch()
        appearance.addRow(row)
        self.surface_smooth = QCheckBox('Smooth surface lighting');self.surface_smooth.setChecked(True)
        self.surface_smooth.setToolTip('Interpolate surface normals for lighting; grid values are unchanged.')
        self.surface_smooth.toggled.connect(lambda value:self._set_surface_option('volume_smooth_normals',value))
        appearance.addRow(self.surface_smooth)
        self.layers_button = QPushButton('Surface layers / ESP mapping…')
        self.layers_button.clicked.connect(self._edit_surface_layers);appearance.addRow(self.layers_button)
        self.layers_note=QLabel();self.layers_note.setWordWrap(True);appearance.addRow(self.layers_note)
        form.addRow(self.surface_group)
        self.slice_button=QPushButton('Planar slice…');self.slice_button.clicked.connect(self._show_field_slice)
        form.addRow(self.slice_button)
        self.average_button = QPushButton('Planar average…')
        self.average_button.clicked.connect(lambda: self._show_field_profile('planes'))
        form.addRow(self.average_button)
        self.line_profile_button = QPushButton('Line between atoms…')
        self.line_profile_button.clicked.connect(lambda: self._show_field_profile('line'))
        form.addRow(self.line_profile_button)
        self.surface_hide_check=QCheckBox('Rectangle hide (through depth)')
        self.surface_hide_check.setToolTip('Drag a rectangle on the canvas to hide every isosurface portion inside it, through the full depth. Atoms, bonds and source grids are unchanged. Esc exits; Ctrl+Z undoes the last hide.')
        self.surface_hide_check.toggled.connect(self._set_surface_hide)
        form.addRow(self.surface_hide_check)
        self.surface_hide_undo=QPushButton('Undo last surface hide')
        self.surface_hide_undo.clicked.connect(self._undo_surface_hide)
        self.surface_hide_restore=QPushButton('Restore all hidden surfaces')
        self.surface_hide_restore.clicked.connect(self._restore_surfaces)
        hide_buttons=QVBoxLayout();hide_buttons.addWidget(self.surface_hide_undo)
        hide_buttons.addWidget(self.surface_hide_restore);hide_buttons.addStretch(1)
        form.addRow(hide_buttons)
        self.field_export_button=QPushButton('Export active field CUBE…')
        self.field_export_button.clicked.connect(self._export_active_field);form.addRow(self.field_export_button)

    def _set_surface_option(self,option,value):
        self._set_option(option,value)
        # Display settings remain editable before any structure is loaded.
        self._refresh_isosurface_style_controls()

    def _set_surface_hide(self,enabled):
        if enabled:
            self._pending_paste=None
            box=getattr(self,'box_select_action',None)
            if box is not None:box.setChecked(False)
        vtk=getattr(self,'vtk',None)
        box=getattr(self,'box_select_action',None)
        if vtk is not None and hasattr(vtk,'set_box_selection'):
            vtk.set_box_selection(bool(enabled or (box is not None and box.isChecked())))
        if enabled and hasattr(self,'statusBar'):
            self.statusBar().showMessage('Drag to hide isosurfaces through the full depth. Esc exits; Ctrl+Z undoes the last hide.',10000)

    def _surface_rectangle_selected(self,x1,y1,x2,y2):
        if not self.surface_hide_check.isChecked():return False
        if self.doc is None or self.doc.volume is None or self.renderer is None:return True
        if not self.renderer.field_actors:return True
        # Clicking without a real drag must never erase a strip or change atoms.
        if abs(x2-x1)<2 or abs(y2-y1)<2:return True
        from .interaction import vtk_display_from_qt
        from .surface_erase import rectangle_hidden_region,validate_hidden_regions
        vw,vh=self.vtk.GetRenderWindow().GetSize()
        a=vtk_display_from_qt(x1,y1,self.vtk.width(),self.vtk.height(),vw,vh)
        b=vtk_display_from_qt(x2,y2,self.vtk.width(),self.vtk.height(),vw,vh)
        try:
            region=rectangle_hidden_region(self.scene,(*a,*b),
                rotation=self.renderer.display_rotation,translation=self.renderer.display_translation)
            regions=validate_hidden_regions([*getattr(self.render_options,'volume_hidden_regions',[]),region])
        except ValueError as exc:
            QMessageBox.warning(self,'Cannot hide isosurface region',str(exc));return True
        record_edit(self, ('surface_hide', self.current_doc, self.render_options.volume_hidden_regions))
        self._set_option('volume_hidden_regions',regions)
        if hasattr(self,'statusBar'):
            self.statusBar().showMessage('Isosurface region hidden through depth. Ctrl+Z or Undo last surface hide restores it.',6000)
        return True

    def _undo_surface_hide(self):
        self._step_edit_history(surfaces_only=True)

    def _restore_surfaces(self):
        if self.doc is not None and self.render_options.volume_hidden_regions:
            record_edit(self, ('surface_hide', self.current_doc, self.render_options.volume_hidden_regions))
            self._set_option('volume_hidden_regions',[])

    def _pick_surface_color(self, option):
        from PySide6.QtGui import QColor
        color=QColorDialog.getColor(QColor(getattr(self.render_options,option)),self,'Isosurface color')
        if color.isValid():self._set_surface_option(option,color.name())

    def _edit_surface_layers(self):
        from copy import deepcopy
        from .isosurface_dialog import IsosurfaceLayersDialog
        from .surface_rendering import update_mapping_colors
        fields=[] if self.doc is None else self.doc.volumes
        active=next((i for i,v in enumerate(fields) if v is self.doc.volume),-1) if self.doc else -1
        document=self.doc;options=self.render_options
        original=deepcopy(options.volume_surfaces)
        def preview(layers):
            if self.doc is not document or self.render_options is not options:return
            previous=options.volume_surfaces
            renderer=getattr(self,'renderer',None)
            if renderer is not None and update_mapping_colors(renderer,previous,layers):
                options.volume_surfaces=deepcopy(layers)
                self.vtk.GetRenderWindow().Render()
                self._refresh_isosurface_style_controls()
            else:self._set_surface_option('volume_surfaces',layers)
        dialog=IsosurfaceLayersDialog(options,self,fields=fields,active_index=active,preview=preview)
        accepted=False
        try:
            accepted=dialog.exec()==QDialog.DialogCode.Accepted
            if accepted:preview(dialog.layers)
        finally:
            if not accepted:
                options.volume_surfaces=original
                if self.doc is document and self.render_options is options:
                    self._set_surface_option('volume_surfaces',original)
            from shiboken6 import isValid
            if isValid(dialog):dialog.deleteLater()

    def _import_field_file(self):
        from pathlib import Path
        from .dialog_policy import QFileDialog
        from .formats import load_document
        from .field_mapping import prepare_field_attachment
        doc=self.doc;frame=getattr(self,'frame',None)
        if doc is None or frame is None:return
        path,_=QFileDialog.getOpenFileName(self,'Import scalar field for overlay / ESP',str(doc.path.parent),
            'Scalar grids (*.xsf *.XSF *.cube *.cub CHGCAR* CHG PARCHG* ELFCAR* LOCPOT* AECCAR*);;All files (*)')
        if not path:return
        def prepare():
            incoming=load_document(Path(path))
            return prepare_field_attachment(doc,frame,incoming)
        try:added=run_data_task(self,'Importing scalar fields',prepare,cancellable=True)
        except LoadCancelled:return
        except Exception as exc:
            QMessageBox.warning(self,'Cannot attach scalar field',str(exc));return
        first=doc.volume is None
        doc.volumes.extend(added)
        if first:doc.volume=added[0]
        self.refresh_scene()
        if first and hasattr(self,'reset_camera'):self.reset_camera()
        self.statusBar().showMessage(f'Added {len(added)} field(s). Choose Surface layers / ESP color mapping to overlay or map them.',10000)

    def _show_field_slice(self):
        if self.doc is None or self.doc.volume is None:return
        from .field_slice_dialog import FieldSliceDialog
        return self._show_analysis_window(FieldSliceDialog(self.doc.volume,self))

    def _show_field_profile(self, mode):
        if self.doc is None or self.doc.volume is None:
            return
        frame = getattr(self, 'frame', None)
        if mode == 'line' and (frame is None or not frame.symbols):
            return
        from .field_profile_dialog import FieldProfileDialog
        from .boundary_selection import selected_images
        volume, doc = self.doc.volume, self.doc

        def picks():
            if self.doc is not doc or self.frame is not frame or self.doc.volume is not volume:
                raise ValueError('Return to the original structure, frame and dataset to select atoms.')
            return selected_images(self)

        dialog = FieldProfileDialog(volume, frame, mode, self, source=doc.path,
                                    fitted=getattr(self, '_plane_fit', None), picks=picks)
        return self._show_analysis_window(dialog)

    def _field_arithmetic(self):
        from .field_arithmetic_dialog import FieldArithmeticDialog
        from .field_arithmetic import append_field_result
        doc, frame = self.doc, getattr(self,'frame',None)
        if doc is None or doc.volume is None or frame is None:return
        timers=[]
        source_vibration=self._active_vibration
        for name in ('playback','vibration_timer'):
            timer=getattr(self,name,None)
            if timer is not None and timer.isActive():timers.append(timer);timer.stop()
        dialog=None
        try:
            dialog=FieldArithmeticDialog(self.documents,doc,frame,self)
            if dialog.exec()!=QDialog.DialogCode.Accepted or dialog.result is None:return
            if self.doc is not doc or self.frame is not frame:
                raise ValueError('The current document/frame changed. Reopen field arithmetic and calculate again.')
            append_field_result(doc,dialog.result,expected_active=dialog.expected_active)
            self.refresh_scene()
            self.statusBar().showMessage('Added and selected '+dialog.result.label+
                '. Existing custom layers retain their dataset selections.',10000)
        except ValueError as exc:
            QMessageBox.warning(self,'Could not add field result',str(exc))
        finally:
            if dialog is not None:dialog.deleteLater()
            if (not getattr(self,'_closing',False) and self.doc is doc and self.frame is frame
                    and self._active_vibration==source_vibration):
                for timer in timers:timer.start()

    def _export_active_field(self):
        if self.doc is None or self.doc.volume is None:return
        from .field_export import export_active_field_dialog
        export_active_field_dialog(self)

    def _refresh_isosurface_style_controls(self):
        opts=self.render_options;custom=bool(opts.volume_surfaces)
        states=((self.negative_independent,'setChecked',opts.volume_independent_negative),
                (self.negative_iso,'setValue',opts.volume_negative_iso),
                (self.negative_opacity_independent,'setChecked',opts.volume_independent_opacity),
                (self.negative_opacity,'setValue',opts.volume_negative_opacity),
                (self.surface_style,'setCurrentText',opts.volume_representation),
                (self.surface_line_width,'setValue',opts.volume_line_width),
                (self.surface_smooth,'setChecked',opts.volume_smooth_normals))
        for widget,method,value in states:
            with QSignalBlocker(widget):getattr(widget,method)(value)
        for button,color,label in ((self.positive_color,opts.volume_positive_color,'Positive color'),
                                   (self.negative_color,opts.volume_negative_color,'Negative color')):
            set_color_swatch(button, color, label)
        for widget in (self.negative_independent,self.negative_opacity_independent,self.surface_style,
                       self.positive_color,self.negative_color):widget.setEnabled(not custom)
        self.field_signs.setEnabled(True)
        self.negative_iso.setEnabled(not custom and opts.volume_independent_negative)
        self.negative_opacity.setEnabled(not custom and opts.volume_independent_opacity)
        for name in ('iso_spin','opacity_slider','iso_apply_button'):
            widget=getattr(self,name,None)
            if widget is not None:widget.setEnabled(not custom)
        explicit=any(layer.get('dataset',-1)>=0 for layer in opts.volume_surfaces)
        self.layers_note.setText(f'{len(opts.volume_surfaces)} independent layers on '+
            ('selected source fields.' if explicit else 'the active dataset.')+' Basic +/− controls are overridden; None hides every layer.'
            if custom else 'Basic +/− controls active. Add layers to overlay fields or color a surface by ESP.')
        attached=self.doc is not None and self.doc.volume is not None
        self.slice_button.setEnabled(attached);self.field_export_button.setEnabled(attached and bool(self.doc.frames))
        self.average_button.setEnabled(attached)
        frame = getattr(self, 'frame', None) if attached else None
        self.line_profile_button.setEnabled(frame is not None and bool(frame.symbols))
        self.field_arithmetic_button.setEnabled(attached and bool(self.doc.frames))
        self.field_import_button.setEnabled(self.doc is not None and bool(self.doc.frames) and
            not (self.doc.modified and self.doc.volume is None))
        renderer=getattr(self,'renderer',None)
        visible=attached and opts.show_volume and opts.volume_signs!='None'
        if renderer is not None:visible=visible and bool(renderer.field_actors)
        # Stay in hide mode after erasing the final piece, so Ctrl+Z can restore it.
        self.surface_hide_check.setEnabled(visible or self.surface_hide_check.isChecked())
        regions=getattr(opts,'volume_hidden_regions',[])
        self.surface_hide_undo.setEnabled(attached and bool(regions))
        self.surface_hide_restore.setEnabled(attached and bool(regions))
        if (not attached or not opts.show_volume or opts.volume_signs=='None') and self.surface_hide_check.isChecked():
            self.surface_hide_check.setChecked(False)

    def _refresh_field_controls(self):
        doc = self.doc
        volume = None if doc is None else doc.volume
        fields = [] if doc is None else doc.volumes
        if volume is not None and not any(volume is item for item in fields):
            fields.append(volume)
        for item in fields:
            field_reference(doc, item)
        with QSignalBlocker(self.field_combo):
            self.field_combo.clear()
            for i, item in enumerate(fields):
                self.field_combo.addItem(item.label or f'Field {i+1}')
            index = next((i for i, item in enumerate(fields) if item is volume), -1)
            self.field_combo.setCurrentIndex(index)
        self.field_combo.setEnabled(volume is not None)
        with QSignalBlocker(self.field_signs):
            self.field_signs.setCurrentText(self.render_options.volume_signs)
        if volume is None:
            if fields:
                message = 'Fields detached by a structure edit. Undo or reopen to restore.'
            elif doc is not None and 'volumetric field unavailable:' in (doc.note or ''):
                message = doc.note
            else:
                message = 'No volumetric field attached.'
            self.field_note.setText(message)
        else:
            lo, hi = float(volume.data.min()), float(volume.data.max())
            unit = volume.unit or 'source-file units'
            note = f'{volume.data.shape} · {unit}\nRange {lo:.6g} to {hi:.6g}.'
            frame = getattr(self, 'frame', None)
            if frame is not None and frame.info.get('field_atoms_deleted'):
                note += '\nOriginal grid retained after atom deletion. Values were not recalculated.'
            provenance=volume.provenance
            if provenance.get('operation')=='field_arithmetic':
                note+='\nFormula: '+str(provenance.get('formula',''))
                self.field_note.setToolTip('\n'.join(
                    f'{term.get("symbol", "?")} = {term.get("source_path", "")} · '
                    f'{term.get("dataset_label", "Field")} [{term.get("source_unit", "")}]'
                    for term in provenance.get('terms',[])))
            else:self.field_note.setToolTip('')
            from .isosurface_dialog import basic_surface_layers
            layers=self.render_options.volume_surfaces or basic_surface_layers(self.render_options)
            if self.render_options.volume_signs=='None':
                note += '\nIsosurfaces hidden (None); the field remains available for slices.'
            elif not any(layer.get('visible',True) and layer.get('opacity',self.render_options.volume_opacity)>0 and
                       (layer.get('dataset',-1)>=0 or lo <= layer['value'] <= hi) for layer in layers):
                note += '\nNo visible isovalue lies within this field’s range.'
            self.field_note.setText(note)
        wf = None if doc is None else doc.wavefunction
        if wf is not None and (not hasattr(wf, "evaluate_orbital") or not hasattr(wf, "orbitals")):
            wf = None
        wave = None if doc is None else doc.wavecar
        if doc is not self._field_document:
            self._field_document = doc
            view = getattr(self, '_document_views', {}).get(id(doc))
            self._orbital_choice = getattr(view, 'field_orbital', None)
            if self._orbital_choice is None and (wf is not None or wave is not None):
                from .orbital_picker import initial_choice
                self._orbital_choice = initial_choice(wf, wave)
        choice = self._orbital_choice
        self.mo_select.setText('Select band…' if wave is not None else 'Select orbital…')
        self.mo_select.setEnabled(choice is not None)
        self.mo_selected.setText(choice.label(wave) if choice is not None else '')
        enabled = wf is not None and getattr(wf, "can_evaluate", True) and choice is not None and not doc.modified
        self.mo_generate.setEnabled(enabled)
        self.mo_spacing.setEnabled(enabled)
        if wf is not None and not getattr(wf, "can_evaluate", True):
            self.mo_generate.setToolTip(getattr(wf, "unsupported_reason", "Orbital evaluation is unavailable for this basis."))
        elif wf is not None and doc.modified:
            self.mo_generate.setToolTip('Reopen the source before evaluating orbitals: stored coefficients refer to the original geometry.')
        else:
            self.mo_generate.setToolTip('Evaluate the selected stored molecular orbital on a grid.')

        self._refresh_isosurface_style_controls()
        self._refresh_wavecar_controls()

    def _choose_orbital(self):
        document = self.doc
        if document is None or self._orbital_choice is None:
            return
        from .orbital_picker import OrbitalPicker
        dialog = OrbitalPicker(document, self._orbital_choice, self)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted or self.doc is not document:
                return
            self._orbital_choice = dialog.choice()
            view = getattr(self, '_document_views', {}).get(id(document))
            if view is not None:
                view.field_orbital = self._orbital_choice
            self.mo_selected.setText(self._orbital_choice.label(document.wavecar))
            self._wavecar_state_changed()
        finally:
            dialog.deleteLater()

    def _select_field(self, index):
        if self.doc is None or index < 0 or self.doc.volume is None:
            return
        select_field(self.doc, index)
        self.refresh_scene()

    def _generate_orbital_grid(self):
        doc = self.doc
        if doc is None or doc.wavefunction is None or doc.modified:
            return
        if not getattr(doc.wavefunction, "can_evaluate", True): return
        choice = self._orbital_choice
        if choice is None or choice.kpoint is not None: return
        channel, number = choice.spin, choice.number
        first_field = doc.volume is None
        spacing = self.mo_spacing.value()
        try:
            volume = run_data_task(self, 'Evaluating stored molecular orbital',
                lambda: doc.wavefunction.evaluate_orbital(channel, number, spacing=spacing, padding=3.),
                cancellable=True)
        except LoadCancelled:
            return
        except Exception as exc:
            QMessageBox.warning(self, 'Orbital grid unavailable', str(exc)); return
        if not volume.label: volume.label = f'{channel} MO {number}'
        if not volume.unit: volume.unit = 'Bohr⁻³ᐟ² (orbital amplitude)'
        doc.volumes.append(volume); field_reference(doc, volume)
        doc.volume = volume
        self.refresh_scene()
        if first_field and hasattr(self, "reset_camera"): self.reset_camera()

    def _build_wavecar_controls(self, form):
        self.wavecar_group = QGroupBox('VASP WAVECAR pseudo-wavefunction')
        layout = QFormLayout(self.wavecar_group)
        self.wavecar_kind = PanelComboBox()
        self.wavecar_kind.addItem('Single-band density |ψ|²', 'density')
        self.wavecar_kind.addItem('Real part Re ψ', 'real')
        self.wavecar_kind.addItem('Imaginary part Im ψ', 'imag')
        layout.addRow('Field', self.wavecar_kind)
        self.wavecar_state = QLabel(); self.wavecar_state.setWordWrap(True); layout.addRow(self.wavecar_state)
        self.wavecar_warning = QLabel(
            'Stored pseudo-wavefunction only; PAW augmentation is absent. '
            'Single-band |ψ|² is not the total CHGCAR density. Real/imaginary parts '
            'depend on the arbitrary wavefunction phase and may not be periodic '
            'at nonzero k. Gamma-only half-storage and spinor/SOC layouts are rejected.')
        self.wavecar_warning.setWordWrap(True); layout.addRow(self.wavecar_warning)
        self.wavecar_generate = QPushButton('Reconstruct WAVECAR field')
        self.wavecar_generate.clicked.connect(self._generate_wavecar_grid); layout.addRow(self.wavecar_generate)
        self.wavecar_group.hide(); form.addRow(self.wavecar_group)

    def _refresh_wavecar_controls(self):
        doc = self.doc
        wave = None if doc is None else getattr(doc, 'wavecar', None)
        self.wavecar_group.setVisible(wave is not None)
        if wave is None:
            self.wavecar_generate.setEnabled(False)
            return
        self.wavecar_generate.setEnabled(bool(doc.frames) and not doc.modified and wave.path.is_file() and bool(getattr(wave, "reconstruction_supported", False)))
        if not getattr(wave, 'reconstruction_supported', False):
            self.wavecar_generate.setToolTip(getattr(wave, 'reconstruction_reason', 'Reconstruction has not been validated for this file.'))
        elif not wave.path.is_file():
            self.wavecar_generate.setToolTip('Original WAVECAR unavailable. Reopen the binary source; projects contain metadata only.')
        elif doc.modified:
            self.wavecar_generate.setToolTip('Reopen the original source before reconstruction; the structure has been edited.')
        elif not doc.frames:
            self.wavecar_generate.setToolTip('Right-click this WAVECAR in Data and choose Associate periodic structure…')
        else:
            self.wavecar_generate.setToolTip('Reconstruct the selected stored state on an FFT grid. Unsupported layouts are checked before display.')
        self._wavecar_state_changed()

    def _wavecar_state_changed(self, *_):
        wave = None if self.doc is None else getattr(self.doc, 'wavecar', None)
        choice = self._orbital_choice
        if wave is None or choice is None or choice.kpoint is None:
            self.wavecar_state.setText(''); return
        spin, kpoint, band = choice.spin, choice.kpoint, choice.number - 1
        raw = wave.occupations[spin,kpoint,band]
        factor = wave.occupation_factor
        occupation = ('band occupation unavailable for unverified layout' if factor is None
                      else f'occupation {raw*factor:.6g} e')
        self.wavecar_state.setText(
            f'Energy {wave.energies[spin,kpoint,band]:.8g} eV · '
            f'{occupation} · raw weight {raw:.6g}\n'
            f'{wave.ncoeff[spin,kpoint]:,} stored coefficients; '
            f'ENCUT {wave.encut_ev:g} eV.' +
            ('\nReconstruction unavailable: '+getattr(wave, 'reconstruction_reason', 'layout not validated')
             if not getattr(wave, 'reconstruction_supported', False) else ''))

    def _generate_wavecar_grid(self):
        doc = self.doc
        wave = None if doc is None else getattr(doc, 'wavecar', None)
        if wave is None or doc.modified or not doc.frames or not getattr(wave, "reconstruction_supported", False):
            return
        first_field = doc.volume is None
        choice = self._orbital_choice
        if choice is None or choice.kpoint is None: return
        spin, kpoint, band = choice.spin, choice.kpoint, choice.number - 1
        kind = self.wavecar_kind.currentData()
        try:
            volume = run_data_task(self, 'Reconstructing WAVECAR pseudo-wavefunction',
                lambda: wave.volume(spin=spin, kpoint=kpoint, band=band, kind=kind), cancellable=True)
        except LoadCancelled:
            return
        except Exception as exc:
            QMessageBox.warning(self, 'WAVECAR field unavailable', str(exc)); return
        if not volume.label:
            volume.label = f'{wave.channel_label(spin)} · k {kpoint+1} · band {band+1} · {kind}'
        if not volume.unit:
            volume.unit = 'Å⁻³ (single-band pseudo-density)' if kind == 'density' else 'Å⁻³ᐟ² (pseudo-wavefunction amplitude)'
        doc.volumes.append(volume); doc.volume = volume
        self.refresh_scene()
        if first_field and hasattr(self, "reset_camera"): self.reset_camera()
