"""Playback, step controls and preview for trajectories and vibration modes."""
from .operations import ui_busy


class PlaybackActions:
    def show_frequencies(self):
        if self.doc is not None and not self.doc.vibrations and getattr(self.doc.calculation_results,'phonon_sets',None):
            self.assign_qe_phonon_reference();return
        if self.doc is None or not self.doc.vibrations:
            self.statusBar().showMessage('No supported harmonic frequencies in the current file.', 5000)
            return
        self.sidebar_tabs.setCurrentWidget(self.files_page)
        preferred=next((i for i,a in reversed(list(enumerate(self.doc.vibrations))) if a.purpose=='Final frequency verification'),0)
        self.select_vibration(self.current_doc, preferred, 0)

    def select_vibration(self, doc_index, analysis_index, mode_index, *, autoplay=True):
        from .vibration_navigation import select_vibration
        select_vibration(self, doc_index, analysis_index, mode_index, autoplay=autoplay)

    def _leave_vibration(self):
        self.vibration_timer.stop()
        self._active_vibration = self._vibration_reference = None
        self._vibration_phase = 0.
        self.vibration_controls.hide()
        self.tabs.setTabText(self.tabs.indexOf(self.atom_table), 'Coordinates')
        self.fps_spin.setEnabled(True)
        if self.renderer is not None:
            self.renderer.fixed_bonds = None
            self.renderer.mode_vectors = None

    def toggle_vibration(self):
        if self._active_vibration is None:
            return
        if self.vibration_timer.isActive():
            self.vibration_timer.stop()
            self.vibration_controls.play_button.setText('Play')
        else:
            _, analysis, mode = self._active_vibration
            if not self.doc.vibrations[analysis].modes[mode].can_animate:
                return
            self._vibration_clock.start()
            self.vibration_timer.start()
            self.vibration_controls.play_button.setText('Pause')

    def stop_vibration(self):
        self.vibration_timer.stop()
        self._vibration_phase = 0.
        self.vibration_controls.play_button.setText('Play')
        self._render_vibration()

    def _advance_vibration(self):
        if ui_busy():return
        if self._active_vibration is None:
            return
        from math import tau
        elapsed = self._vibration_clock.restart() / 1000.
        self._vibration_phase = (self._vibration_phase + elapsed * tau
                                 * self.vibration_controls.speed.value()) % tau
        self._render_vibration()

    def _vibration_preview(self):
        _, analysis, mode = self._active_vibration
        return self.doc.vibrations[analysis].modes[mode].preview_frame(
            self.frame,self._vibration_phase,self.vibration_controls.amplitude.value(),self.render_options.bond_cutoff)

    def _render_vibration(self):
        if self._active_vibration is None:
            return
        self._prepare_analysis_scene()
        self.renderer.set_scene(self._vibration_preview(), None)
        self.scene.ResetCameraClippingRange()
        self.vtk.GetRenderWindow().Render()

    def _step_previous(self):
        sequence=self._navigation_indices()
        if sequence:self.change_frame(sequence.step(self.frame_index, -1))

    def _step_next(self):
        if ui_busy():return
        doc = self.doc
        if doc is not None:
            sequence=self._navigation_indices()
            if sequence:self.change_frame(sequence.step(self.frame_index, 1, wrap=True))

    def _navigation_indices(self):
        from .workflow_ui import sequence_for
        return sequence_for(self)

    def _frame_number_changed(self,n):
        sequence=self._navigation_indices()
        if sequence:self.change_frame(sequence.frame_at(n - 1))

    def _update_play_rate(self):
        if self.playback.isActive():
            self.playback.start(1000 // self.fps_spin.value())

    def _pause_frame_playback(self):
        self.playback.stop()
        self.play_btn.setText('Play')

    def toggle_play(self):
        if self.frame is None:return
        if self._active_vibration is not None:
            return
        if self.playback.isActive():
            self._pause_frame_playback()
        else:
            self.playback.start(1000 // self.fps_spin.value())
            self.play_btn.setText('Pause')
