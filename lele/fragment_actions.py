"""Fragment selection, mirror operations and interactive rigid transformations."""


class FragmentActions:
    def select_connected_fragment(self):
        """Select a complete fragment, building editable periodic images if needed."""
        if self.frame is None or not self.selection:
            self.statusBar().showMessage('Select an atom before selecting its fragment.', 3500)
            return
        from .periodic_geometry import periodic_basis, periodic_fragment
        from .fragment import selected_fragments
        if periodic_basis(self.frame) is not None:
            try:
                preview = periodic_fragment(self.frame, self.selection,
                                            self.renderer.options.bond_cutoff)
                if preview.extra_tiles:
                    if not self._geometry_edit_allowed():
                        return
                    from .supercell import make_fragment_supercell
                    expanded, selection = make_fragment_supercell(
                        self.frame, preview, bond_cutoff=self.renderer.options.bond_cutoff)
            except ValueError as exc:
                self.renderer.periodic_preview = None
                from .dialog_policy import QMessageBox
                QMessageBox.information(self, 'Periodic fragment', str(exc))
                return
            if preview.extra_tiles:
                self.playback.stop()
                self.play_btn.setText('Play')
                self._record_undo()
                self.doc.frames[self.frame_index] = expanded
                self.doc.volume = None
                self.doc.modified = True
                self.selection = selection
                self._fragment_gesture = None
                self.change_frame(self.frame_index, reset_camera=True)
                repeats = ' × '.join(str(n) for n in preview.supercell_extent)
                self.statusBar().showMessage(
                    f'Built {repeats} supercell: {len(expanded.symbols)} atoms; '
                    f'selected {len(selection)} connected atoms. '
                    'Coordinates and Ctrl+I include all new atoms. Ctrl+Z to undo.', 8000)
                return
            self.selection = preview.indices
            self.renderer.periodic_preview = None
            self._sync_selection_to_table()
            self.refresh_scene()
            self.statusBar().showMessage(
                f'Selected {len(preview.indices)} connected atoms.', 6000)
        else:
            fragment = selected_fragments(self.frame, self.selection,
                                          self.renderer.options.bond_cutoff)
            self.selection = fragment
            self.renderer.periodic_preview = None
            self._sync_selection_to_table()
            self.refresh_scene()
            self.statusBar().showMessage(
                f'Selected {len(fragment)} atoms in connected fragment(s).', 3500)

    def mirror_selected_fragment(self):
        if not self.selection or self.frame is None or not self._geometry_edit_allowed():
            return
        from .boundary_selection import selected_images
        from PySide6.QtWidgets import QDialogButtonBox, QFormLayout, QLabel
        from .dialog_policy import QDialog, QMessageBox
        from .panel_controls import PanelComboBox
        from .fragment import mirrored_coordinate
        frame = self.frame
        images = selected_images(self)
        self.playback.stop()
        self.play_btn.setText('Play')
        dialog = QDialog(self)
        dialog.setWindowTitle('Mirror selected fragment')
        form = QFormLayout(dialog)
        form.addRow(QLabel(f'{len(self.selection)} selected atoms'))
        plane = PanelComboBox()
        plane.addItems(['YZ (reflect X)', 'XZ (reflect Y)', 'XY (reflect Z)'])
        form.addRow('Mirror plane', plane)
        center = PanelComboBox()
        center.addItems(['Center of selected atoms', 'Cartesian origin'])
        form.addRow('Plane passes through', center)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Mirror')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        try:
            if (dialog.exec() != QDialog.DialogCode.Accepted or self.frame is not frame
                    or images != selected_images(self) or not self._geometry_edit_allowed()):
                return
            axis = plane.currentIndex()
            try:
                indices, values = mirrored_coordinate(frame, images, axis, through_origin=center.currentIndex() == 1)
            except ValueError as exc:
                QMessageBox.warning(self, 'Mirror selected fragment', str(exc))
                return
            import numpy as np
            if np.array_equal(values, frame.positions[indices, axis]):
                self.statusBar().showMessage('All selected atoms already lie in the mirror plane.', 5000)
                return
            self._record_undo()
            frame.positions[indices, axis] = values
            self.doc.modified = True
            self._refresh_after_geometry_edit()
            self.statusBar().showMessage(f'Mirrored {len(indices)} atoms. Ctrl+Z to undo.', 5000)
        finally:
            dialog.deleteLater()

    def _fragment_begin(self, kind, x, y):
        """Freeze the graph component for this gesture; never grow it mid-drag."""
        old = self._fragment_gesture
        if old is not None and old.get('preview') is not None:
            old['preview'].close()
        self._fragment_gesture = None
        if self._begin_annotation_gesture(kind, x, y):return
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or not self.selection:
            self.statusBar().showMessage('Select an atom before Alt+dragging its fragment.', 3500)
            return
        from .fragment import selected_fragments
        indices = (list(self.renderer.periodic_preview.indices)
                   if getattr(self.renderer, "periodic_preview", None) is not None else
                   selected_fragments(self.frame, self.selection,
                                      self.renderer.options.bond_cutoff))
        if not indices:
            return
        import numpy as np
        pivot = np.mean(self.frame.positions[indices], axis=0)
        self._fragment_gesture = {'kind': kind, 'indices': indices,
                                  'pivot': pivot, 'edited': False}

    def _fragment_move(self, kind, dx, dy):
        if self._move_annotation_gesture(kind, dx, dy):return
        state = self._fragment_gesture
        if state is None or kind != state['kind'] or (abs(dx) + abs(dy)) < 1e-10:
            return
        if kind == 'roll' and abs(dx) < 1e-10:
            return
        from .fragment import (screen_translation, apply_fragment_translation,
                               screen_rotation, apply_fragment_rotation)
        if not state['edited']:
            self._record_undo()
            state['edited'] = True
            self.selection = list(state['indices'])
            if kind == 'pan':
                self._sync_selection_to_table()
                from .fragment_preview import start_fragment_pan_preview
                state['preview'] = start_fragment_pan_preview(self.renderer, self.frame, state['indices'])
            else:
                from .fragment_preview import start_fragment_rotation_preview
                state['preview'] = start_fragment_rotation_preview(self.renderer, self.frame, state['indices'])
            self.renderer.periodic_preview = None
        camera = self.scene.GetActiveCamera()
        if kind == 'pan':
            offset = screen_translation(camera, dx, dy, self.vtk.height(), state['pivot'])
            apply_fragment_translation(self.frame, state['indices'], offset)
            state['pivot'] += offset
            if state.get('preview') is not None and not state['preview'].closed:
                state['preview'].translate(offset)
        else:
            R = screen_rotation(camera, kind, dx, dy)
            apply_fragment_rotation(self.frame, state['indices'], R, state['pivot'])
        self.doc.modified = True
        if kind != 'pan':
            from .fragment_preview import queue_fragment_rotation
            queue_fragment_rotation(self, state)
        elif state.get('preview') is not None and not state['preview'].closed:
            self.scene.ResetCameraClippingRange()
            self.vtk.GetRenderWindow().Render()
        else:
            self.refresh_scene()

    def _fragment_end(self, kind):
        if self._end_annotation_gesture(kind):return
        state = self._fragment_gesture
        self._fragment_gesture = None
        if state is not None and state.get('preview') is not None:
            state['preview'].close()
        if state is None or not state['edited']:
            return
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage(
            f'Alt+{kind}: changed {len(state["indices"])} fragment atoms; '
            'other atoms and cell were not moved. Ctrl+Z to undo.', 5000)
