"""Session-local camera and display settings for each open document.

This module stays Qt-only until a camera is actually available after preload.
"""
from copy import deepcopy
from .view_location import ViewLocation
from .document_display import DocumentView, new_document_view
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QAbstractButton


class DocumentViewActions:
    def apply_to_all(self):
        from .apply_display import apply_to_all
        return apply_to_all(self)

    def _init_document_views(self):
        self._document_views = {}
        self._document_labels = {}
        self._view_document = None
        self._scene_document = None
        self._pending_view_camera = None
        self._view_fit_pending = False

        vibration = self.vibration_controls
        self._view_controls = {
            'amplitude': vibration.amplitude, 'speed': vibration.speed, 'arrow_length': vibration.arrow_length,
            'arrows': vibration.arrows_check, 'selected_arrows': vibration.selected_arrows_check,
            'fps': self.fps_spin, 'show_plane': self.show_plane_check, 'nearest_images': self.plane_images_check,
            'keep_plane': self.keep_plane_check,
        }
        self._default_view_controls = self._capture_view_controls()

    def _capture_view_controls(self):
        return {name: widget.isChecked() if isinstance(widget, QAbstractButton) else widget.value()
                for name, widget in self._view_controls.items()}

    def _current_location(self):
        return ViewLocation.capture(self.doc, self.current_doc, self.frame_index,
                                    getattr(self, '_result_sequence', None),
                                    self._active_vibration, self._energy_only_context)

    def _open_document_location(self, index, location):
        """Restore the same content mode for a file, a saved project or a batch export."""
        self._activate_document(index)
        doc = self.documents[index]
        if location.sequence:
            from .workflow_ui import shared_sequence
            self._result_sequence = (doc, shared_sequence(self, doc, location.sequence), location.label)
        else:
            self._result_sequence = None
        if location.vibration is not None:
            self.select_vibration(index, *location.vibration, autoplay=False)
        elif location.energy_step is not None:
            self._show_energy_step(index, location.energy_step)
        else:
            self.change_frame(location.frame, switch_doc=index)

    def _return_to_document(self, index):
        from dataclasses import replace
        state = self._document_views.get(id(self.documents[index]))
        if index == self.current_doc:
            location = self._current_location()
        elif state is not None and state.location is not None:
            location = state.location
        else:
            location = ViewLocation(state.frame_index if state is not None else 0)
        # A file heading opens its geometry even if a standalone energy row
        # was last selected. Opening a project still restores that exact row.
        if location.energy_step is not None and self.documents[index].frames:
            location = replace(location, energy_step=None)
        self._open_document_location(index, location)

    def _remember_document_view(self):
        if self._view_document is None:
            return
        state = self._document_views[id(self._view_document)]
        state.options = self.render_options
        state.custom_style = deepcopy(self._custom_style_state)
        state.preset = self.preset_combo.currentData()
        state.frame_index = self.frame_index
        state.location = self._current_location()
        state.controls = self._capture_view_controls()
        state.selection = tuple(self.selection)
        state.selected_annotation = self._selected_annotation
        # A results-only page may still have another file's canvas behind it.
        if self.scene is not None and self._scene_document is self._view_document:
            from vtkmodules.vtkRenderingCore import vtkCamera
            state.camera = vtkCamera()
            state.camera.DeepCopy(self.scene.GetActiveCamera())

    def _has_document_camera(self, document):
        state = self._document_views.get(id(document))
        return state is not None and state.camera is not None

    def _new_document_view(self, document, surface_layers=None):
        from .overall_settings import location, read_defaults
        return new_document_view(document, surface_layers, defaults=read_defaults(location(self)))

    def _activate_document(self, index):
        document = self.documents[index]
        if document is self._view_document:
            self.current_doc = index
            return False
        # A native trackball press can outlive a focus/file switch. Finish the
        # outgoing gesture before saving its view and restoring another file.
        cancel_interaction = getattr(self.vtk, 'cancel_interaction', None)
        if cancel_interaction is not None:
            cancel_interaction()
        self._remember_document_view()
        if self._active_vibration is not None:
            self._leave_vibration()
        self._energy_only_context = None
        state = self._document_views.get(id(document))
        if state is None:
            state = self._new_document_view(document)
            self._document_views[id(document)] = state
        self.current_doc = index
        from .window_caption import document_title
        self.setWindowTitle(document_title(document))
        # Widget synchronization can inspect the active frame before the
        # caller's change_frame() has assigned its requested index.
        self.frame_index = min(state.frame_index, max(0, len(document.frames)-1))
        self._view_document = document
        self.render_options = state.options
        self._custom_style_state = deepcopy(state.custom_style)
        self._pending_view_camera = state.camera
        self._view_fit_pending = state.camera is None
        if self.renderer is not None:
            self.renderer.begin_document(self.render_options)
        self.selection.clear()
        self._statistics_pair = None
        self._selected_atom_images = self._selected_atom_image_frame = None
        self._fragment_gesture = None
        self._pending_paste = None
        self.cancel_pointer_action()
        self.playback.stop()
        self.play_btn.setText('Play')
        self._sync_document_view_widgets(state)
        return True

    def _sync_document_view_widgets(self, state):
        self._ensure_field_panel()
        opts = self.render_options
        for index, action in enumerate(self.light_actions):
            with QSignalBlocker(action):
                action.setChecked(opts.light_enabled[index])
        preset = state.preset
        if preset == 'Space filling (CPK)':preset = 'Space filling (VESTA)'
        self._sync_style_widgets()
        controls = [
            (self.preset_combo, 'setCurrentIndex', self.preset_combo.findData(preset)),
            (self.bond_model_combo, 'setCurrentText', opts.bond_model),
            (self.cutoff_slider, 'setValue', round(opts.bond_cutoff * 100)),
            (self.cutoff_spin, 'setValue', opts.bond_cutoff),
            (self.bond_length_check, 'setChecked', opts.bond_lengths),
            (self.hbond_check, 'setChecked', opts.hydrogen_bonds),
            (self.cell_check, 'setChecked', opts.unit_cell),
            (self.label_combo, 'setCurrentIndex', self.label_combo.findText(opts.labels)),
            (self.label_font_combo, 'setCurrentIndex', -1 if opts.label_font_file else self.label_font_combo.findText(opts.label_font)),
            (self.label_size_spin, 'setValue', opts.label_font_size),
            (self.label_bold_check, 'setChecked', opts.label_bold),
            (self.volume_check, 'setChecked', opts.show_volume),
            (self.iso_spin, 'setValue', opts.volume_iso),
            (self.opacity_slider, 'setValue', round(opts.volume_opacity * 100)),
        ]
        if hasattr(self, '_dipole_panel'):
            controls.extend([(self.dipole_panel.mode, 'setCurrentText', opts.dipole_mode),
                             (self.dipole_panel.scale, 'setValue', opts.dipole_scale)])
        for name, widget in self._view_controls.items():
            method = 'setChecked' if isinstance(widget, QAbstractButton) else 'setValue'
            controls.append((widget, method, state.controls.get(name, self._default_view_controls[name])))
        blockers = [QSignalBlocker(widget) for widget, _, _ in controls]
        try:
            from .document_display import chemcraft_cutoff
            self.cutoff_slider.setCenter(118 if opts.bond_model == 'Covalent radii' else round(100*chemcraft_cutoff(self.frame)))
            for widget, method, value in controls:
                getattr(widget, method)(value)
        finally:
            del blockers
        self.coordinate_axes.set_values(opts)
        if hasattr(self, '_boundary_panel'):
            self.boundary_panel.set_values(opts.boundary_bounds, opts.boundary_preserve_origin)
        if hasattr(self, '_crystal_panel'):
            self.crystal_panel.set_values(opts)
        self.fitted_plane_controls.set_values(opts.fitted_plane_style)

    def _apply_document_camera(self, reset_camera=False, *, request=None):
        if request is None:
            from .frame_scene import CameraRequest
            request = CameraRequest.capture(self, reset_camera)
        # Restore after constructing the target scene, so neither fit-to-window
        # nor a frequency/Boundary refresh can overwrite a returning view.
        if request.saved is not None:
            if self._pending_view_camera is not request.saved:
                return  # A nested redraw already restored this view.
            camera = self.scene.GetActiveCamera()
            camera.DeepCopy(request.saved)
            # vtkCamera.DeepCopy does not advance the destination MTime.
            # OpenGL can therefore retain the preceding file's projection
            # until the first mouse gesture modifies the camera. Invalidate
            # its render caches explicitly while keeping the camera identity.
            camera.Modified()
            state = getattr(self, '_document_views', {}).get(id(self.doc))
            if state is not None and state.update_view_depth:
                self.scene.ResetCameraClippingRange()
                state.update_view_depth = False
            self._pending_view_camera = None
        elif request.fit_new_document:
            if not self._view_fit_pending:
                return
            # Reset properties that fitting bounds alone leaves behind, including
            # a previous project's off-centre projection or custom view angle.
            from vtkmodules.vtkRenderingCore import vtkCamera
            camera = self.scene.GetActiveCamera()
            camera.DeepCopy(vtkCamera())
            camera.Modified()
            from .camera_views import align_window_camera
            if not align_window_camera(self, 'a', render=False):
                self._set_projection_mode('Isometry')
        elif request.reset:
            self._set_projection_mode('Isometry')
        elif (self._active_vibration is not None or self.render_options.dipole_mode != 'Off'
              or (self.doc.volume is not None and self.render_options.show_volume)
              or (self.renderer.boundary_display is not None
                  and self.renderer.boundary_display.tiles != ((0, 0, 0),))):
            # New surfaces/isolevels need updated depth bounds. Preserve the
            # ordinary structure-only camera, including saved clipping values.
            self.scene.ResetCameraClippingRange()
        self._view_fit_pending = False
        self._scene_document = self.doc
        projection = ('Orthographic' if self.scene.GetActiveCamera().GetParallelProjection()
                      else 'Perspective')
        self.projection_actions[projection].setChecked(True)
