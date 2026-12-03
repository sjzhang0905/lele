#!/usr/bin/env python3
"""Windows desktop GUI: PySide6 + embedded VTK.

The application does not run chemistry simulations. It visualizes structures,
frames, and optional volumetric grids from existing calculation files.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from . import APP_NAME, APP_FULL_NAME, APP_TITLE, __version__
from .settings import read_style_presets, update_style_preset

from PySide6.QtCore import Qt, QTimer, QSignalBlocker, QStandardPaths, QEvent, QElapsedTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QMenuBar, QVBoxLayout, QFormLayout, QLabel,
    QDoubleSpinBox, QPushButton, QScrollArea,
    QPlainTextEdit, QLineEdit, QTextEdit, QAbstractSpinBox,
)
from PySide6.QtGui import QColor, QIcon
from .dialog_policy import QDialog, QMessageBox, QFileDialog, QInputDialog, QColorDialog, show_dialog

from .render_options import RenderOptions
from .backend_loader import get_backend_loader
from .startup_actions import StartupActions
from .operations import run_data_task,ui_operation,gui_operation,ui_checkpoint,ui_busy
from .output_text import LoadCancelled
from .selection_plane_actions import SelectionPlaneActions
from .color_controls import set_color_swatch
from .panel_controls import PanelComboBox
from .style_presets import BUILTIN_PRESETS, CUSTOM_KEY, STYLE_KEYS, apply_preset, snapshot
from .restored_actions import RestoredActions
from .trajectory_actions import TrajectoryAnalysisActions
from .document_view import DocumentViewActions
from .crystal_actions import CrystalActions
from .element_rule_actions import ElementRuleActions
from .edit_history import EditHistoryActions, frame_snapshot, record_edit
from .project_actions import ProjectActions
from .file_loading import FileLoadActions
from .field_actions import FieldActions
from .selection_actions import SelectionActions
from .coordinate_update_actions import CoordinateUpdateActions
from .annotation_actions import AnnotationActions
from .batch_export import BatchExportActions
from .loaded_documents import LoadedDocumentActions

if TYPE_CHECKING:
    from .core import Document, Frame

ICON_PATH = Path(__file__).with_name('assets') / 'lele.ico'


class LELEWindow(LoadedDocumentActions, BatchExportActions, AnnotationActions, SelectionActions, CoordinateUpdateActions, FieldActions, RestoredActions, TrajectoryAnalysisActions, DocumentViewActions, SelectionPlaneActions, CrystalActions, ElementRuleActions, EditHistoryActions, ProjectActions, FileLoadActions, StartupActions, QMainWindow):
    def menuBar(self):
        """Keep menu actions in the sidebar without reserving a full-width row."""
        if not hasattr(self, '_sidebar_menu_bar'):
            self._sidebar_menu_bar = QMenuBar(self)
            self._sidebar_menu_bar.setNativeMenuBar(False)
        return self._sidebar_menu_bar

    def __init__(self, initial_files=(), *, defer_panels=False):
        super().__init__()
        from .wheel_guard import install_wheel_guard
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.resize(1380, 850)
        self.setAcceptDrops(True)
        self.documents: list[Document] = []
        self.current_doc = -1
        self.frame_index = 0
        self.selection: list[int] = []
        self._ignore_table = False
        self._ignore_tree = False
        self._fragment_gesture = None
        self._user_style_presets = self._read_user_style_presets()
        self._build_ui(defer_panels=defer_panels)
        install_wheel_guard()
        from .window_caption import install_caption
        self._caption = install_caption(self)
        self.playback = QTimer(self)
        self.playback.timeout.connect(self._step_next)
        self._closing = False
        self._init_startup(initial_files, get_backend_loader)

    def eventFilter(self, watched, event):
        if watched is getattr(self,'tabs',None) and event.type() in (QEvent.Type.Move,QEvent.Type.Resize,QEvent.Type.Show):
            self._queue_summary_alignment()
        if (watched in (getattr(self,'footer_row',None),getattr(self,'status_message_label',None),getattr(self,'_summary_status_bar',None))
                and event.type() in (QEvent.Type.Move,QEvent.Type.Resize,QEvent.Type.Show,QEvent.Type.LayoutRequest)):
            self._queue_summary_alignment()
        if watched is getattr(self, '_coordinate_viewport', None) and event.type() == QEvent.Type.Resize:
            self._trajectory_table_visible()
        if watched is getattr(self, 'lower_splitter', None) and event.type() == QEvent.Type.Resize:
            other_tabs = self.tabs.minimumSizeHint().width() + self.selection_tabs.minimumWidth()
            available = event.size().width() - other_tabs - 2 * watched.handleWidth()
            self.bottom_control_tabs.setMinimumWidth(max(0, min(self._control_row_width, available)))
        measurement=getattr(self,'measurement_value',None)
        if (measurement is not None and watched in (measurement,measurement.lineEdit())
                and event.type()==QEvent.Type.FocusIn and hasattr(self,'playback')):
            self.playback.stop();self.play_btn.setText('Play')
        return super().eventFilter(watched, event)

    def _pause_selection_playback(self):
        """Keep element-local indices stable while an expression is entered."""
        if hasattr(self, 'playback'):
            self.playback.stop()
            self.play_btn.setText('Play')

    @classmethod
    def desktop(cls, initial_files=()):
        """Normal interactive startup. Embedders can still build controls eagerly."""
        return cls(initial_files, defer_panels=True)

    def _build_ui(self, *, defer_panels=False):
        # The welcome page and settings do not need scientific libraries or VTK.
        self.render_options = RenderOptions()
        self.undo_stack = []
        self.redo_stack = []
        self._analysis_windows = []
        self.vtk = self.scene = self.renderer = self.axes_widget = None
        self._vtk_initialized = False
        self._idle_view_attempted = False
        self._plane_fit = None
        self._plane_context = None
        self._active_vibration = None
        self._vibration_reference = None
        self._vibration_references = {}
        self._gif_exporting = False
        self._png_exporting = False
        self._batch_exporting = False
        self._batch_progress = None
        self._gif_progress = None
        self._gif_close_requested = False
        self._vibration_phase = 0.
        self._frame_tree_items = {}
        self._vibration_tree_items = {}
        self.vibration_timer = QTimer(self)
        self.vibration_timer.setInterval(33)
        self.vibration_timer.timeout.connect(self._advance_vibration)
        self._vibration_clock = QElapsedTimer()
        from .window_layout import build_shell
        build_shell(self)
        if not defer_panels:
            self._ensure_workspace()

    def _ensure_workspace(self):
        if not self._workspace_pending:
            return
        from .window_layout import build_workspace
        build_workspace(self)
        self._workspace_pending = False

    def _ensure_3d_view(self):
        """Create the native canvas once on the GUI thread after preloading."""
        self._ensure_workspace()
        self._ensure_field_panel()
        if self.vtk is not None:
            return
        # Pin the chosen Qt binding before importing VTK's Qt adapter.
        import vtkmodules.qt
        vtkmodules.qt.PyQtImpl = 'PySide6'
        from vtkmodules.vtkRenderingCore import vtkRenderer
        from vtkmodules.vtkInteractionStyle import vtkInteractorStyleTrackballCamera
        from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget
        from .interaction import InteractiveVTKView
        from .renderer import MoleculeRenderer

        # QVTK binds its native window ID in the constructor. Give it its final
        # parent immediately so warming and the first visible draw share that ID.
        self.vtk = InteractiveVTKView(self.structure_page)
        self.scene = vtkRenderer()
        self.scene.SetBackground(1.0, 1.0, 1.0)
        self.vtk.GetRenderWindow().AddRenderer(self.scene)
        self.renderer = MoleculeRenderer(self.scene)
        self.renderer.options = self.render_options
        self.vtk.GetRenderWindow().GetInteractor().SetInteractorStyle(vtkInteractorStyleTrackballCamera())
        self.vtk.scene_renderer = self.scene
        self.vtk.rotation_center = self.renderer.atom_center
        self.vtk.atomClick.connect(self._pick_from_canvas)
        if hasattr(self.vtk,'atomContextClick'):self.vtk.atomContextClick.connect(self._atom_context_from_canvas)
        if hasattr(self.vtk,'rectangleSelected'):
            self.vtk.rectangleSelected.connect(self._rectangle_selected)
            self.vtk.set_box_selection(self.box_select_action.isChecked() or self.surface_hide_check.isChecked())
        self.vtk.clearSelectionClick.connect(self._right_click_clear)
        self.vtk.fragmentGestureBegin.connect(self._fragment_begin)
        self.vtk.fragmentGestureMove.connect(self._fragment_move)
        self.vtk.fragmentGestureEnd.connect(self._fragment_end)
        if hasattr(self.vtk, 'fragmentSlotRequested'):
            self.vtk.fragmentSlotRequested.connect(self.fragment_slot_shortcut)
        self.axes_widget = vtkOrientationMarkerWidget()
        self.axes_widget.SetInteractor(self.vtk.GetRenderWindow().GetInteractor())
        self.axes_widget.SetViewport(0.015, 0.015, 0.225, 0.225)
        self.structure_page.insertWidget(0, self.vtk)
        self.structure_page.setSizes([660, 190])

    @property
    def doc(self) -> Document | None:
        return self.documents[self.current_doc] if 0 <= self.current_doc < len(self.documents) else None

    @property
    def frame(self) -> Frame | None:
        if self._active_vibration is not None:
            return self._vibration_reference
        if self._energy_only_context is not None and self._energy_only_context[0] == self.current_doc:
            return None
        doc = self.doc
        return doc.frames[self.frame_index] if doc is not None and doc.frames else None

    def _set_frame_controls_enabled(self, value):
        if not value:
            self.frame_slider.sync()
        for widget in (self.prev_btn, self.next_btn, self.play_btn, self.frame_spin):
            widget.setEnabled(value)

    def open_dialog(self):
        filenames, _ = QFileDialog.getOpenFileNames(self, 'Open calculations, structures or a LELE project', '',
            'All files (*);;LELE project (*.lele);;VTST dimer (OUTCAR* DIMCAR* CENTCAR* MODECAR* NEWMODECAR* *.dimcar);;XCrySDen structures and scalar grids (*.xsf *.XSF);;CP2K input / restart (input *.inp *.restart *.restart.bak-*);;CP2K output (*.out *.log *.xyz *.mol);;CP2K NEB archive (*.zip)')
        self.open_paths(filenames)

    def open_paths(self, filenames):
        """Queue a whole request so discovery and sorting precede imports."""
        from .import_paths import ImportBatch
        if filenames:
            self.open_path(ImportBatch(tuple(filenames)))

    def assign_qe_phonon_reference(self):
        if self.doc is None or not getattr(self.doc.calculation_results,'phonon_sets',None):
            QMessageBox.information(self,'QE phonons','Open a QE PHONON output or normalized .modes file first.');return
        from .qe_reference_dialog import QeReferenceDialog
        from .qe_phonons import bind_qe_phonons
        dialog=QeReferenceDialog(self,self.doc)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        if dialog.reference() is None:return
        try:
            document=bind_qe_phonons(self.doc,dialog.reference(),dialog.alat.value(),dialog.reference_name())
        except ValueError as exc:
            QMessageBox.warning(self,'QE reference mismatch',str(exc));return
        self._attach_loaded_document(document)

    def open_path(self, filename):
        if self._closing:
            return
        if getattr(self, '_batch_exporting', False):
            self.statusBar().showMessage('Finish or cancel the batch export before opening files.', 5000)
            return
        self.welcome_page.music.stop()
        if self._queue_during_startup(filename):
            return
        self._open_or_queue_file(filename)

    def _open_path_now(self, filename):
        if Path(filename).suffix.lower() == '.lele':
            return self._load_project_path(filename)
        try:
            from .file_loading import load_for_view
            new_doc = run_data_task(self,'Loading '+Path(filename).name,lambda:load_for_view(filename),cancellable=True)
            if not self._closing:
                self._attach_loaded_document(new_doc)
        except LoadCancelled:return
        except Exception as ex:
            self._show_file_load_error(filename, str(ex))
            return

    @gui_operation('Preparing structure view')
    def _attach_loaded_document(self, new_doc):
        self._install_document(new_doc)

    @gui_operation('Preparing file tree')
    def _add_document_tree(self, index, new_doc):
        from .workflow_ui import add_document_tree
        add_document_tree(self, index, new_doc)

    def _tree_current_changed(self, item, _previous):
        # Both a mouse click and Up/Down/Left/Right navigation change the
        # tree's current item. itemClicked only covered the first case.
        if item is None or self._ignore_tree:
            return
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data:
            if len(data) > 1 and data[1] == 'energy':
                doc_index, _, step_index = data
                self._show_energy_step(doc_index, step_index, item)
                return
            if len(data)>1 and data[1]=='series':
                doc_index,_,indices,position,label=data
                indices=self._tree_sequences[indices]
                self._jump_to_result_sequence(self.documents[doc_index],indices[position],indices,label)
                return
            if len(data)>1 and data[1]=='analysis':
                doc_index,_,kind=data
                if doc_index!=self.current_doc:self.change_frame(0,switch_doc=doc_index)
                {'vtst_dimer':self.show_dimer_results, 'neb':self.show_neb_results,'goat':self.show_goat_results,'soc':self.show_soc_results,'hessian':self.show_hessian_results}[kind]()
                return
            if len(data) >= 3:
                doc_index, kind, analysis_index, *rest = data
                self.select_vibration(doc_index, analysis_index, rest[0] if rest else 0)
                return
            doc_index, frame_index = data
            if item.parent() is None:
                self._return_to_document(doc_index)
                return
            self.change_frame(frame_index, switch_doc=doc_index)

    def _show_energy_step(self, index, step, item=None):
        from .workflow_ui import energy_tree_item
        self._activate_document(index)
        self._leave_vibration()
        self._energy_only_context = (index, step)
        if item is None:
            item = energy_tree_item(self.files_tree.topLevelItem(index), step)
        self._show_results_only(item)

    def _show_results_only(self, item=None):
        self.frame_index=0;self.selection.clear();self.playback.stop();self.play_btn.setText('Play')
        self._set_frame_controls_enabled(False);self.fps_spin.setEnabled(False)
        with QSignalBlocker(self.frame_spin):self.frame_spin.setRange(0,0)
        self.frame_count_label.setText('No structure')
        self.charge_spin.setEnabled(False)
        self.canvas_stack.setCurrentWidget(self.results_only_page)
        if item is None:
            item = self.files_tree.topLevelItem(self.current_doc)
        if item is not None:
            with QSignalBlocker(self.files_tree):self.files_tree.setCurrentItem(item)
        self._refresh_coordinates();self._refresh_element_choices();self._refresh_measurement()
        self.refresh_scene();self._refresh_info();self._update_gif_action()

    def _show_structure_canvas(self):
        self._ensure_3d_view()
        self.canvas_stack.setCurrentWidget(self.structure_page)
        if not self._vtk_initialized:
            self.vtk.Initialize()
            self._vtk_initialized = True

    @gui_operation('Preparing structure frame')
    def change_frame(self, index, *, switch_doc=None, reset_camera=False):
        if switch_doc not in (None,self.current_doc) or index != self.frame_index:self._end_atom_placement()
        self._pending_paste=None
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
        from .chemical_analysis import known_net_charge
        self._show_structure_canvas()
        self.frame_index = max(0, min(int(index), len(doc.frames) - 1))
        self.renderer.periodic_preview = None
        # Keep keyboard navigation, playback, spinbox and mouse clicks in sync.
        sequence = self._navigation_indices()
        head = self.files_tree.topLevelItem(self.current_doc)
        if head is not None:
            from .workflow_ui import frame_tree_item
            target=frame_tree_item(self,self.current_doc,sequence,self.frame_index,head)
            if target is not None and self.files_tree.currentItem() is not target:
                self._ignore_tree = True
                try:
                    self.files_tree.setCurrentItem(target)
                finally:
                    self._ignore_tree = False
        frame = self.frame
        with QSignalBlocker(self.charge_spin):
            self.charge_spin.setValue(known_net_charge(frame) or 0)
        self.charge_spin.setEnabled(True)
        self.selection = [i for i in self.selection if i < len(frame.symbols)]
        number = sequence.index(self.frame_index) + 1
        with QSignalBlocker(self.frame_spin):
            self.frame_spin.setRange(1, len(sequence))
            self.frame_spin.setValue(number)
        self.frame_slider.sync(sequence, number)
        self.frame_count_label.setText(f'{number} / {len(sequence)}')
        self.frame_count_label.setToolTip(self.frame.info.get('series_label','Current stage / trajectory'))
        self._refresh_element_choices()
        from .core import valid_lattice
        has_cell = valid_lattice(frame) or any(frame.info.get('neb_display_pbc', ()))
        self.coordinate_axes.basis.buttons['abc'].setEnabled(has_cell)
        if not has_cell and self.render_options.axes_basis == 'abc':
            self.render_options.axes_basis = 'XYZ'
            self.coordinate_axes.basis.set_value('XYZ')
        self._set_frame_controls_enabled(len(sequence) > 1)
        self.play_btn.setEnabled(len(sequence) > 1)
        self.refresh_scene(reset_camera=reset_camera)
        self._refresh_coordinates()
        self._sync_selection_to_table()
        self._refresh_info()
        self._update_gif_action()
        self._refresh_frame_tree_label()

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

    def _geometry_edit_allowed(self):
        if self._alignment_enabled():
            self.statusBar().showMessage('Turn off trajectory display alignment before editing coordinates or bonds.', 5000)
            return False
        if self._active_vibration is None:
            return True
        self.statusBar().showMessage('Select a geometry / optimization frame to edit coordinates or bonds.', 5000)
        return False

    def _large_trajectory(self):
        return (self.doc is not None and self.frame is not None and
                len(self.doc.frames) >= 64 and len(self.frame.symbols) >= 128)

    def _trajectory_table_visible(self, *_):
        if (not self._ignore_table and self._paged_inspector() and
                self.tabs.currentWidget() is self.atom_table):
            self._refresh_coordinates()

    def _trajectory_atom_tab_changed(self, *_):
        if self.sidebar_tabs.currentWidget() is self.atom_panel and self._paged_inspector():
            self._refresh_atom_panel()

    def _refresh_coordinates(self):
        """Keep coordinate edits and scroll signals out of a model refresh."""
        from .operations import ui_operation
        from .coordinate_inspector import fill_coordinates
        with ui_operation(self, 'Updating coordinate table'):
            self._ignore_table = True
            try:
                fill_coordinates(self.atom_table, self.frame,
                    editable=self._active_vibration is None and not self._alignment_enabled(),
                    paged=self._paged_inspector(),
                    visible=self.tabs.currentWidget() is self.atom_table)
            finally:
                self._ignore_table = False

    def _refresh_element_choices(self):
        """Synchronize the Style element selector with the active frame."""
        frame = self.frame
        previously = self.element_combo.currentText()
        with QSignalBlocker(self.element_combo):
            self.element_combo.clear()
            if frame is None:
                return
            from .site_occupancy import occupied_elements
            choices = occupied_elements(frame)
            self.element_combo.addItems(choices)
            if choices:
                self.element_combo.setCurrentText(previously if previously in choices else choices[0])
        self._sync_color_controls()

    def _refresh_after_geometry_edit(self,*,preserve_results=False):
        """Publish new coordinates, selection, rendering and document details."""
        if getattr(self, 'renderer', None) is not None:
            self.renderer.periodic_preview = None
        if getattr(self,'undo_stack',None) and not preserve_results:
            old=self.undo_stack[-1]
            if old[0:2]==(self.current_doc,self.frame_index):
                from .energy_units import rigid_equivalent
                if not rigid_equivalent(old[2],self.frame):
                    self.frame.energy_ev=None;self.frame.info.pop('energy_source',None)
                    self.frame.info.pop('optimization_converged',None)
                    if str(self.frame.info.get('source_kind','')).startswith('qe'):
                        for key in ('qe_total_energy_ry','qe_energy_source_line','qe_forces_ev_ang',
                                    'cartesian_max_force_ev_ang','cartesian_rms_force_ev_ang'):
                            self.frame.info.pop(key,None)
                    self._refresh_frame_tree_label()
        self._refresh_element_choices()
        self._refresh_coordinates()
        self._sync_selection_to_table()
        self.tabs.setCurrentWidget(self.atom_table)
        if self.selection:
            first = self.atom_table.item(self.selection[0], 0)
            if first is None:
                self.atom_table.scrollTo(self.atom_table.model().index(self.selection[0], 0))
            else:
                self.atom_table.scrollToItem(first)
        self.refresh_scene()
        self._refresh_info()

    def _set_net_charge(self, new_charge):
        """Update the active frame's net charge for electron parity reporting."""
        if self.frame is None:
            return
        self.frame.info['charge_override'] = int(new_charge)
        self._refresh_info()

    @gui_operation('Analyzing structure')
    def _refresh_info(self):
        from .frame_information import frame_information
        doc, frame = self.doc, self.frame
        if doc is None:
            return
        info = frame_information(doc, frame, self.frame_index,
            energy_index=self._energy_only_context[1] if self._energy_only_context else None,
            vibration=self._active_vibration,
            alignment=self._trajectory_alignments.get(id(doc)) if frame and self._alignment_enabled() else None,
            alignment_note=getattr(self.renderer, 'alignment_note', ''),
            contact_threshold=getattr(self, '_short_contact_threshold', .6))
        self.info_view.setPlainText(info.text)
        self.summary_label.setText(info.summary)
        self.summary_label.setToolTip(info.tooltip)
        self.short_contacts_button.setEnabled(info.contacts is not None)
        self.short_contacts_button.setText(f'Short contacts {info.contacts if info.contacts is not None else "-"}')
        if frame is None:
            self.results_only_title.setText(doc.path.name+' · calculation results')
            self.results_only_info.setPlainText(info.text)
        else:
            self._align_summary_footer()

    def _align_summary_footer(self):
        from shiboken6 import isValid
        if not isValid(self):return
        if not hasattr(self,'footer_row') or self.footer_row.isHidden():return
        from PySide6.QtCore import QPoint
        # A resize can deliver several events before QStatusBar applies its
        # pending layout. Never accumulate a correction against stale geometry.
        self._summary_status_bar.layout().activate()
        target=self.lower_splitter.mapToGlobal(QPoint(0,0)).x()
        current=self.footer_row.mapToGlobal(QPoint(0,0)).x()
        if abs(target-current)>1:
            self.status_message_label.setFixedWidth(max(0,self.status_message_label.width()+target-current))
            self._summary_status_bar.layout().activate()

    def _queue_summary_alignment(self):
        timer=getattr(self,'_footer_alignment_timer',None)
        if timer is not None and not timer.isActive():timer.start()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self._queue_summary_alignment()

    def show_bond_statistics(self):
        if self.frame is None:return
        from .bond_statistics_dialog import BondStatistics
        return self._show_analysis_window(BondStatistics(self.frame,self.render_options.bond_cutoff,
            f'{self.doc.path.name} · frame {self.frame_index+1}',self))

    def show_short_contacts(self):
        if self.frame is None:
            return
        from .short_contacts_dialog import ShortContactsDialog
        context = f'{self.doc.path.name} · Frame {self.frame_index+1}'
        if self._active_vibration is not None:
            context = f'{self.doc.path.name} · Frequency reference {self._active_vibration[1]+1}'
        dialog = ShortContactsDialog(self.frame, context, self, getattr(self, '_short_contact_threshold', .6))
        def update_threshold(value):
            import numpy as np
            self._short_contact_threshold = value
            if self.frame is not None:
                from .periodic_geometry import short_contacts
                count = (len(dialog.contacts) if self.frame is source and
                         np.array_equal(source.positions, dialog.frame.positions) and
                         source.pbc == dialog.frame.pbc and np.array_equal(source.cell, dialog.frame.cell)
                         else short_contacts(self.frame, value)[0])
                self.short_contacts_button.setText(f'Short contacts {count}')
        source = self.frame
        dialog.thresholdChanged.connect(update_threshold)
        return self._show_analysis_window(dialog)

    @gui_operation('Updating structure view')
    def refresh_scene(self, reset_camera=False):
        self._ensure_workspace()
        self._ensure_field_panel()
        from .window_menus import update_commands
        update_commands(self)
        from .camera_views import refresh_crystal_view_actions, rotation_lattice_axes
        has_lattice = refresh_crystal_view_actions(self)
        self.rotation_controls.set_available(self.frame is not None,
                                             ('a', 'b', 'c') if has_lattice else rotation_lattice_axes(self.frame))
        self._refresh_trajectory_controls()
        self._refresh_field_controls()
        self._prepare_analysis_scene()
        self._update_fitted_plane()
        if self.frame is None:
            self._refresh_result_properties()
            self._refresh_atom_panel()
            self._refresh_crystal_controls()
            self._sync_annotations()
            return
        self.renderer.options = self.render_options
        self._refresh_properties()
        self.renderer.selected = list(self.selection)
        from .boundary_selection import selected_images
        images = selected_images(self)
        self.renderer.selected_image_positions = (
            [(item.index, item.position(self.frame)) for item in images]
            if getattr(self, '_selected_atom_images', None) is not None else None)
        if self._active_vibration is not None:
            from .core import visible_bonds
            self.renderer.fixed_bonds = visible_bonds(self.frame, self.render_options.bond_cutoff)
            self.renderer.set_scene(self._vibration_preview(), None, reset_camera=False)
        else:
            self.renderer.fixed_bonds = None
            scene_frame = self.frame
            preview = getattr(self, '_rotation_preview', None)
            if preview is not None:
                scene_frame = preview.frame_for_scene(scene_frame)
            from .boundary import BoundaryRangeError
            from .lattice_tiles import ONE_CELL
            try:
                self.renderer.set_scene(scene_frame, self.doc.volume, reset_camera=False, volumes=self.doc.volumes)
            except BoundaryRangeError as exc:
                if self.render_options.boundary_bounds == ONE_CELL:
                    raise
                self.render_options.boundary_bounds = ONE_CELL
                self.boundary_panel.set_values(ONE_CELL)
                self.renderer.set_scene(scene_frame, self.doc.volume, reset_camera=False, volumes=self.doc.volumes)
                self.statusBar().showMessage(f'Showing one cell. {exc}', 7000)
        self._refresh_isosurface_style_controls()
        if self.renderer.field_warnings:
            self.field_note.setText(self.field_note.text()+'\n'+'\n'.join(dict.fromkeys(self.renderer.field_warnings)))
        self._sync_annotations()
        self._apply_document_camera(reset_camera)
        self._refresh_crystal_controls()
        self._sync_corner_axes()
        self.vtk.GetRenderWindow().Render()
        self._refresh_measurement()
        self._refresh_atom_panel()

    def _paged_inspector(self):
        return self.frame is not None and (len(self.frame.symbols) >= 256 or self._large_trajectory())

    def _refresh_atom_panel(self):
        if self.frame is None or self.renderer is None:
            self.atom_panel.set_frame(None)
            return
        if self._paged_inspector() and self.sidebar_tabs.currentWidget() is not self.atom_panel:
            return
        colors = [self.renderer.atom_color(self.frame, i) for i in range(len(self.frame.symbols))]
        from .site_occupancy import site_species
        from .atom_appearance import appearance
        component_colors={(i,symbol):appearance(self.frame,i).color or self.renderer._display_color(symbol)
                          for i in range(len(self.frame.symbols)) for symbol in site_species(self.frame,i)}
        self.atom_panel.set_frame(self.frame, colors, self.selection, component_colors=component_colors,document_key=id(self.doc))

    def _atom_panel_selected(self, indices):
        if self.frame is None:
            return
        self._selected_atom_images = None
        requested, previous = set(indices), set(self.selection)
        self.selection = [i for i in self.selection if i in requested] + [i for i in indices if i not in previous]
        self.renderer.periodic_preview = None
        self._sync_selection_to_table()
        self.refresh_scene()

    def _change_atom_appearance(self, indices, values, *, reset=False):
        if self.frame is None:
            return
        from .appearance_workflow import apply_appearance
        if apply_appearance(self, indices, values, reset):
            self.refresh_scene()
            self.statusBar().showMessage('Display settings applied across matching frames in this file. Ctrl+Z to undo.',5000)

    def _reset_atom_appearance(self, indices):
        self._change_atom_appearance(indices, {}, reset=True)

    def _sync_corner_axes(self):
        """Switch between camera-following overlay and true world-origin axes."""
        if self.frame is None:
            return
        enabled = self.render_options.axes_position == 'Corner'
        self.renderer.detach_corner_labels()
        if self.axes_widget.GetEnabled():
            self.axes_widget.SetEnabled(0)
        if enabled:
            marker = self.renderer.make_corner_marker(self.renderer.frame or self.frame)
            self.axes_widget.SetOrientationMarker(marker)
            self.axes_widget.SetEnabled(1)
            self.renderer.attach_corner_labels(self.axes_widget.GetRenderer())
            self.axes_widget.InteractiveOff()

    def _set_standard_label_font(self, text):
        self.render_options.label_font_file = ''
        self._set_option('label_font', text)

    def pick_label_colour(self):
        picked = QColorDialog.getColor(QColor(self.render_options.label_color),
                                       self, 'Atom label text color')
        if picked.isValid():
            self._set_option('label_color', picked.name())

    @staticmethod
    def _style_storage_path():
        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation)
        return Path(base) / 'style_presets.json'

    def _read_user_style_presets(self):
        return read_style_presets(self._style_storage_path())

    def _sync_style_widgets(self):
        opts = self.render_options
        controls = [self.style_combo, self.atom_slider, self.bond_slider,
                    self.atom_palette_combo, self.bond_palette_combo,
                    self.finish_combo, self.highlight_slider, self.highlight_brightness_slider,
                    self.bond_check, self.sf_radii_combo]
        blockers = [QSignalBlocker(widget) for widget in controls]
        try:
            self.style_combo.setCurrentText(opts.style)
            self.atom_slider.setCenter(100 if opts.style == 'Space filling' else 45)
            self.atom_slider.setValue(round((opts.space_filling_scale if opts.style == 'Space filling' else opts.atom_scale) * 100))
            self.sf_radii_combo.setCurrentText(opts.space_filling_radii)
            self.sf_radii_combo.setEnabled(opts.style == 'Space filling')
            self.bond_slider.setValue(opts.bond_scale * 100)
            self.atom_palette_combo.setCurrentText(opts.atom_palette)
            self.bond_palette_combo.setCurrentText(opts.bond_palette)
            self.finish_combo.setCurrentText(opts.surface_finish)
            self.highlight_slider.setValue(round(opts.highlight_size))
            self.highlight_brightness_slider.setValue(round(opts.highlight_brightness))
            self.bond_check.setChecked(opts.bonds)
        finally:
            del blockers
        self._sync_color_controls()

    def _sync_color_controls(self, *_):
        opts = self.render_options
        if hasattr(self, 'bg_btn'):
            set_color_swatch(self.bg_btn, opts.background, 'Background color')
        if hasattr(self, 'label_color_btn'):
            set_color_swatch(self.label_color_btn, opts.label_color, 'Label text color')
        if hasattr(self, 'element_color_btn'):
            from .style_presets import element_palette_color
            symbol = self.element_combo.currentText()
            set_color_swatch(self.element_color_btn,
                             element_palette_color(opts, symbol) if symbol else None,
                             (symbol + ' color') if symbol else 'Element color')
            self.element_color_btn.setEnabled(bool(symbol))

    def _choose_style_preset(self, _index):
        key = self.preset_combo.currentData()
        if key == CUSTOM_KEY:
            values = self._custom_style_state
        elif key in BUILTIN_PRESETS:
            values = BUILTIN_PRESETS[key]
        else:
            values = self._user_style_presets.get(key)
        if values is None:
            return
        apply_preset(self.render_options, values)
        self._sync_style_widgets()
        if self.frame is not None:
            self.refresh_scene()

    def _save_style_preset(self):
        name, ok = QInputDialog.getText(self, 'Save display preset', 'Preset name:')
        name = name.strip()
        if not ok or not name:
            return
        if name == CUSTOM_KEY or name in BUILTIN_PRESETS:
            QMessageBox.warning(self, 'Reserved name', 'Please choose a different preset name.')
            return
        if name in self._user_style_presets:
            result = QMessageBox.question(self, 'Overwrite preset',
                                          f'Replace saved preset "{name}"?')
            if result != QMessageBox.StandardButton.Yes:
                return
        values = snapshot(self.render_options)
        try:
            update_style_preset(self._style_storage_path(), name, values)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Save failed', str(exc))
            return
        self._user_style_presets[name] = values
        self.delete_style_button.setEnabled(True)
        index = self.preset_combo.findData(name)
        if index < 0:
            self.preset_combo.addItem(f'My style: {name}', name)
            index = self.preset_combo.findData(name)
        self.preset_combo.setCurrentIndex(index)
        self.statusBar().showMessage(f'Saved display preset: {name}', 3500)

    def _delete_style_preset(self):
        names = list(self._user_style_presets)
        if not names:
            return
        active = self.preset_combo.currentData()
        name, ok = QInputDialog.getItem(self, 'Delete saved preset', 'Choose a preset to delete:',
                                        names, names.index(active) if active in names else 0, False)
        if not ok or name not in self._user_style_presets:
            return
        try:
            update_style_preset(self._style_storage_path(), name, None)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Delete failed', str(exc))
            return
        del self._user_style_presets[name]
        for view in self._document_views.values():
            if view.preset == name:
                view.preset = CUSTOM_KEY
                view.custom_style = snapshot(view.options)
        with QSignalBlocker(self.preset_combo):
            if self.preset_combo.currentData() == name:
                self._custom_style_state = snapshot(self.render_options)
                self.preset_combo.setCurrentIndex(self.preset_combo.findData(CUSTOM_KEY))
            self.preset_combo.removeItem(self.preset_combo.findData(name))
        self.delete_style_button.setEnabled(bool(self._user_style_presets))
        self.statusBar().showMessage(f'Deleted display preset: {name}', 3500)

    def _set_option(self, option, value):
        if option in ('bond_cutoff', 'bond_model'):
            self._change_bond_search(option, value)
            return
        setattr(self.render_options, option, value)
        if option == 'style':
            self._sync_style_widgets()
        if option in STYLE_KEYS:
            self._custom_style_state = snapshot(self.render_options)
            with QSignalBlocker(self.preset_combo):
                self.preset_combo.setCurrentIndex(self.preset_combo.findData(CUSTOM_KEY))
        if option in ('background', 'label_color', 'element_colors', 'atom_palette'):
            self._sync_color_controls()
        if option in ('highlight_size', 'highlight_brightness', 'surface_finish'):
            if self.renderer is not None and self.frame is not None:
                self.renderer.refresh_surface_finish()
                self.vtk.GetRenderWindow().Render()
            return
        if self.frame is not None:
            self.refresh_scene()

    def _change_bond_search(self, option, value):
        from .document_display import change_bond_search
        frames = [frame for _, frame in self._rule_targets(self.doc, self.current_doc)] if self.doc else []
        def report(index, total):
            ui_checkpoint('Rebuilding automatic bonds', value=index, total=total)
        with ui_operation(self, 'Rebuilding automatic bonds'):
            changed = change_bond_search(self.render_options, option, value, frames, report)
        cutoff = self.render_options.bond_cutoff
        with QSignalBlocker(self.cutoff_slider):
            self.cutoff_slider.setCenter(118 if self.render_options.bond_model == 'Covalent radii' else 88)
            self.cutoff_slider.setValue(round(cutoff * 100))
        with QSignalBlocker(self.cutoff_spin):
            self.cutoff_spin.setValue(cutoff)
        if changed and self.doc is not None:
            note = 'Automatic bonds rebuilt for the new cutoff; manual bonds retained.'
            if self.render_options.element_pair_rules:
                note += ' Explicit element-pair rules keep their own distance ranges.'
            self.statusBar().showMessage(note, 6500)
        if self.renderer is not None:
            self.renderer.periodic_preview = self.renderer.fixed_bonds = None
        if self.frame is not None:
            self.refresh_scene()

    def pick_element_colour(self):
        symbol = self.element_combo.currentText()
        if not symbol:
            return
        colors = self.render_options.element_colors
        from .style_presets import element_palette_color
        picked = QColorDialog.getColor(QColor(element_palette_color(self.render_options,symbol)),
                                       self, f'{symbol} color')
        if picked.isValid():
            self._set_option('element_colors', {**colors, symbol: picked.name()})

    def pick_background(self):
        current = QColor(self.render_options.background)
        picked = QColorDialog.getColor(current, self, 'Background color')
        if picked.isValid():
            self._set_option('background', picked.name())

    def _pick_from_canvas(self, x: float, y: float):
        """Handle a native Qt click, including placement on the camera focal plane."""
        if getattr(self,'_adding_element',None):
            self._place_element(x,y)
            return
        if self.frame is None:
            return
        if self._pick_annotation_from_canvas(x, y):return
        if self._paste_at_click(x,y):return
        from .interaction import vtk_display_from_qt
        rw = self.vtk.GetRenderWindow()
        vw, vh = rw.GetSize()
        try:
            dx, dy = vtk_display_from_qt(
                x, y, self.vtk.width(), self.vtk.height(), vw, vh)
        except ValueError:
            return
        picked = self.renderer.pick_index(dx, dy, vw, vh)
        if picked is None:
            self.statusBar().showMessage('No atom at cursor (drag to rotate; click directly on an atom).', 3000)
            return
        self.renderer.periodic_preview = None
        from .boundary_selection import toggle_atom_image, image_label
        image = toggle_atom_image(self, picked, getattr(self.renderer, 'last_pick_position', None))
        self._sync_selection_to_table(preserve_images=True)
        self.refresh_scene()
        self.statusBar().showMessage(f'Atom {image_label(self.frame, image)}', 2500)

    def _sync_selection_to_table(self, *, preserve_images=False):
        if not preserve_images:
            self._selected_atom_images = None
            self._selected_atom_image_frame = None
        if self.frame is None:
            return
        self._ignore_table = True
        scroll = self.atom_table.verticalScrollBar()
        previous_scroll = scroll.value()
        self.atom_table.blockSignals(True)
        self.atom_table.clearSelection()
        if len(self.selection) == 1:
            self.atom_table.selectRow(self.selection[0])
        elif len(self.selection) > 1:
            from PySide6.QtCore import QItemSelectionModel
            model = self.atom_table.selectionModel()
            for idx in self.selection:
                index = self.atom_table.model().index(idx, 0)
                model.select(index, QItemSelectionModel.SelectionFlag.Select |
                             QItemSelectionModel.SelectionFlag.Rows)
        self.atom_table.blockSignals(False)
        self._ignore_table = False
        if scroll.value() != previous_scroll:
            self._trajectory_table_visible()

    def _coordinate_atom_activated(self,item):
        if self.frame is None or item.column()!=0:return
        index=item.row()
        if not 0<=index<len(self.frame.symbols):return
        self.selection=[index]
        self.renderer.periodic_preview=None
        self._sync_selection_to_table();self.refresh_scene()
        self.sidebar_tabs.setCurrentWidget(self.atom_panel)
        self.atom_panel.reveal_atom(index)

    def _create_settings_window(self,panel,title,width=600,height=600):
        dialog=QDialog(self);dialog.setWindowTitle(title);dialog.resize(width,height)
        layout=QVBoxLayout(dialog)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(panel)
        layout.addWidget(scroll)
        # Enter commits a numeric edit; it must not activate an export/apply button.
        for button in panel.findChildren(QPushButton):button.setAutoDefault(False);button.setDefault(False)
        return dialog

    @staticmethod
    def _show_settings_window(dialog):
        show_dialog(dialog)

    def _table_selected(self):
        if self._ignore_table or self.frame is None:
            return
        self._selected_atom_images = None
        rows = [x.row() for x in self.atom_table.selectionModel().selectedRows()]
        # QTableWidget selection is unordered; retain prior click order where
        # possible so the first->second alignment direction stays predictable.
        requested, previous = set(rows), set(self.selection)
        self.selection = [i for i in self.selection if i in requested] + [i for i in rows if i not in previous]
        self.renderer.periodic_preview = None
        self.refresh_scene()

    def _refresh_measurement(self):
        self._refresh_selection_panels()
        frame = self.frame
        editable = frame is not None and self._active_vibration is None and not self._alignment_enabled()
        self.measurement_label.clear()
        self.measurement_value.hide();self.measurement_set.hide()
        self._measurement_context=None;self._measurement_pending=False
        self.footer_row.setVisible(frame is not None)
        self._status_message_changed(self.statusBar().currentMessage())
        if frame is None or not self.selection:
            return
        from .boundary_selection import selected_images, image_label, image_measurement, image_editable
        images = selected_images(self)
        atoms = [image_label(frame, item) for item in images]
        measurement_count = len(images)
        measurement_editable = editable and image_editable(images)
        if 2 <= measurement_count <= 4:
            try:
                quantity, value = image_measurement(frame, images)
                units = 'Å' if quantity == 'distance' else '°'
                name = {'distance': 'Bond length', 'angle': 'Bond angle', 'dihedral': 'Dihedral'}[quantity]
                self.measurement_label.setText(f'{name}  {"—".join(atoms)}')
                self.measurement_label.setToolTip('Index (1-based), [a,b,c] lattice image: ' + ' — '.join(atoms))
                with QSignalBlocker(self.measurement_value):
                    self.measurement_value.setRange(0., max(10000.,value*2) if quantity=='distance' else 180.)
                    if quantity=='angle':self.measurement_value.setRange(0.,180.)
                    elif quantity=='dihedral':self.measurement_value.setRange(-180.,180.)
                    self.measurement_value.setSuffix(' '+units)
                    self.measurement_value.setValue(value)
                    self.measurement_value.setSingleStep(.01 if quantity=='distance' else 1.)
                self.measurement_value.setEnabled(editable)
                self.measurement_value.setReadOnly(not measurement_editable)
                self.measurement_value.setButtonSymbols(
                    QDoubleSpinBox.ButtonSymbols.UpDownArrows if measurement_editable else QDoubleSpinBox.ButtonSymbols.NoButtons)
                self.measurement_set.setEnabled(measurement_editable)
                self.measurement_value.show();self.measurement_set.setVisible(measurement_editable)
                self._measurement_context=(id(self.doc),self.frame_index,tuple(self.selection))
            except (ValueError, IndexError):
                self.measurement_label.setText('Selected geometry undefined')

    def _status_message_changed(self,text):
        label=self.status_message_label
        label.setVisible(not self.footer_row.isHidden())
        label.setText(label.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,label.width()-10))
        label.setToolTip(text)

    def _measurement_value_changed(self,_value):
        self._measurement_pending=True

    def _apply_measurement_value(self):
        if not self._measurement_pending:return
        self._measurement_pending=False
        context=(id(self.doc),self.frame_index,tuple(self.selection))
        if context!=self._measurement_context or self.frame is None or not self._geometry_edit_allowed():
            self._refresh_measurement();return
        from .boundary_selection import selected_images, image_editable
        if not image_editable(selected_images(self)):
            self._refresh_measurement();return
        from .core import measure
        from .internal_coordinates import plan_internal_edit
        value=self.measurement_value.value()
        try:
            quantity,current=measure(self.frame,self.selection)
            if abs(value-current)<.00005:return
            edit=plan_internal_edit(self.frame,self.selection,value,self.render_options.bond_cutoff)
        except (ValueError,IndexError) as exc:
            QMessageBox.warning(self,'Cannot change selected geometry',str(exc))
            self._refresh_measurement();return
        self.playback.stop();self.play_btn.setText('Play')
        self._record_undo()
        self.frame.positions[:]=edit.positions
        if edit.periodic_edges is not None:self.frame.periodic_bond_snapshot=edit.periodic_edges
        self.frame.hbond_added=edit.hbond_added
        self.doc.modified=True
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage(f'Set {quantity} to {value:.4f}; moved {len(edit.moving)} atom(s). Ctrl+Z to undo.',6000)

    def _right_click_clear(self):
        if self.selection or self._selected_annotation is not None:
            self.clear_selection()
            self.statusBar().showMessage('Atom selection cleared', 2500)

    def clear_selection(self):
        if hasattr(self, '_selected_annotation'):
            self._clear_annotation_selection()
        self.selection.clear()
        self._selected_atom_images = None
        self._selected_atom_image_frame = None
        if self.renderer is not None:
            self.renderer.periodic_preview = None
        self._ignore_table = True
        self.atom_table.clearSelection()
        self._ignore_table = False
        if self.frame is not None:
            self.refresh_scene()

    def invert_selection(self):
        if self.frame is None:
            return
        selected = set(self.selection)
        self.selection = [i for i in range(len(self.frame.symbols)) if i not in selected]
        self.renderer.periodic_preview = None
        self._sync_selection_to_table()
        self.refresh_scene()

    def select_all_atoms(self):
        if self.frame is None or self._text_editor_active():
            return
        selected = list(range(len(self.frame.symbols)))
        if self.selection != selected:
            self._record_selection_undo()
            self.selection = selected
            self._sync_selection_to_table()
            self.refresh_scene()

    def _record_selection_undo(self):
        record_edit(self, ('selection', self.current_doc, self.frame_index,
                           list(self.selection), self._active_vibration))

    def _delete_shortcut(self):
        """Keep Delete available to text and numeric editors while typing."""
        focus = QApplication.focusWidget()
        if isinstance(focus, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)):
            return
        if self.delete_canvas_text():
            return
        if self.surface_hide_check.isChecked():
            return
        self.delete_selected_atoms()

    def delete_selected_atoms(self):
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or not self.selection:
            return
        from .selection_geometry import delete_selected_atoms as remove_atoms
        self._record_undo()
        count = remove_atoms(self.frame, self.selection)
        had_volume = self.doc.volume is not None
        # A field computed for the input structure no longer belongs to this model.
        self.doc.volume = None
        self.doc.modified = True
        self.selection = []
        self._fragment_gesture = None
        self.change_frame(self.frame_index)
        message = f'Deleted {count} atom(s) in the current frame. Ctrl+Z to restore.'
        if had_volume:
            message += ' The input volumetric field was detached.'
        self.statusBar().showMessage(message, 6000)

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
        from PySide6.QtWidgets import QDialogButtonBox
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

    def _prepare_geometry_edit(self):
        frame = self.frame
        from .core import freeze_bonds
        before = frame_snapshot(self.current_doc, self.frame_index, frame, self.doc,
                                self.selection, self._active_vibration)
        freeze_bonds(frame, self.render_options.bond_cutoff)
        return before

    def _record_undo(self):
        if self.frame is not None:
            record_edit(self, self._prepare_geometry_edit())

    def _refresh_frame_tree_label(self):
        item = self._frame_tree_items.get((self.current_doc, self.frame_index))
        if item is None and self.frame is not None:
            from .files_tree import FileRow
            row = self.files_tree.currentItem()
            if isinstance(row, FileRow):
                index = row.index()
                self.files_tree.model().dataChanged.emit(index, index, [Qt.ItemDataRole.DisplayRole])
            return
        if item is not None and item.parent() is not None and self.frame is not None:
            from .workflow_ui import FRAME_LABEL_ROLE, frame_tree_label
            data = item.data(0, Qt.ItemDataRole.UserRole)
            series_step = data[3] + 1 if data and len(data) > 3 and data[1] == 'series' else None
            item.setText(0, frame_tree_label(
                self.frame, self.frame_index, self.doc.format_name,
                title=item.data(0, FRAME_LABEL_ROLE), series_step=series_step))

    def build_supercell(self):
        if self.frame is None or not self._geometry_edit_allowed():
            return
        from .supercell_dialog import SupercellDialog
        dialog = SupercellDialog(self.frame, has_volume=self.doc.volume is not None, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.apply_supercell(dialog.repeats(), wrap=dialog.wrap.isChecked(), growth=dialog.growth())

    def apply_supercell(self, repeats, *, wrap=None, growth='forward'):
        if self.frame is None or not self._geometry_edit_allowed():
            return False
        from .supercell import make_supercell
        try:
            frame=self.frame;cutoff=self.render_options.bond_cutoff
            expanded = run_data_task(self,'Building supercell',lambda:make_supercell(frame,repeats,wrap=wrap,growth=growth,bond_cutoff=cutoff))
        except (ValueError, TypeError) as ex:
            QMessageBox.warning(self, 'Could not build supercell', str(ex))
            return False
        if tuple(repeats) == (1, 1, 1):
            return False
        self.playback.stop(); self.play_btn.setText('Play')
        self._record_undo()
        self.doc.frames[self.frame_index] = expanded
        self.doc.volume = None
        self.doc.modified = True
        self.selection.clear()
        self.change_frame(self.frame_index, reset_camera=growth != 'alternating')
        self.statusBar().showMessage(
            f'Supercell {" × ".join(str(n) for n in repeats)}: {len(expanded.symbols):,} atoms. '
            'Use Export structure to save; Ctrl+Z to undo.', 10000)
        return True

    def rebuild_bonds(self):
        if self.frame is None or not self._geometry_edit_allowed(): return
        from .core import freeze_bonds
        self._record_undo()
        self.frame.bond_snapshot = self.frame.periodic_bond_snapshot = None
        freeze_bonds(self.frame, self.render_options.bond_cutoff)
        self.doc.modified = True
        self.renderer.periodic_preview = None
        self.refresh_scene(); self._refresh_info()
        self.statusBar().showMessage('Bonds explicitly rebuilt from current distances. Ctrl+Z to undo.', 5000)

    def toggle_bonds(self):
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or len(self.selection) < 2:
            self.statusBar().showMessage('Select at least two atoms to edit bonds', 3000)
            return
        from .core import toggle_selected_bonds
        before = self._prepare_geometry_edit()
        try:
            action, count = toggle_selected_bonds(
                self.frame, self.selection, self.renderer.options.bond_cutoff)
        except (ValueError, IndexError) as ex:
            self.doc.frames[self.frame_index] = before[2]
            QMessageBox.warning(self, 'Bond edit failed', str(ex))
            return
        record_edit(self, before)
        self.doc.modified = True
        self.renderer.periodic_preview = None
        self.refresh_scene()
        self._refresh_info()
        self.statusBar().showMessage(
            f'Bonds {action}: {count} internal bond(s). Changes affect visualization only.', 5000)

    def toggle_hydrogen_bonds(self):
        if self._text_editor_active() or not self._geometry_edit_allowed():
            return
        if self.frame is None or len(self.selection) != 2:
            self.statusBar().showMessage('Select exactly two atoms for a hydrogen bond (Ctrl+H).', 4000)
            return
        from .hydrogen_bonds import toggle_hydrogen_bond
        self._record_undo()
        action = toggle_hydrogen_bond(self.frame, self.selection, self.render_options.hydrogen_bonds)
        self.doc.modified = True
        self.refresh_scene()
        self.statusBar().showMessage('Hydrogen bond ' + action + ' (dashed). Ctrl+Z to undo.', 5000)

    def move_selected_to_origin(self):
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or len(self.selection) != 1:
            return
        from .core import move_atom_to_origin
        self._record_undo()
        displacement = move_atom_to_origin(self.frame, self.selection[0])
        if self.doc.volume is not None:
            self.doc.volume.origin += displacement
        self.doc.modified = True
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage('Translated geometry so selected atom is at (0,0,0).', 4000)

    def align_selected_pair(self):
        if not self._geometry_edit_allowed():
            return
        if self.frame is None or len(self.selection) != 2:
            return
        from .core import align_pair_to_axis
        axis = self.align_combo.currentText()
        if self.doc.volume is not None and axis.lower() in ('a','b','c'):
            QMessageBox.warning(self, 'Volume attached',
                'Aligning to a/b/c keeps the lattice and volumetric grid fixed '
                'while rotating atoms only. This would invalidate the geometry-to-grid '
                'relationship, so alignment is disabled for files with attached volume data.')
            return
        before = self._prepare_geometry_edit()
        try:
            rotation,pivot,cell_rotated=align_pair_to_axis(self.frame, self.selection[0], self.selection[1], axis)
        except (ValueError, IndexError) as ex:
            self.doc.frames[self.frame_index] = before[2]
            QMessageBox.warning(self, 'Alignment unavailable', str(ex))
            return
        record_edit(self, before)
        if self.doc.volume is not None:
            self.doc.volume.origin=(self.doc.volume.origin-pivot)@rotation.T+pivot
            self.doc.volume.voxel_vectors=self.doc.volume.voxel_vectors@rotation.T
        self.doc.modified = True
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage(
            f'Pair aligned to {axis}; '+('complete periodic structure and cell rotated.' if cell_rotated else 'atomic positions rotated within the fixed cell.'), 6000)

    def configure_coordinate_reorientation(self):
        if not self._geometry_edit_allowed() or self.frame is None or not self.frame.symbols:return
        from .reorientation_dialog import ReorientationDialog
        dialog=ReorientationDialog(self.frame,self.selection,self)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:rotation,translation,center,details=dialog.plan()
        except ValueError as exc:QMessageBox.warning(self,'Orientation unavailable',str(exc));return
        self.apply_coordinate_reorientation(rotation,translation,nearest_origin=center,details=details)

    def apply_coordinate_reorientation(self,rotation,translation,*,nearest_origin=None,details=None):
        if not self._geometry_edit_allowed() or self.frame is None:return
        from .coordinate_reorientation import transform_complete_frame
        from .operations import run_data_task
        before = self._prepare_geometry_edit()
        source=self.frame.clone()
        def calculate():
            transform_complete_frame(source,rotation,translation,nearest_origin=nearest_origin,details=details)
            return source
        try:transformed=run_data_task(self,'Reorienting complete crystal',calculate)
        except (ValueError,IndexError) as exc:
            self.doc.frames[self.frame_index] = before[2]
            QMessageBox.warning(self,'Orientation unavailable',str(exc));return
        record_edit(self, before)
        self.doc.frames[self.frame_index]=transformed
        if self.doc.volume is not None:
            import numpy as np
            self.doc.volume.origin=self.doc.volume.origin@np.asarray(rotation).T+translation
            self.doc.volume.voxel_vectors=self.doc.volume.voxel_vectors@np.asarray(rotation).T
        self.doc.modified=True;self._fragment_gesture=None
        self._refresh_after_geometry_edit()
        self.statusBar().showMessage('Origin and axes reset with a proper rotation; coordinates, cell and grid transformed together. Ctrl+Z to undo.',7000)

    def _atom_context_from_canvas(self,x,y):
        if self.frame is None:return
        if self._annotation_context_from_canvas(x, y):return
        from .interaction import vtk_display_from_qt
        rw=self.vtk.GetRenderWindow();width,height=rw.GetSize()
        try:dx,dy=vtk_display_from_qt(x,y,self.vtk.width(),self.vtk.height(),width,height)
        except ValueError:return
        atom=self.renderer.pick_index(dx,dy,width,height)
        if atom is None:self._right_click_clear();return
        if atom not in self.selection:
            self.selection=[atom];self._sync_selection_to_table();self.refresh_scene()
        from .structure_edit_dialogs import AtomIndexDialog
        editable=self._active_vibration is None and not self._alignment_enabled()
        dialog=AtomIndexDialog(self.frame,atom,self.selection,editable=editable,parent=self)
        if dialog.exec()==QDialog.DialogCode.Accepted and editable:
            if dialog.operation=='species':self.apply_atom_species(atom,dialog.species.requested_rows())
            else:self.apply_atom_index(atom,dialog.index.value()-1,swap=dialog.swap if dialog.operation=='swap' else None)

    def apply_atom_species(self,atom,rows):
        if not self._geometry_edit_allowed() or self.frame is None:return False
        from .site_occupancy import change_site_species,description
        candidate=self.frame.clone()
        try:changed=change_site_species(candidate,atom,rows)
        except ValueError as exc:
            QMessageBox.warning(self,'Invalid element / occupancy',str(exc));return False
        if not changed:return False
        self._record_undo()
        candidate.bond_snapshot=self.frame.bond_snapshot
        candidate.periodic_bond_snapshot=self.frame.periodic_bond_snapshot
        self.doc.frames[self.frame_index]=candidate
        # A grid calculated for the old nuclear species is no longer attached
        # to this edited structure; undo restores the original grid and frame.
        self.doc.volume=None;self.doc.modified=True
        self._refresh_after_geometry_edit()
        self._refresh_frame_tree_label()
        self.statusBar().showMessage(f'Atom #{atom+1}: {description(candidate,atom)}. Current frame updated; Ctrl+Z to undo.',7000)
        return True

    def apply_atom_index(self,atom,target,*,swap=None):
        if not self._geometry_edit_allowed() or self.frame is None:return
        from .atom_indices import index_order,reorder_atoms
        try:order=index_order(len(self.frame.symbols),atom,target,swap=swap)
        except ValueError as exc:QMessageBox.warning(self,'Invalid atom index',str(exc));return
        if order==list(range(len(order))):return
        self._record_undo();mapping=reorder_atoms(self.frame,order)
        self.selection=[mapping[i] for i in self.selection]
        self.doc.modified=True;self._refresh_after_geometry_edit(preserve_results=True)
        self.statusBar().showMessage('Atom indices updated; positions and properties follow their atoms. Ctrl+Z to undo.',5000)

    def configure_vacuum(self):
        if not self._geometry_edit_allowed() or self.frame is None:return
        if self.doc.volume is not None:
            QMessageBox.warning(self,'Volume grid attached','Open a structure without a fixed volumetric grid to change the periodic cell.');return
        from .structure_edit_dialogs import VacuumDialog
        dialog=VacuumDialog(self.frame,self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.apply_vacuum(dialog.requested_gap(),dialog.selected_axis())

    def apply_vacuum(self,gap,axis=None):
        if not self._geometry_edit_allowed() or self.frame is None or self.doc.volume is not None:return
        from .vacuum import change_vacuum
        candidate=self.frame.clone()
        try:result=change_vacuum(candidate,gap,axis)
        except ValueError as exc:QMessageBox.warning(self,'Vacuum adjustment unavailable',str(exc));return
        if not result['changed']:
            self.statusBar().showMessage('Vacuum is unchanged; calculation results preserved.',5000);return
        self._record_undo();candidate.bond_snapshot=self.frame.bond_snapshot;candidate.periodic_bond_snapshot=self.frame.periodic_bond_snapshot
        self.doc.frames[self.frame_index]=candidate;self.doc.modified=True;self._refresh_after_geometry_edit()
        self._refresh_frame_tree_label()
        self.statusBar().showMessage(f'Vacuum {result["gap"]:.6f} → {gap:.6f} Å; Cartesian coordinates unchanged. Ctrl+Z to undo.',6000)

    def _coordinate_edited(self, item):
        if self._ignore_table or item.column() not in (1, 2, 3) or self.frame is None:
            return
        if not self._geometry_edit_allowed():
            self._refresh_coordinates()
            return
        try:
            number = float(item.text())
            if not __import__('math').isfinite(number):
                raise ValueError('Not finite')
        except ValueError:
            QMessageBox.warning(self, 'Invalid coordinate', 'Use a finite number in Angstrom.')
            self._refresh_coordinates()
            return
        frame = self.frame
        self._record_undo()
        frame.positions[item.row(), item.column() - 1] = number
        self.doc.modified = True
        self._refresh_after_geometry_edit()

    def undo_edit(self):
        scoped = hasattr(self, 'surface_hide_check') and self.surface_hide_check.isChecked()
        if not (scoped and self._text_editor_active()):
            self._step_edit_history(surfaces_only=scoped)

    def redo_edit(self):
        scoped = hasattr(self, 'surface_hide_check') and self.surface_hide_check.isChecked()
        if not (scoped and self._text_editor_active()):
            self._step_edit_history(redo=True, surfaces_only=scoped)

    def show_vasp_neb(self):
        from .vasp_neb_dialog import show_vasp_neb
        return show_vasp_neb(self)

    def show_cp2k_neb(self, document=None):
        from .cp2k_neb_dialog import show_cp2k_neb
        return show_cp2k_neb(self, document or self.doc)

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

    def _jump_to_result_sequence(self,document,index,sequence=(),label=''):
        if index is None or not any(doc is document for doc in self.documents):return
        if self.doc is not document:
            self._activate_document(next(i for i, doc in enumerate(self.documents) if doc is document))
        from .workflow_ui import shared_sequence
        self._result_sequence = (document, shared_sequence(self, document, sequence), label) if sequence else None
        self._jump_to_result_frame(document,index)

    def _orca_dialog(self,kind):
        if self.doc is None:return
        from .orca_analysis_dialogs import NebDialog,GoatDialog,SocDialog,HessianDialog
        doc=self.doc
        jump=lambda i,seq,label:self._jump_to_result_sequence(doc,i,seq,label)
        if kind=='neb':
            if not doc.neb_runs:return
            dialog=NebDialog(doc,jump,self)
        elif kind=='goat':
            if not doc.conformer_ensembles:return
            dialog=GoatDialog(doc,jump,self)
        elif kind=='soc':
            if not doc.soc_results:return
            dialog=SocDialog(doc,self)
        else:
            dialog=HessianDialog(doc,jump,lambda ai:self.select_vibration(next(i for i,d in enumerate(self.documents) if d is doc),ai,0),self)
        return self._show_analysis_window(dialog)

    def show_neb_results(self):return self._orca_dialog('neb')
    def show_scan_curve(self):
        doc = self.doc
        if doc is None or doc.calculation_results is None or not getattr(doc.calculation_results, 'scans', []):
            return
        from .orca_scan_dialog import ScanDialog
        return self._show_analysis_window(ScanDialog(doc, lambda index: self._jump_to_scan_frame(doc, index), self))

    def _jump_to_scan_frame(self, doc, index):
        for run in getattr(doc.calculation_results, 'scans', []):
            selected = next((point for point in run.points if point.frame_index == index), None)
            if selected is not None:
                sequence = [point.frame_index for point in run.points
                            if point.frame_index is not None and point.converged == selected.converged]
                label = f'Scan {run.index + 1} · ' + ('converged endpoints' if selected.converged else 'incomplete points')
                return self._jump_to_result_sequence(doc, index, sequence, label)
        return self._jump_to_result_frame(doc, index)

    def show_goat_results(self):return self._orca_dialog('goat')
    def show_soc_results(self):return self._orca_dialog('soc')
    def show_hessian_results(self):return self._orca_dialog('hessian')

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

    def _set_projection_mode(self, mode):
        if self.frame is None:
            return
        if mode == 'Isometry':
            from .renderer import set_isometric_view
            set_isometric_view(self.scene)
        else:
            cam = self.scene.GetActiveCamera()
            cam.SetParallelProjection(mode == 'Orthographic')
            self.scene.ResetCamera()
            self.scene.ResetCameraClippingRange()
        projection = ('Orthographic' if self.scene.GetActiveCamera().GetParallelProjection()
                      else 'Perspective')
        self.projection_actions[projection].setChecked(True)

    def set_projection(self, mode):
        self._set_projection_mode(mode)
        if self.frame is not None:
            self.vtk.GetRenderWindow().Render()

    def isometric_view(self):
        if self.frame is None:
            return
        self._set_projection_mode('Isometry')
        self.vtk.GetRenderWindow().Render()

    def reset_camera(self):
        if self.frame is None:
            return
        self.scene.ResetCamera()
        self.scene.ResetCameraClippingRange()
        self.vtk.GetRenderWindow().Render()

    def rotate_view_step(self, basis, axis, angle):
        from .camera_views import rotate_window_camera
        return rotate_window_camera(self, basis, axis, angle)

    def align_camera(self, axis):
        if axis in ('a', 'b', 'c'):
            from .camera_views import align_window_camera
            return align_window_camera(self, axis, fit=True)
        if self.frame is None or not self.frame.symbols:
            return
        import numpy as np
        directions = {
            'X': ((1, 0, 0), (0, 0, 1)),
            'Y': ((0, 1, 0), (0, 0, 1)),
            'Z': ((0, 0, 1), (0, 1, 0)),
        }
        direction, up = directions[axis]
        camera = self.scene.GetActiveCamera()
        centre = self.frame.positions.mean(axis=0)
        spread = max(2.0, float(np.ptp(self.frame.positions, axis=0).max()) * 3)
        camera.SetFocalPoint(*[float(x) for x in centre])
        camera.SetPosition(*[float(centre[i] + direction[i] * spread) for i in range(3)])
        camera.SetViewUp(*up)
        camera.SetParallelProjection(True)
        self.projection_actions['Orthographic'].setChecked(True)
        self.reset_camera()

    def _show_analysis_window(self, dialog):
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog._lele_document = self.doc
        self._analysis_windows.append(dialog)
        dialog.finished.connect(lambda _=0: self._analysis_windows.remove(dialog)
                                if dialog in self._analysis_windows else None)
        show_dialog(dialog)
        return dialog

    def show_atom_legend(self):
        if self.frame is None or self.renderer is None:
            self.statusBar().showMessage('Open a structure before showing its atom legend.',5000);return
        from .atom_legend_dialog import AtomLegendDialog
        return self._show_analysis_window(AtomLegendDialog(self))

    def show_calculation_overview(self):
        if self.doc is None:
            return
        from .results_dialog import CalculationOverview
        return self._show_analysis_window(CalculationOverview(self.doc, self))

    def show_orbital_energies(self, checked=False, *, document=None):
        doc = document if document is not None else self.doc
        if doc is None:
            return
        from .orbital_dialog import OrbitalDialog
        return self._show_analysis_window(OrbitalDialog(doc, self))

    def show_transition_results(self):
        if self.doc is None:
            return
        from .transition_dialog import TransitionDialog
        return self._show_analysis_window(TransitionDialog(self.doc, self))

    def show_nmr_results(self):
        if self.doc is None or not self.doc.nmr_results:return
        from .nmr_dialog import NMRDialog
        doc=self.doc;dialog=NMRDialog(doc,self)
        dialog.atomRequested.connect(lambda result,number:self._locate_nmr_atom(doc,result,number))
        return self._show_analysis_window(dialog)

    def _locate_nmr_atom(self,document,result_index,number):
        import numpy as np
        if not any(doc is document for doc in self.documents):return
        result=document.nmr_results[result_index];index=result.frame_index;reference=result.reference
        if index is None or reference is None or not 0<=index<len(document.frames):
            self.statusBar().showMessage('No matching source structure for this NMR dataset.',7000);return
        frame=document.frames[index]
        from .atom_indices import atom_mapping
        mapping = atom_mapping(reference, frame)
        if (mapping is None or frame.positions.shape!=reference.positions.shape
                or not np.allclose(frame.positions[list(mapping)],reference.positions,rtol=0,atol=1.e-8)):
            self.statusBar().showMessage('The source structure has been edited; NMR atom locations refer to the original output.',7000);return
        if not 1<=number<=len(frame.symbols):return
        self._jump_to_result_frame(document,index)
        selected = mapping[number-1]
        self.selection=[selected];self.renderer.periodic_preview=None;self._sync_selection_to_table();self.refresh_scene()
        self.sidebar_tabs.setCurrentWidget(self.atom_panel);self.atom_panel.reveal_atom(selected)

    def _jump_to_result_frame(self, document, frame_index):
        index = next((i for i, doc in enumerate(self.documents) if doc is document), None)
        if index is None or not 0 <= frame_index < len(document.frames):
            return
        self.playback.stop()
        self.play_btn.setText('Play')
        self.change_frame(frame_index, switch_doc=index)

    def show_energy_curve(self):
        from .result_availability import dimer_only, has_curve_data
        if not has_curve_data(self.doc):
            return
        if dimer_only(self.doc):
            return self.show_dimer_results()
        from .convergence_dialog import ConvergenceDialog
        doc = self.doc
        return self._show_analysis_window(ConvergenceDialog(doc,
            lambda index: self._jump_to_result_frame(doc, index), self))

    def show_dimer_results(self):
        from .dimer_dialog import DimerDialog
        doc = self.doc
        return self._show_analysis_window(DimerDialog(doc, lambda i: self._jump_to_result_frame(doc,i), self))

    def save_png(self,suffix=None):
        from .view_exports import save_png
        return save_png(self, suffix)

    def _update_gif_action(self):
        available = self.doc is not None and len(self._navigation_indices()) > 1
        if self._active_vibration is not None:
            _, analysis, mode = self._active_vibration
            available = available or self.doc.vibrations[analysis].modes[mode].can_animate
        self.gif_action.setEnabled(available and not self._gif_exporting)

    def save_gif(self):
        from .view_exports import save_gif
        return save_gif(self)

    def _save_gif_file(self, path, settings):
        from .view_exports import _save_gif_file
        return _save_gif_file(self, path, settings)

    def export_dialog(self):
        from .view_exports import export_dialog
        return export_dialog(self)

    def _set_light_enabled(self, index, enabled):
        values = list(self.render_options.light_enabled)
        values[index] = bool(enabled)
        self.render_options.light_enabled = tuple(values)
        if self.renderer is not None:
            self.renderer.apply_lighting()
            self.vtk.GetRenderWindow().Render()

    def show_stm(self):
        from .result_availability import can_simulate_stm
        if self.doc is None or not can_simulate_stm(self.doc):
            return
        from .stm_dialog import STMDialog
        dialog = STMDialog(self.doc, self)
        return self._show_analysis_window(dialog)

    def show_xrd(self):
        from .core import valid_lattice
        if self.frame is None or not all(self.frame.pbc) or not valid_lattice(self.frame):
            return
        from .xrd_dialog import XrdDialog
        dialog = XrdDialog(self.frame.clone(), source_path=self.doc.path, parent=self)
        return self._show_analysis_window(dialog)

    def show_licenses(self):
        from .licenses_dialog import LicensesDialog
        dialog = getattr(self, '_licenses_window', None)
        if dialog is None:
            dialog = self._licenses_window = LicensesDialog(self)
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            dialog.finished.connect(lambda _: setattr(self, '_licenses_window', None))
        return show_dialog(dialog)

    def help_dialog(self):
        from .window_help import help_dialog
        return help_dialog(self)

    def dragEnterEvent(self, event):
        if (not self._closing and event.possibleActions() & Qt.DropAction.CopyAction
                and any(url.isLocalFile() for url in event.mimeData().urls())):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        # Windows keeps the source application's native drag call active until
        # this callback returns. Never parse, render, stat network paths or enter
        # a progress/error dialog's nested event loop while handling the drop.
        paths = tuple(url.toLocalFile() for url in event.mimeData().urls()
                      if url.isLocalFile() and url.toLocalFile())
        if self._closing or not paths or not event.possibleActions() & Qt.DropAction.CopyAction:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        QTimer.singleShot(0, self, lambda: self._open_dropped_paths(paths))

    def _open_dropped_paths(self, paths):
        if not self._closing:
            self.open_paths(paths)

    def closeEvent(self, event):
        if getattr(self, '_batch_exporting', False):
            if self._batch_progress is not None:
                self._batch_progress.cancel()
            event.ignore()
            return
        if self._png_exporting:
            event.ignore()
            return
        if self._gif_exporting:
            self._gif_close_requested = True
            if self._gif_progress is not None:
                self._gif_progress.cancel()
            event.ignore()
            return
        self._closing = True
        self._cancel_file_imports()
        self.welcome_page.music.stop()
        self._stop_startup()
        self.playback.stop()
        self.vibration_timer.stop()
        if self.axes_widget is not None and self.axes_widget.GetEnabled():
            self.axes_widget.SetEnabled(0)
        if getattr(self, '_annotation_manager', None) is not None:
            self._annotation_manager.clear()
        if self.vtk is not None:
            self.vtk.GetRenderWindow().Finalize()
            self.vtk.TerminateApp()
        super().closeEvent(event)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('LELE.Explorer')
    app = QApplication([sys.argv[0], *argv])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_FULL_NAME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(str(ICON_PATH)))
    app.setStyle('Fusion')
    window = LELEWindow.desktop(argv)
    window.showMaximized()
    return app.exec()
