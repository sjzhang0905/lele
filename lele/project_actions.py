"""Project save/open actions with complete in-memory scientific snapshots."""
from copy import deepcopy
from pathlib import Path
from .dialog_policy import QFileDialog, QMessageBox
from .operations import run_data_task,gui_operation
from .output_text import LoadCancelled


def camera_data(camera):
    if camera is None:return None
    return dict(position=camera.GetPosition(), focal_point=camera.GetFocalPoint(),
        view_up=camera.GetViewUp(), parallel_projection=bool(camera.GetParallelProjection()),
        parallel_scale=camera.GetParallelScale(), view_angle=camera.GetViewAngle(),
        clipping_range=camera.GetClippingRange(), window_center=camera.GetWindowCenter())


def camera_from_data(data):
    if data is None:return None
    from vtkmodules.vtkRenderingCore import vtkCamera
    camera = vtkCamera()
    camera.SetPosition(*data['position']);camera.SetFocalPoint(*data['focal_point']);camera.SetViewUp(*data['view_up'])
    camera.SetParallelProjection(data['parallel_projection']);camera.SetParallelScale(data['parallel_scale'])
    camera.SetViewAngle(data['view_angle']);camera.SetClippingRange(*data['clipping_range'])
    camera.SetWindowCenter(*data.get('window_center', (0., 0.)))
    return camera


