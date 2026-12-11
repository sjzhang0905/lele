"""File-tree actions operate on loaded documents, never on source-file bytes."""
from pathlib import Path

from PySide6.QtCore import Qt, QSignalBlocker, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMenu

from .dialog_policy import QFileDialog, QInputDialog, QMessageBox
from .edit_history import history_document
from .operations import run_data_task, ui_busy
from .output_text import LoadCancelled


def remap_undo_after_unload(items, removed):
    """Retain other documents' edit histories after compacting document indices."""
    def shifted(value):
        return value - (value > removed)

    def vibration(value):
        return (shifted(value[0]), *value[1:]) if value is not None else None

    result = []
    for item in items:
        row = list(item)
        named = isinstance(row[0], str)
        index_slot = 1 if named else 0
        if row[index_slot] == removed:
            continue
        row[index_slot] = shifted(row[index_slot])
        if not named:
            row[6] = vibration(row[6])
        elif row[0] in ('selection', 'appearance'):
            row[4] = vibration(row[4])
            if row[0] == 'appearance':
                row[5] = [(kind, (shifted(key[0]), *key[1:]) if kind == 'preview' else key, styles)
                          for kind, key, styles in row[5]]
        elif row[0] == 'pair_rules':
            row[7] = vibration(row[7])
        result.append(tuple(row))
    return result


