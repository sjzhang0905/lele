"""Crystal display and geometry actions. Scientific imports wait until a structure exists."""
from copy import deepcopy
from .dialog_policy import QDialog, QMessageBox
from .operations import run_data_task
from .edit_history import record_edit
from PySide6.QtGui import QAction
from .crystal_settings import POLYHEDRA_KEYS


class CrystalActions:
    def _install_crystal_controls(self):
        # Keep internal action handles for capability checks; a single menu
        # entry opens all crystal tabs rather than three duplicate entrances.
        self.lattice_planes_action = QAction('Lattice planes / cuts…', self)
        self.lattice_planes_action.triggered.connect(lambda:self._show_crystal_tools(0))
        self.polyhedra_action = QAction('Coordination polyhedra…', self)
        self.polyhedra_action.triggered.connect(lambda:self._show_crystal_tools(1))
        self.lattice_planes_action.setEnabled(False);self.polyhedra_action.setEnabled(False)

    def convert_crystal_cell(self):
        if self.frame is None:
            return
        from .cell_conversion_dialog import CellConversionDialog
        from .core import Document
        source = self.doc
        frame = self.frame
        dialog = CellConversionDialog(frame, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.conversion is None:
            return
        result = dialog.conversion
        suffix = result.mode.lower().replace(' ', '_')
        path = source.path.with_name(source.path.stem + '_' + suffix + '.cif')
        derived = Document(path, result.mode, [result.frame], modified=True)
        self._attach_loaded_document(derived)
        return derived

    @property
    def crystal_panel(self):
        self._ensure_crystal_panel()
        return self._crystal_panel

    @property
    def crystal_window(self):
        self._ensure_crystal_panel()
        return self._crystal_window

    def _ensure_crystal_panel(self):
        if hasattr(self, '_crystal_panel'):
            return
        from .crystal_panel import CrystalPanel
        self._crystal_panel = CrystalPanel()
        self._crystal_window = self._create_settings_window(self._crystal_panel, 'Crystal tools', 760, 650)
        planes = self.crystal_panel.planes
        planes.applyRequested.connect(self._apply_lattice_planes)
        planes.normalRequested.connect(self._view_lattice_normal)
        planes.centerRequested.connect(self._center_lattice_plane)
        planes.previewChanged.connect(self._update_lattice_plane_info)
        self.crystal_panel.polyhedra.applyRequested.connect(self._apply_polyhedra)
        self.crystal_panel.rules.applyRequested.connect(self._apply_element_pair_rules)
        self.crystal_panel.polyhedra.analyze.clicked.connect(self.show_polyhedron_analysis)
        self.crystal_panel.set_values(self.render_options)
        if self.doc is not None:
            self._refresh_crystal_controls()

    def _show_crystal_tools(self, index):
        self.crystal_panel.tabs.setCurrentIndex(index)
        self._show_settings_window(self.crystal_window)

    def _apply_lattice_planes(self, values):
        if self.frame is None:return
        from .crystal_planes import validate_planes, prepare_planes
        try:
            records = validate_planes(values)
            prepare_planes(self.frame.cell, records)
        except (ValueError, TypeError) as exc:
            QMessageBox.warning(self, 'Invalid Miller planes', str(exc));return False
        self.render_options.lattice_planes = records
        selected = self.crystal_panel.planes.table.currentRow()
        self.crystal_panel.planes.set_values(records)
        if records:self.crystal_panel.planes.table.selectRow(max(0, min(selected, len(records)-1)))
        self.refresh_scene();return True

    def _apply_polyhedra(self, values):
        if self.frame is None:return
        from .polyhedra import validate_polyhedra
        candidate = deepcopy(self.render_options)
        for key in POLYHEDRA_KEYS:setattr(candidate, key, values[key])
        try:validate_polyhedra(candidate)
        except ValueError as exc:
            QMessageBox.warning(self, 'Invalid polyhedra settings', str(exc));return False
        for key in POLYHEDRA_KEYS:setattr(self.render_options, key, getattr(candidate, key))
        self._set_option('style', 'Polyhedral');self._sync_style_widgets()
        self.crystal_panel.polyhedra.set_values(self.render_options);return True

    def _refresh_crystal_controls(self):
        frame = self.frame
        has_atoms = frame is not None and bool(frame.symbols)
        periodic = False
        if has_atoms:
            from .core import valid_lattice
            periodic = valid_lattice(frame)
        self.crystal_action.setEnabled(has_atoms)
        self.lattice_planes_action.setEnabled(periodic)
        self.polyhedra_action.setEnabled(has_atoms)
        if not hasattr(self, '_crystal_panel'):
            return
        self.crystal_panel.planes.setEnabled(periodic)
        self.crystal_panel.polyhedra.setEnabled(has_atoms)
        self.crystal_panel.rules.setEnabled(has_atoms)
        self.crystal_panel.rules.info.setText(f'{len(self.render_options.element_pair_rules)} applied rules · B ordinary bonds · P polyhedron coordination')
        self._update_lattice_plane_info()
        if not has_atoms:self.crystal_panel.polyhedra.info.setText('Open a structure to display coordination polyhedra.');return
        if self.render_options.style == 'Polyhedral':
            counts = {}
            for item in self.renderer.polyhedra:
                n = len(item['source'].ligand_indices);counts[n] = counts.get(n, 0)+1
            summary = ', '.join(f'CN {n}: {count}' for n, count in sorted(counts.items()))
            text = f'{len(self.renderer.polyhedra)} polyhedra (before cuts)'+(' · '+summary if summary else '')
            if not counts:text += '\nNo non-collinear ligand shells match these settings. Adjust centers, ligands or distances.'
        else:text = 'Choose Polyhedral style or press Apply.'
        text += '\nElements: '+', '.join(dict.fromkeys(frame.symbols))
        self.crystal_panel.polyhedra.info.setText(text)

    def show_polyhedron_analysis(self):
        if self.doc is None or not self.doc.frames:return
        from .polyhedron_dialog import PolyhedronDialog
        return self._show_analysis_window(PolyhedronDialog(self.doc, self))

    def _update_lattice_plane_info(self):
        panel = self.crystal_panel.planes
        if self.frame is None:
            panel.info.setText('Open a periodic structure to define Miller planes.');return
        from .core import valid_lattice
        if not valid_lattice(self.frame):
            panel.info.setText('Miller planes require a periodic structure with a valid cell.');return
        p = panel.selected_plane()
        if p is None:
            panel.info.setText('Press New to add a Miller plane.');return
        from .crystal_planes import miller_plane
        try:
            plane = miller_plane(self.frame.cell, p['hkl'], p['offset'], p['unit'])
            text = f'd(hkl) = {plane.spacing:.6f} Å\nSigned distance = {plane.distance:.6f} Å'
            text += f'\nh·x + k·y + l·z = {plane.distance/plane.spacing:.6g} (fractional coordinates)'
        except ValueError as exc:text = str(exc)
        panel.info.setText(text)

    def _center_lattice_plane(self):
        if self.frame is None:return
        p = self.crystal_panel.planes.selected_plane()
        if p is None:return
        import numpy as np
        from .crystal_planes import miller_plane
        try:plane = miller_plane(self.frame.cell, p['hkl'])
        except ValueError:return
        bounds = self.render_options.boundary_bounds if self.render_options.boundary_enabled else ((0., 1.),)*3
        offset = float(np.asarray(p['hkl']) @ np.mean(np.asarray(bounds), axis=1))
        if p['unit'] == 'Å':offset *= plane.spacing
        self.crystal_panel.planes.offset.setValue(offset)

    def _view_lattice_normal(self, p):
        if self.frame is None or p is None:return
        import numpy as np
        from .crystal_planes import miller_plane
        try:plane = miller_plane(self.renderer.frame.cell, p['hkl'], p['offset'], p['unit'], self.renderer.display_translation)
        except ValueError as exc:
            QMessageBox.warning(self, 'Invalid Miller plane', str(exc));return
        camera = self.scene.GetActiveCamera();normal = plane.normal
        bounds = self.render_options.boundary_bounds if self.render_options.boundary_enabled else ((0., 1.),)*3
        center = np.mean(np.asarray(bounds), axis=1) @ self.renderer.frame.cell+self.renderer.display_translation
        target = center-normal*np.dot(center-plane.origin, normal)
        distance = max(1., np.linalg.norm(np.asarray(camera.GetPosition())-camera.GetFocalPoint()))
        up = np.asarray(camera.GetViewUp());up = up-normal*np.dot(up, normal)
        if np.linalg.norm(up) < 1.e-7:
            choices = self.renderer.frame.cell
            up = max((v-normal*np.dot(v, normal) for v in choices), key=np.linalg.norm)
        camera.SetFocalPoint(*target);camera.SetPosition(*(target+normal*distance))
        camera.SetViewUp(*(up/np.linalg.norm(up)));camera.OrthogonalizeViewUp()
        self.scene.ResetCameraClippingRange();self._sync_corner_axes();self.vtk.GetRenderWindow().Render()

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