class ProjectActions:
    def open_project_dialog(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open LELE project', '', 'LELE project (*.lele)')
        if path:self.open_path(path)

    def save_project_dialog(self, *, force_dialog=False):
        if not self.documents:return False
        path = self._project_path
        if path is None or force_dialog:
            default = str(path) if path is not None else str(self.doc.path.with_suffix('.lele'))
            name, _ = QFileDialog.getSaveFileName(self, 'Save LELE project', default, 'LELE project (*.lele)')
            if not name:return False
            path = Path(name)
            if path.suffix.lower() != '.lele':path = Path(str(path)+'.lele')
        return self.save_project_to(path)

    def _project_state(self):
        self._remember_document_view()
        entries = []
        for index, document in enumerate(self.documents):
            if document.project_original_path is None:document.project_original_path = str(document.path)
            view = self._document_views.get(id(document))
            if view is None:
                view = self._new_document_view(document)
            entries.append(dict(document=document, options=view.options,
                display_name=self._document_labels.get(id(document), ''),
                custom_style=view.custom_style, preset=view.preset, camera=camera_data(view.camera),
                view_controls=view.controls,
                view_location=view.location.record() if document is not self.doc and view.location is not None else None,
                frame_index=self.frame_index if document is self.doc else view.frame_index,
                alignment=self._trajectory_alignments.get(id(document)),
                alignment_enabled=id(document) in self._aligned_documents,
                geometry_parameters=self._geometry_parameters.get(id(document), []),
                vibration_references={ai:frame for (di, ai), frame in self._vibration_references.items() if di == index}))
            if view.bond_order_tables:
                entries[-1]['bond_order_tables'] = view.bond_order_tables
            if view.state_source is not None:
                owner = view.state_source()
                source_index = next((j for j,d in enumerate(self.documents) if d is owner),None)
                if source_index is not None:
                    entries[-1]['state_source_index'] = source_index
        controls = self.vibration_controls
        sequence = getattr(self, '_result_sequence', None)
        if sequence is not None:
            document, indices, label = sequence
            sequence = (document, tuple(indices), label)
        return dict(documents=entries, current_document=self.current_doc, selection=list(self.selection),
            active_vibration=self._active_vibration, energy_only_context=self._energy_only_context,
            result_sequence=sequence, vibration_controls=dict(
                amplitude=controls.amplitude.value(), speed=controls.speed.value(),
                arrow_length=controls.arrow_length.value(), arrows=controls.arrows_check.isChecked(),
                selected_arrows=controls.selected_arrows_check.isChecked()))

    def save_project_to(self, path):
        if not self.documents:return False
        from .project_file import save_project
        state=self._project_state()
        try:run_data_task(self,'Saving project',lambda:save_project(path,state),cancellable=True)
        except LoadCancelled:return False
        except (ValueError, TypeError, OSError) as exc:
            QMessageBox.warning(self, 'Could not save project', str(exc));return False
        self._project_path = Path(path)
        self.statusBar().showMessage(f'Saved project with {len(self.documents)} document(s): {Path(path).name}', 7000)
        return True

    def _load_project_path(self, path):
        self._ensure_workspace()
        self._ensure_field_panel()
        from .project_file import load_project
        def read_state():
            from .core import prepare_view_neighbors
            state = load_project(path)
            entry = state['documents'][state.get('current_document', 0)]
            frames = entry['document'].frames
            if frames:
                prepare_view_neighbors(frames[entry.get('frame_index', 0)])
            return state

        try:state = run_data_task(self,'Opening project',read_state,cancellable=True)
        except LoadCancelled:return False
        except (ValueError, TypeError, OSError) as exc:
            QMessageBox.warning(self, 'Could not open project', str(exc));return False
        from .view_location import ViewLocation
        from .document_view import DocumentView
        from .style_presets import CUSTOM_KEY
        offset = len(self.documents)
        for i, entry in enumerate(state['documents']):
            document = entry['document'];original = str(document.path)
            if not document.path.exists():
                name = original.replace('\\', '/').rsplit('/', 1)[-1]
                document.path = Path(path).resolve().parent/name
            document.project_original_path = document.project_original_path or original
            preset = entry.get('preset', CUSTOM_KEY)
            custom = entry.get('custom_style', {})
            if self.preset_combo.findData(preset) < 0:
                from .style_presets import snapshot
                preset, custom = CUSTOM_KEY, snapshot(entry['options'])
            view = DocumentView(document, entry['options'], custom, preset,
                camera_from_data(entry.get('camera')), entry.get('frame_index', 0),
                controls=entry.get('view_controls', state.get('vibration_controls', {})))
            tables = entry.get('bond_order_tables')
            if isinstance(tables,dict):
                view.bond_order_tables = tables
            source_index = entry.get('state_source_index')
            if isinstance(source_index,int) and 0 <= source_index < len(state['documents']):
                from weakref import ref
                view.state_source = ref(state['documents'][source_index]['document'])
                view.saved_state = True
            if entry.get('view_location') is not None:
                view.location = ViewLocation.from_record(entry['view_location'], document)
            self._document_views[id(document)] = view
            display_name = entry.get('display_name', '')
            if isinstance(display_name, str) and display_name.strip():
                self._document_labels[id(document)] = display_name.strip()
            self.documents.append(document);self._add_document_tree(offset+i, document)
            alignment = entry.get('alignment')
            if alignment is not None:self._trajectory_alignments[id(document)] = alignment
            if entry.get('alignment_enabled'):self._aligned_documents.add(id(document))
            self._geometry_parameters[id(document)] = entry.get('geometry_parameters', [])
            for ai, frame in entry.get('vibration_references', {}).items():self._vibration_references[offset+i, ai] = frame
        active = offset+state.get('current_document', 0)
        entry = state['documents'][active - offset]
        view = self._document_views[id(entry['document'])]
        location = view.location or ViewLocation.capture(entry['document'], active - offset, view.frame_index,
            state.get('result_sequence'), state.get('active_vibration'), state.get('energy_only_context'))
        self._open_document_location(active, location)
        if self.frame is not None:
            self.selection = [int(i) for i in state.get('selection', []) if 0 <= int(i) < len(self.frame.symbols)]
            # Entering a frequency reference may fit the camera. Restore the
            # saved view after the final source/mode and selection are active.
            self._pending_view_camera = camera_from_data(state['documents'][self.current_doc-offset].get('camera'))
            self._sync_selection_to_table();self.refresh_scene()
        self._refresh_info()
        self._project_path = Path(path) if offset == 0 else None
        self.statusBar().showMessage(f'Opened project: {len(state["documents"])} document(s) added; stored structures, results and views restored.', 8000)
        return True