class LoadedDocumentActions:
    def _browse_data_arrow(self, offset, *, tree_item=None):
        if self.doc is None:
            return False
        head = self.files_tree.topLevelItem(self.current_doc)
        collapsed = head is not None and not head.isExpanded()
        if collapsed and len(self.documents) > 1:
            target = max(0, min(len(self.documents) - 1, self.current_doc + offset))
            if target != self.current_doc:
                self.files_tree.setCurrentItem(self.files_tree.topLevelItem(target))
            return True
        if tree_item is not None and not collapsed and tree_item is not head:
            return False  # Child rows include frequencies and analyses with native tree navigation.
        if self.frame is None or self._active_vibration is not None:
            return False
        sequence = self._navigation_indices()
        if len(sequence) < 2:
            return False
        index = sequence.step(self.frame_index, offset)
        if index != self.frame_index or (tree_item is head and not collapsed):
            self.change_frame(index)
        return True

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
                handlers = {
                    'vtst_dimer': self.show_dimer_results, 'neb': self.show_neb_results,
                    'goat': self.show_goat_results, 'soc': self.show_soc_results,
                    'hessian': self.show_hessian_results, 'multireference': self.show_multireference,
                    'ssneb': lambda: self.show_ssneb(self.documents[doc_index]),
                }
                handlers[kind]()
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

    def _install_document(self, new_doc):
        self._ensure_workspace()
        self._ensure_field_panel()
        index = len(self.documents)
        previous = self.current_doc
        if id(new_doc) not in self._document_views:
            self._document_views[id(new_doc)] = self._new_document_view(new_doc)
        self.documents.append(new_doc)
        try:
            self._add_document_tree(index, new_doc)
            self.change_frame(max(0, len(new_doc.frames) - 1), switch_doc=index, reset_camera=True)
        except Exception:
            # File parsing can succeed even when scene construction cannot.
            # Do not commit a failed document or leave its indices in the tree.
            self._discard_failed_import(index, previous)
            raise
        modes = sum(len(a.modes) for a in new_doc.vibrations)
        suffix = f' • {modes} vibrational modes' if modes else ''
        detail=(f'{len(new_doc.frames)} frame(s) • {len(new_doc.frames[0].symbols)} atoms' if new_doc.frames else 'calculation results • no structure')
        self.statusBar().showMessage(f'Opened {new_doc.path.name} • {detail}{suffix}')

    def _discard_failed_import(self, index, previous):
        failed = self.documents.pop(index)
        changed = self._view_document is failed or self.current_doc == index
        if changed:
            self._view_document = self._scene_document = None
            self._active_vibration = self._vibration_reference = None
            self._energy_only_context = self._result_sequence = None
            self.current_doc = -1
        if self._document_index(failed) is None:
            for name in ('_document_views', '_document_labels', '_sequence_cache'):
                getattr(self, name, {}).pop(id(failed), None)
        self._replace_loaded_document_tree(self._loaded_tree_expansion_state())
        if previous < 0:
            self._show_no_loaded_documents()
        elif changed:
            state = self._document_views[id(self.documents[previous])]
            selection = list(state.selection)
            self._open_document_location(previous, state.location)
            if self.frame is not None and selection:
                self.selection = selection
                self._sync_selection_to_table()
                self.refresh_scene()
        else:
            # The earlier file was still active when tree creation failed.
            self._open_document_location(previous, self._current_location())

    def _document_heading(self, document):
        name = self._document_labels.get(id(document), document.path.name)
        kind = document.format_name + (' · results only' if not document.frames else '')
        if getattr(self._document_views.get(id(document)), 'cohp', None) is not None:
            kind += ' · COHP'
        if getattr(self._document_views.get(id(document)), 'dos', None) is not None:
            kind += ' · DOS'
        if getattr(self._document_views.get(id(document)), 'bands', None) is not None:
            kind += ' · Bands'
        if document.multireference and 'multireference' not in kind.lower():
            kind += ' · ORCA multireference'
        if document.ssneb is not None and document.frames:
            kind += f' · step {document.frames[0].info.get("ssneb_step", "?")}'
        if document.format_name == 'CP2K NEB path' and document.frames:
            kind += f' · step {document.frames[0].info.get("cp2k_neb_step", "?")}'
        return f'{name}  ({kind})'

    def _document_index(self, document):
        return next((i for i, candidate in enumerate(self.documents) if candidate is document), None)

    def _loaded_file_menu(self, document):
        menu = QMenu(self.files_tree)
        from .document_associations import add_association_actions
        add_association_actions(menu, self, document)
        menu.addAction('Rename…', lambda: self._rename_loaded_document(document))
        menu.addAction('Remove from loaded files', lambda: self._unload_document(document))
        menu.addSeparator()
        menu.addAction('Open containing folder', lambda: self._open_document_folder(document))
        return menu

    def _associate_charges(self, document):
        from .charge_workflow import associate_charges
        return associate_charges(self, document)

    def _associate_loaded_file(self, document, filename=None):
        from .result_availability import association_role
        role = association_role(document)
        if not role or self._document_index(document) is None or ui_busy():
            return False
        if filename is None:
            if role == 'output':
                title, types = ('Associate position trajectory or CP2K input',
                                'Trajectories and inputs (*.xyz *.extxyz *.log *.trj *.inp *.restart input);;All files (*)')
            else:
                title, types = ('Associate calculation output or CP2K input',
                                'Calculation files (*.out *.log *.output *.txt *.inp *.restart input);;All files (*)')
            if role == 'trajectory' and len(document.frames) == 1 and not any(document.frames[0].pbc):
                filename, _ = QFileDialog.getOpenFileNames(self, 'Associate calculation files or input',
                                                         str(document.path.parent), types)
            else:
                filename, _ = QFileDialog.getOpenFileName(self, title, str(document.path.parent), types)
        if not filename:
            return False
        selected = filename if isinstance(filename,(list,tuple)) else [filename]
        paths = [Path(name).expanduser().resolve() for name in selected]
        other = paths[0]
        if role == 'trajectory':
            from .multireference_workflow import associate, is_orca_source
            if is_orca_source(other):
                return bool(associate(self, document, paths))
        if len(paths) > 1:
            QMessageBox.warning(self, 'Associate files', 'Choose a single trajectory companion or a set of ORCA multireference files.')
            return False
        from .cell_reference import accepts_cell_reference, merge_references
        if (accepts_cell_reference(document) and
                (other.suffix.lower() in ('.inp', '.in', '.restart', '.cell', '.cif') or
                 '.restart-' in other.name.lower() or other.name.lower() == 'input')):
            return self._associate_unit_cell(document, other)
        from .trajectory_link import link_trajectory
        output, positions = (document.path, other) if role == 'output' else (other, document.path)
        companion = next((d for d in self.documents if d is not document and d.path == other
                          and not d.modified and not d.annotations), None)
        reference = merge_references(companion.cell_reference if companion else {}, document.cell_reference)
        try:
            linked = run_data_task(self, 'Matching trajectory to calculation steps',
                                   lambda: link_trajectory(output, positions, cell_reference=reference),
                                   cancellable=True)
        except LoadCancelled:
            return False
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.warning(self, 'Could not associate files', str(error))
            return False
        if self._closing or self._document_index(document) is None:
            return False
        # Keep independently edited copies, including document annotations.
        primary = document if not document.modified and not document.annotations else companion
        if primary is None:
            self._attach_loaded_document(linked)
        else:
            self._unload_document(primary, replacement=linked)
        if companion is not None and companion is not primary:
            self._unload_document(companion)
        self.statusBar().showMessage(linked.calculation_results.note.split('. ')[0] +
            f' · {linked.trajectory_link["matched"]} matched steps', 8000)
        return True

    def _associate_unit_cell(self, document, filename=None):
        from .cell_reference import accepts_cell_reference, apply_cell_reference, read_cell_reference
        from .lattice_tiles import ONE_CELL
        index = self._document_index(document)
        if index is None or not accepts_cell_reference(document) or ui_busy():
            return False
        if filename is None:
            filename, _ = QFileDialog.getOpenFileName(
                self, 'Associate unit cell', str(document.path.parent),
                'CP2K input, cell history or reference cell (*.cell *.CELL *.cif *.CIF *.inp *.INP *.in input *.restart *.restart-*);;All files (*)')
        if not filename:
            return False
        try:
            reference = run_data_task(self, 'Reading reference unit cell',
                                      lambda: read_cell_reference(filename), cancellable=True)
            if self._closing or self._document_index(document) is None:
                return False
            apply_cell_reference(document, reference)
        except LoadCancelled:
            return False
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.warning(self, 'Could not associate unit cell', str(error))
            return False
        view = self._document_views.get(id(document))
        lattice = (('cell' in reference or 'cells_by_step' in reference)
                   and not document.cell_reference.get('missing_history'))
        if view is not None and lattice:
            view.options.boundary_enabled = True
            view.options.boundary_preserve_origin = False
            view.options.boundary_bounds = ONE_CELL
            view.camera = None
        target = self.frame_index if document is self.doc else getattr(view, 'frame_index', 0)
        self.change_frame(target, switch_doc=index, reset_camera=lattice)
        if lattice:
            self.boundary_panel.set_values(ONE_CELL, False)
        spec = reference.get('input_constraints', {})
        detail = ' · CP2K fixed atoms by index' if spec.get('selectors') else ''
        if spec.get('notes'):
            detail += ' · ' + ' '.join(spec['notes'])
        if document.cell_reference.get('missing_history'):
            detail += ' · Associate the numbered .cell history for lattice vectors'
        self.statusBar().showMessage(f'Associated {Path(filename).name} with {document.path.name}{detail}', 10000)
        return True

    def _loaded_file_context_menu(self, position):
        if ui_busy() or self._png_exporting or self._gif_exporting or self._batch_exporting:
            return
        item = self.files_tree.itemAt(position)
        if item is None:
            return
        while item.parent() is not None:
            item = item.parent()
        index = self.files_tree.indexOfTopLevelItem(item)
        if 0 <= index < len(self.documents):
            menu = self._loaded_file_menu(self.documents[index])
            menu.exec(self.files_tree.viewport().mapToGlobal(position))
            menu.deleteLater()

    def _rename_loaded_document(self, document, name=None):
        index = self._document_index(document)
        if index is None:
            return False
        if name is None:
            name, accepted = QInputDialog.getText(self, 'Rename loaded file', 'Display name:',
                text=self._document_labels.get(id(document), document.path.name))
            if not accepted:
                return False
        name = str(name).strip()
        index = self._document_index(document)
        if not name or index is None:
            return False
        self._document_labels[id(document)] = name
        self.files_tree.topLevelItem(index).setText(0, self._document_heading(document))
        return True

    def _open_document_folder(self, document):
        folder = Path(document.path).expanduser().resolve().parent
        if not folder.is_dir():
            QMessageBox.information(self, 'Folder unavailable', f'The source folder is unavailable:\n{folder}')
            return False
        opened = QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        if not opened:
            QMessageBox.warning(self, 'Could not open folder', str(folder))
        return opened

    def _loaded_tree_expansion_state(self):
        # Lazy item callbacks capture document indices, so rebuilding is safer
        # than changing the data role on only the currently materialized items.
        expanded = {}
        def collect(item, path, paths):
            if item.isExpanded():
                paths.add(path)
                for child in item.branches():
                    collect(child, path + (child.text(0),), paths)
        for index, document in enumerate(self.documents):
            head = self.files_tree.topLevelItem(index)
            paths = set()
            if head is not None:
                collect(head, (), paths)
            expanded[id(document)] = paths
        return expanded

    def _replace_loaded_document_tree(self, expanded):
        def restore(item, path, paths):
            item.setExpanded(path in paths)
            if path in paths:
                for child in item.branches():
                    restore(child, path + (child.text(0),), paths)
        with QSignalBlocker(self.files_tree):
            self.files_tree.clear()
            self._frame_tree_items = {}; self._vibration_tree_items = {}
            self._series_tree_items = {}; self._sequence_ranges = {}; self._tree_sequences = {}
            for index, document in enumerate(self.documents):
                self._add_document_tree(index, document)
                restore(self.files_tree.topLevelItem(index), (), expanded.get(id(document), {()}))

    def _unload_document(self, document, *, replacement=None):
        index = self._document_index(document)
        if index is None or ui_busy() or self._png_exporting or self._gif_exporting or self._batch_exporting:
            return False
        for dialog in list(self._analysis_windows):
            if getattr(dialog, '_lele_document', None) is document:
                dialog.close()
        if self.renderer is not None and self.doc is document:
            self.renderer.cohp = None
        active = self.doc
        self._remember_document_view()
        expanded = self._loaded_tree_expansion_state()
        cursor = self.files_tree.currentIndex()
        current_path = []
        while cursor.isValid() and cursor.parent().isValid():
            current_path.append(cursor.row())
            cursor = cursor.parent()
        restore_cursor = cursor.isValid() and cursor.row() == self.current_doc
        if document is active:
            self.playback.stop(); self.play_btn.setText('Play')
            self._leave_vibration()
            self.selection.clear()
            self.cancel_pointer_action()
            self._fragment_gesture = self._pending_paste = None
            self._energy_only_context = None
            self._view_document = self._scene_document = None
            self._pending_view_camera = None
            self._plane_fit = self._plane_context = None
        shift = 1 if replacement is None else 0
        if replacement is None:
            self.documents.pop(index)
            self.undo_stack = remap_undo_after_unload(self.undo_stack, index)
            self.redo_stack = remap_undo_after_unload(self.redo_stack, index)
        else:
            self.documents[index] = replacement
            self.undo_stack = [item for item in self.undo_stack if history_document(item) != index]
            self.redo_stack = [item for item in self.redo_stack if history_document(item) != index]
            state = self._document_views.get(id(document))
            if state is not None and document.frames:
                state.document = replacement
                if replacement.cell_reference and not document.cell_reference:
                    from .lattice_tiles import ONE_CELL
                    state.options.boundary_enabled = True
                    state.options.boundary_preserve_origin = False
                    state.options.boundary_bounds = ONE_CELL
                    state.camera = None
                self._document_views[id(replacement)] = state
            if id(document) in self._document_labels:
                self._document_labels[id(replacement)] = self._document_labels[id(document)]
            expanded[id(replacement)] = {()}
        for name in ('_document_views', '_document_labels', '_trajectory_alignments',
                     '_geometry_parameters', '_sequence_cache'):
            getattr(self, name, {}).pop(id(document), None)
        self._aligned_documents.discard(id(document))
        self._vibration_references = {(di - shift * (di > index), ai): frame
            for (di, ai), frame in self._vibration_references.items() if di != index}
        if self._active_vibration is not None:
            di, *rest = self._active_vibration
            self._active_vibration = (di - shift * (di > index), *rest)
        if self._energy_only_context is not None:
            di, step = self._energy_only_context
            self._energy_only_context = (di - shift * (di > index), step)
        sequence = getattr(self, '_result_sequence', None)
        if sequence is not None and sequence[0] is document:
            self._result_sequence = None
        self.current_doc = (-1 if document is active else self._document_index(active))
        self._replace_loaded_document_tree(expanded)
        if replacement is not None:
            self.change_frame(max(0, len(replacement.frames)-1), switch_doc=index,
                              reset_camera=id(replacement) not in self._document_views)
        elif not self.documents:
            self._show_no_loaded_documents()
        elif document is active:
            next_index = min(index, len(self.documents) - 1)
            self._return_to_document(next_index)
        else:
            # Keep the current view, selected atoms, animation and sequence.
            # Restore the matching energy/mode/frame item without reactivation.
            if restore_cursor:
                # The active document has not changed. Follow its child rows
                # directly, even for a virtual leaf at the end of a trajectory.
                target = self.files_tree.topLevelItem(self.current_doc)
                for row in reversed(current_path):
                    if row >= target.childCount():
                        break
                    target = target.child(row)
                with QSignalBlocker(self.files_tree):
                    self.files_tree.setCurrentItem(target)
            # Multi-file commands depend on the entire list, including files
            # removed without a frame change. Do not redraw the active scene.
            from .window_menus import update_commands
            update_commands(self)
        self.statusBar().showMessage(f'Unloaded {document.path.name}', 5000)
        return True

    def _show_no_loaded_documents(self):
        from . import APP_TITLE
        self.setWindowTitle(APP_TITLE)
        self.current_doc = -1; self.frame_index = 0
        self._statistics_pair = None
        self._selected_atom_images = self._selected_atom_image_frame = None
        self._project_path = None
        self._result_sequence = None
        self._set_frame_controls_enabled(False)
        self.fps_spin.setEnabled(False); self.charge_spin.setEnabled(False)
        with QSignalBlocker(self.frame_spin):
            self.frame_spin.setRange(0, 0)
        self.frame_count_label.setText('No file loaded')
        self._refresh_coordinates(); self._refresh_measurement()
        self.info_view.clear(); self.summary_label.clear()
        self.results_only_info.clear()
        if self.renderer is not None:
            self.renderer.detach_corner_labels()
            self.renderer.clear()
            self.renderer.measured_segment = None
            self.renderer.frame = self.renderer.source_frame = self.renderer.volume = None
            self.renderer.boundary_display = self.renderer.periodic_preview = None
            self.renderer._boundary_cache = None
        if self.axes_widget is not None and self.axes_widget.GetEnabled():
            self.axes_widget.SetEnabled(0)
        self.refresh_scene(); self._update_gif_action()
        self.canvas_stack.setCurrentWidget(self.welcome_page)
