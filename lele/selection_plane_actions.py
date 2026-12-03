"""Selection-plane controls. Geometry is loaded only when a frame is available."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QGroupBox, QLabel, QPushButton, QVBoxLayout


class SelectionPlaneActions:
    def _build_selection_plane_controls(self, edit_outer):
        plane_group = QGroupBox('Best-fit selection plane')
        plane_layout = QVBoxLayout(plane_group)
        self.keep_plane_check = QCheckBox('Keep plane after deselection')
        self.keep_plane_check.setToolTip(
            'Freeze this fit in the current frame. A successful new fit replaces it. '
            'Uncheck to resume clearing the plane when the selection changes.')
        self.keep_plane_check.toggled.connect(self._keep_selection_plane)
        plane_layout.addWidget(self.keep_plane_check)
        self.fit_plane_btn = QPushButton('Fit selected plane')
        self.fit_plane_btn.setEnabled(False)
        self.fit_plane_btn.clicked.connect(self.fit_selected_plane)
        plane_layout.addWidget(self.fit_plane_btn)
        self.show_plane_check = QCheckBox('Show fitted plane')
        self.show_plane_check.setChecked(True)
        self.show_plane_check.toggled.connect(lambda _checked: self.refresh_scene())
        self.show_plane_check.setEnabled(False)
        plane_layout.addWidget(self.show_plane_check)
        self.clear_plane_btn = QPushButton('Clear fitted plane')
        self.clear_plane_btn.setEnabled(False)
        self.clear_plane_btn.setToolTip('Remove only this fit and its field slice from the current frame.')
        self.clear_plane_btn.clicked.connect(self.clear_fitted_plane)
        plane_layout.addWidget(self.clear_plane_btn)
        from .plane_field_controls import PlaneFieldControls
        self.fitted_plane_controls = PlaneFieldControls(include_opacity=True)
        self.fitted_plane_controls.set_values(self.render_options.fitted_plane_style)
        self.fitted_plane_controls.valuesChanged.connect(self._set_fitted_plane_style)
        plane_layout.addWidget(self.fitted_plane_controls)
        self.plane_images_check = QCheckBox('Use nearest periodic images')
        self.plane_images_check.setChecked(True)
        self.plane_images_check.setToolTip(
            'Fit nearest images around the first selected atom. Uncheck to use the displayed coordinates.')
        self.plane_images_check.toggled.connect(lambda _checked: self.refresh_scene())
        plane_layout.addWidget(self.plane_images_check)
        self.plane_label = QLabel('Select at least three non-collinear atoms.')
        self.plane_label.setWordWrap(True)
        self.plane_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        plane_layout.addWidget(self.plane_label)
        self.plane_zero_check = QCheckBox('Place fitted plane at z = 0')
        self.plane_zero_check.setChecked(True)
        plane_layout.addWidget(self.plane_zero_check)
        self.plane_align_btn = QPushButton('Align fitted plane to XY')
        self.plane_align_btn.setEnabled(False)
        self.plane_align_btn.clicked.connect(self.align_selected_plane)
        plane_layout.addWidget(self.plane_align_btn)
        plane_help = QLabel(
            'Rotate the complete structure, cell and attached grid.\n'
            'Atomic deviations from the plane are preserved. Ctrl+Z to undo.')
        plane_help.setWordWrap(True)
        plane_layout.addWidget(plane_help)
        edit_outer.addWidget(plane_group)

    def _update_fitted_plane(self):
        """Restore this frame's fixed plane or validate the selection-dependent fit."""
        frame = self.frame
        has_periodic_cell = False
        if frame is not None:
            from .periodic_geometry import periodic_basis
            has_periodic_cell = periodic_basis(frame) is not None
        self.plane_images_check.setEnabled(has_periodic_cell)
        can_fit = frame is not None and len(self.selection) >= 3 and self._active_vibration is None
        self.fit_plane_btn.setEnabled(can_fit)
        if self._plane_fit is not None or (frame is not None and 'pinned_selection_plane' in frame.info):
            from .fitted_plane import current_fit
            self._plane_fit, self._plane_context = current_fit(
                frame, self._plane_fit, self._plane_context, self.selection, self.plane_images_check.isChecked())
        text = 'Select at least three non-collinear atoms.'
        if can_fit:
            text = 'Click Fit selected plane to create a plane.'
        if self._plane_fit is not None:
            plane = self._plane_fit
            nx, ny, nz = plane.normal
            offset = -float(plane.normal @ plane.center)
            fixed = self._plane_context is None
            if fixed:
                with QSignalBlocker(self.keep_plane_check):
                    self.keep_plane_check.setChecked(True)
            text = (('Fixed in this frame\n' if fixed else '') +
                    f'{len(plane.indices)} atoms · least-squares plane\n'
                    f'{nx:+.5f} x {ny:+.5f} y {nz:+.5f} z {offset:+.5f} = 0\n'
                    f'RMS distance {plane.rms:.5f} Å · max {plane.max_distance:.5f} Å')
        self.plane_label.setText(text)
        self.plane_align_btn.setEnabled(self._plane_fit is not None)
        self.clear_plane_btn.setEnabled(self._plane_fit is not None)
        self.show_plane_check.setEnabled(self._plane_fit is not None)
        if self.renderer is not None:
            self.renderer.fitted_plane = self._plane_fit if self.show_plane_check.isChecked() else None

    def _remember_plane(self, fit):
        from .fitted_plane import remember_fit
        self._plane_fit = fit
        self._plane_context = remember_fit(self.frame, fit, self.selection,
            self.plane_images_check.isChecked(), self.keep_plane_check.isChecked())

    def _keep_selection_plane(self, _checked):
        if self.frame is not None and self._plane_fit is not None:
            self._remember_plane(self._plane_fit)
            self.refresh_scene()

    def clear_fitted_plane(self):
        if self.frame is not None:
            from .fitted_plane import PIN
            self.frame.info.pop(PIN, None)
            self._plane_fit = self._plane_context = None
            self.refresh_scene()

    def _fit_selected_plane(self):
        from .selection_geometry import fit_selection_plane
        self._remember_plane(fit_selection_plane(
            self.frame, self.selection, nearest_images=self.plane_images_check.isChecked()))

    def _set_fitted_plane_style(self, values):
        from .plane_field import validate_plane_style
        try:
            style = validate_plane_style(values)
        except (ValueError, TypeError) as exc:
            self.statusBar().showMessage(str(exc), 6000)
            return
        self.render_options.fitted_plane_style = style
        if self.frame is not None:self.refresh_scene()

    def fit_selected_plane(self):
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or len(self.selection) < 3:
            return
        try:
            self._fit_selected_plane()
        except ValueError as exc:
            self.refresh_scene()
            suffix = ' Previous fit retained.' if self._plane_fit is not None else ''
            self.plane_label.setText(str(exc) + suffix)
            return
        with QSignalBlocker(self.show_plane_check):
            self.show_plane_check.setChecked(True)
        self.refresh_scene()

    def align_selected_plane(self):
        if not self._geometry_edit_allowed():
            return
        self._update_fitted_plane()
        if self._plane_fit is None:
            return
        from .selection_geometry import align_plane_to_xy
        self._record_undo()
        from .fitted_plane import transformed_fit
        rotation, translation = align_plane_to_xy(self.frame, self._plane_fit,
            place_at_zero=self.plane_zero_check.isChecked(), volume=self.doc.volume)
        self._remember_plane(transformed_fit(self._plane_fit, rotation, translation))
        self._fragment_gesture = None
        self.doc.modified = True
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage(
            'Fitted plane aligned to XY; complete structure and cell rotated. Ctrl+Z to undo.', 6000)
