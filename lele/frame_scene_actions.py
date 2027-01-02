"""Synchronize navigation and draw the same captured document/frame on the canvas."""
from PySide6.QtCore import QSignalBlocker

from .frame_scene import FrameSceneState
from .operations import gui_operation


class FrameSceneActions:
    @gui_operation('Preparing structure frame', defer=True)
    def change_frame(self, index, *, switch_doc=None, reset_camera=False):
        if switch_doc not in (None, self.current_doc) or index != self.frame_index:
            self._end_atom_placement()
        self._pending_paste = None
        target = self.current_doc if switch_doc is None else switch_doc
        if target >= 0:
            self._activate_document(target)
        self._energy_only_context = None
        self._leave_vibration()
        doc = self.doc
        if doc is None:
            return
        if not doc.frames:
            self._show_results_only()
            return
        self._show_structure_canvas()
        self.frame_index = max(0, min(int(index), len(doc.frames) - 1))
        self.renderer.periodic_preview = None
        state = FrameSceneState.capture(self, reset_camera)
        self.selection = list(state.selection)
        self._sync_frame_navigation(state)
        if not self._refresh_frame_scene(state):
            return
        self._refresh_coordinates()
        self._sync_selection_to_table()
        self._refresh_info()
        self._update_gif_action()
        self._refresh_frame_tree_label()

    def _sync_frame_navigation(self, state):
        from .chemical_analysis import known_net_charge
        # Keep keyboard navigation, playback, spinbox and mouse clicks in sync.
        sequence = self._navigation_indices()
        head = self.files_tree.topLevelItem(self.current_doc)
        if head is not None:
            from .workflow_ui import frame_tree_item
            target = frame_tree_item(self, self.current_doc, sequence, state.index, head) if head.isExpanded() else head
            if target is not None and self.files_tree.currentItem() is not target:
                self._ignore_tree = True
                try:
                    self.files_tree.setCurrentItem(target)
                finally:
                    self._ignore_tree = False
        frame = state.frame
        with QSignalBlocker(self.charge_spin):
            self.charge_spin.setValue(known_net_charge(frame) or 0)
        self.charge_spin.setEnabled(True)
        number = sequence.index(state.index) + 1
        with QSignalBlocker(self.frame_spin):
            self.frame_spin.setRange(1, len(sequence))
            self.frame_spin.setValue(number)
        self.frame_slider.sync(sequence, number)
        self.frame_count_label.setText(f'{number} / {len(sequence)}')
        self.frame_count_label.setToolTip(frame.info.get('series_label','Current stage / trajectory'))
        from .core import valid_lattice
        has_cell = valid_lattice(frame) or any(frame.info.get('neb_display_pbc', ()))
        self.coordinate_axes.basis.buttons['abc'].setEnabled(has_cell)
        if not has_cell and self.render_options.axes_basis == 'abc':
            self.render_options.axes_basis = 'XYZ'
            self.coordinate_axes.basis.set_value('XYZ')
        self._set_frame_controls_enabled(len(sequence) > 1)
        self.play_btn.setEnabled(len(sequence) > 1)

    @gui_operation('Updating structure view', defer=True)
    def refresh_scene(self, reset_camera=False):
        self._ensure_workspace()
        self._ensure_field_panel()
        self._refresh_frame_scene(FrameSceneState.capture(self, reset_camera))

    @gui_operation('Updating atom selection', defer=True)
    def _refresh_selection_scene(self):
        """Only explicit selection commands may reuse a completed scene."""
        state = FrameSceneState.capture(self)
        renderer = self.renderer
        previous = getattr(renderer, '_selection_base', None)
        if (previous is None or not previous.is_current(self)
                or renderer.source_frame is not state.frame
                or state.vibration is not None or state.options.bond_lengths
                or renderer.periodic_preview is not None or renderer.measured_segment is not None
                or getattr(self, '_statistics_pair', None) is not None
                or self._plane_fit is not None or 'pinned_selection_plane' in state.frame.info
                or getattr(self, '_rotation_preview', None) is not None
                or getattr(renderer, '_fragment_pan_preview', None) is not None
                or renderer._fragment_rotation_preview is not None
                or state.camera.saved is not None or state.camera.fit_new_document):
            self.refresh_scene()
            return
        self._refresh_frame_scene(state, selection_only=True)

    def _refresh_frame_scene(self, state, *, selection_only=False):
        if not state.is_current(self):
            return False
        # A nested refresh can select the same frame with a different selection or camera.
        token = self._scene_refresh_token = object()
        from .window_menus import update_commands
        update_commands(self)
        from .camera_views import refresh_crystal_view_actions, rotation_lattice_axes
        has_lattice = refresh_crystal_view_actions(self)
        self.rotation_controls.set_available(state.frame is not None,
                                             ('a', 'b', 'c') if has_lattice else rotation_lattice_axes(state.frame))
        self._refresh_trajectory_controls()
        self._refresh_field_controls()
        self._prepare_analysis_scene(state)
        self._update_fitted_plane()
        if state.frame is None:
            self._refresh_result_properties()
            self._refresh_atom_panel()
            self._refresh_crystal_controls()
            self._sync_annotations()
            return self._scene_refresh_token is token
        self.renderer.options = state.options
        self._refresh_properties()
        if self._scene_refresh_token is not token or not state.is_current(self):
            return False
        if selection_only:
            self.renderer.replace_highlights(state.selection, state.image_positions)
        else:
            self._draw_scene_geometry(state)
        self._refresh_isosurface_style_controls()
        if self.renderer.field_warnings:
            self.field_note.setText(self.field_note.text()+'\n'+'\n'.join(dict.fromkeys(self.renderer.field_warnings)))
        self._sync_annotations()
        if self._scene_refresh_token is not token or not state.is_current(self):
            return False
        self._apply_document_camera(request=state.camera)
        self._refresh_crystal_controls()
        if not selection_only:
            self._sync_corner_axes()
        self.vtk.GetRenderWindow().Render()
        self._refresh_measurement()
        if selection_only and self._atom_panel._frame is state.frame:
            from .boundary_selection import appearance_images
            self._atom_panel.set_selection(state.selection, image_picks=appearance_images(self))
        else:
            self._refresh_atom_panel()
        current = self._scene_refresh_token is token and state.is_current(self)
        if (current and not selection_only and state.vibration is None
                and self.renderer.periodic_preview is None and not state.options.bond_lengths
                and self.renderer.measured_segment is None and self.renderer.fitted_plane is None
                and getattr(self, '_rotation_preview', None) is None):
            self.renderer._selection_base = state
        return current

    def _draw_scene_geometry(self, state):
        analysis = getattr(self, '_bond_order_dialog', None)
        self.renderer.bond_order_rows = analysis.canvas_rows(state) if analysis else []
        self.renderer.selected = list(state.selection)
        self.renderer.selected_image_positions = None if state.image_positions is None else list(state.image_positions)
        self.renderer.measured_segment = None
        pair = getattr(self, '_statistics_pair', None)
        if pair is not None:
            frame, images = pair
            if (state.frame is frame and tuple(dict.fromkeys(i.index for i in images)) == state.selection and
                    (not any(frame.pbc) or tuple(self._selected_atom_images or ()) == images)):
                self.renderer.measured_segment = tuple(i.position(frame) for i in images)
            else:
                self._statistics_pair = None
        if state.vibration is not None:
            from .core import visible_bonds
            self.renderer.fixed_bonds = visible_bonds(state.frame, state.options.bond_cutoff)
            self.renderer.set_scene(self._vibration_preview(), None, reset_camera=False)
        else:
            self.renderer.fixed_bonds = None
            scene_frame = state.frame
            preview = getattr(self, '_rotation_preview', None)
            if preview is not None:
                scene_frame = preview.frame_for_scene(scene_frame)
            from .boundary import BoundaryRangeError
            from .lattice_tiles import ONE_CELL
            try:
                self.renderer.set_scene(scene_frame, state.document.volume, reset_camera=False, volumes=state.document.volumes)
            except BoundaryRangeError as exc:
                if state.options.boundary_bounds == ONE_CELL:
                    raise
                state.options.boundary_bounds = ONE_CELL
                if hasattr(self, '_boundary_panel'):
                    self.boundary_panel.set_values(ONE_CELL)
                self.renderer.set_scene(scene_frame, state.document.volume, reset_camera=False, volumes=state.document.volumes)
                self.statusBar().showMessage(f'Showing one cell. {exc}', 7000)
