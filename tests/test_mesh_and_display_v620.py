"""Regression coverage for live reciprocal data and display operations."""
from io import StringIO
from math import tau
from unittest.mock import patch

import numpy as np
import pytest

from lele.core import Document, Frame, freeze_bonds, visible_bonds
from lele.kpoint_mesh import reciprocal_vectors, mesh_choices, spacings, kpoints_text
from test_periodic_fragment_ui_v171 import gui
from test_molden_and_legend_v280 import legend_canvas


def periodic(cell, pbc=(True, True, True)):
    return Frame(['Na', 'Cl'], [[0., 0., 0.], [1., 1., 1.]], cell, pbc)


def test_mesh_rounding_and_units():
    vectors = reciprocal_vectors(periodic(np.diag([5., 8., 20.])))
    np.testing.assert_allclose(vectors, np.diag([tau/5, tau/8, tau/20]))
    mesh = mesh_choices(vectors, tau*.03)
    assert mesh.lower == (6, 4, 1) and mesh.upper == (7, 5, 2)
    np.testing.assert_allclose(spacings(vectors, (6, 5, 2)), [tau/30, tau/40, tau/40])
    assert mesh_choices(vectors, 2.).upper == (1, 1, 1)
    assert mesh_choices(vectors, tau*.05).lower == (4, 2, 1)
    assert mesh_choices(vectors, tau*.05).upper == (4, 3, 1)
    with pytest.raises(ValueError):
        mesh_choices(vectors, 0)
    with pytest.raises(ValueError):
        spacings(vectors, (0, 2, 4))


@pytest.mark.parametrize('cell,pbc', [
    ([[4, 0, 0], [1, 3, 0], [-.3, -.5, -7]], (True, True, True)),
    ([[1, 2, 0], [0, 0, 0], [.4, 2, 1]], (True, False, True)),
    ([[4, 0, 0], [1, 3, 0], [-.3, -.5, -7]], (True, True, False)),
    ([[0, 0, 0], [2, 3, 4], [0, 0, 0]], (False, True, False))])
def test_active_reciprocal_duality(cell, pbc):
    a = np.array(cell, float)
    active = np.array(pbc)
    b = reciprocal_vectors(periodic(a, pbc))
    np.testing.assert_allclose(a[active] @ b[active].T, tau*np.eye(sum(pbc)), atol=1.e-13)
    assert not b[~active].any()
    if not active.all():
        choices = mesh_choices(b, .1)
        assert np.all(np.array(choices.upper)[~active] == 1)
        assert all((step is None) == (not on) for step, on in zip(spacings(b, choices.lower), pbc))
        with pytest.raises(ValueError):
            kpoints_text(b, (2, 2, 2))


def test_requires_periodic_rows():
    with pytest.raises(ValueError):
        reciprocal_vectors(periodic(np.eye(3), (False,)*3))
    with pytest.raises(ValueError):
        reciprocal_vectors(periodic(np.ones((3, 3))))


def test_live_mesh_follows_frames_and_export(gui, tmp_path):
    w = gui.window
    gui.attach(periodic(np.diag([5., 8., 20.])),
               second_frame=periodic(np.diag([4., 6., 0.]), (True, True, False)))
    assert w.kpoint_action.isEnabled()
    w.kpoint_action.trigger()
    d = w._analysis_windows[-1]
    assert w.show_kpoint_mesh() is d and d.mesh() == (5, 4, 2)
    assert d.target.value() == .04
    d.target.setValue(.03)
    assert d.mesh() == (7, 5, 2)
    assert float(d.basis_rows[0][0].text()) == .2
    assert float(d.basis_rows[2][-1].text()) == .05
    d.lower.click()
    assert d.mesh() == (6, 4, 1)
    d.target.setValue(.05)
    assert d.mesh() == (4, 2, 1)
    for i in range(3):
        d.units.setCurrentIndex(1)
        assert d.mesh() == (4, 2, 1)
        assert float(d.basis_rows[1][1].text()) == pytest.approx(tau/8)
        assert d.target.value() == pytest.approx(.05*tau)
        d.units.setCurrentIndex(0)
    d.upper.click()
    assert d.mesh() == (4, 3, 1)
    d.counts[0].setValue(9)
    assert float(d.values[0].text()) == pytest.approx(.2/9)
    d.units.setCurrentIndex(1)
    assert float(d.values[0].text()) == pytest.approx(tau*.2/9)
    d.target.setValue(.23)
    assert d.mesh() == (9, 3, 1)
    d.target.setValue(.05*tau)
    d.vector_button.click()
    lines = gui.app.clipboard().text().splitlines()
    assert 'Å⁻¹' in lines[0] and lines[1].startswith('a*\t')
    assert float(lines[1].split('\t')[-1]) == pytest.approx(tau/5)
    w.change_frame(1)
    assert not d.counts[2].isEnabled() and d.values[2].text() == '—'
    assert float(d.basis_rows[0][-1].text()) == pytest.approx(tau/4)
    d.upper.click()
    assert d.mesh() == (5, 4, 1)
    path = tmp_path/'KPOINTS'
    with patch('lele.kpoint_dialog.QFileDialog.getSaveFileName', return_value=(str(path), '')):
        d.save_button.click()
        assert path.read_text().splitlines()[1:] == ['0', 'Gamma', '5 4 1', '0 0 0']
        d.centering.setCurrentIndex(1)
        d.save_button.click()
        assert 'Monkhorst-Pack' in path.read_text()
    w._add_document_tree(0, w.doc)
    w._attach_loaded_document(Document(tmp_path/'gas.xyz', 'XYZ', [Frame(['H'], [[0,0,0]])]))
    assert not w.kpoint_action.isEnabled() and not d.save_button.isEnabled()
    assert d.basis_rows[0][0].text() == '—'
    w.change_frame(0, switch_doc=0)
    assert w.kpoint_action.isEnabled() and d.save_button.isEnabled()
    d.close()


PACKED = '0.17628E-009-0.15606E-008-0.31482E-008-0.40770E-008-0.36138E-008-0.15272E-008'
EXPECTED = [1.7628e-10, -1.5606e-9, -3.1482e-9, -4.077e-9, -3.6138e-9, -1.5272e-9]


@pytest.mark.parametrize('fallback', [True, False])
def test_cp2k_packed_cube_fields(tmp_path, monkeypatch, fallback):
    from lele import cube_input as cube
    from lele.formats import load_document
    path = tmp_path/'field.cube'
    path.write_text('CP2K\nDensity\n1 0 0 0\n2 1 0 0\n2 0 1 0\n3 0 0 1\n1 1 0 0 0\n'
                    + PACKED+'\n'+PACKED.replace('E', 'D'))
    monkeypatch.setattr(cube, '_SCALAR_CHUNK_CHARS', 11)
    if fallback:
        monkeypatch.setattr(cube, 'reader', lambda: None)
    values = load_document(path).volume.data
    assert values.shape == (2, 2, 3)
    np.testing.assert_array_equal(values.ravel(), np.array(EXPECTED*2, np.float32))
    np.testing.assert_allclose(cube._cube_array(StringIO('1.0e+02+2.0e-01 -.5e-2'), 3), [100, .2, -.005])
    for bad in ('1-2', PACKED+'bad', PACKED+' 3', PACKED.rsplit('-', 1)[0]):
        with pytest.raises(ValueError):
            cube._cube_array(StringIO(bad), 6)


def test_loaded_poscar_removed_and_cartesian_bands(gui, tmp_path):
    from lele.band_workflow import choose_bands
    from lele.formats import load_document
    from lele.atom_indices import reorder_atoms
    from test_band_structure_v530 import INPUTS
    path = tmp_path/'POSCAR'
    path.write_text(INPUTS['poscar'].read_text().replace('1.0\n4', '2.0\n4'))
    doc = load_document(path)
    path.unlink()
    kpoints = tmp_path/'KPOINTS'
    kpoints.write_text('path\n3\nLine-mode\nCartesian\n0 0 0\n.125 -.04166666666666666 0\n'
                       '0 .16666666666666667 0\n0 0 0\n')
    reorder_atoms(doc.frames[0], [1, 0])
    w = gui.window
    w._add_document_tree(0, w.doc)
    w._attach_loaded_document(doc)
    with patch('lele.dialog_policy.QMessageBox.warning', side_effect=AssertionError):
        d = choose_bands(w, doc, dict(kpoints=kpoints, procar=INPUTS['procar'], fermi=5.))
    link = w._document_views[id(doc)].bands
    assert link.mapping(w.frame) == (1, 0)
    np.testing.assert_allclose(link.data.frame.cell, w.frame.cell)
    assert link.data.frame.symbols == ['Si', 'C']
    d.close()


def test_position_swap_rebuild_and_undo(gui):
    from lele.position_edits import apply
    f = Frame(['C','H','H','C','C'], [[0,0,0], [1.07,0,0], [8,0,0], [11,0,0], [16,0,0]])
    f.bond_added = {(0,1), (3,4)}
    f.bond_removed = {(0,2)}
    f.hbond_added = {(0,1):(0,0,0)}
    f.hbond_removed = {(0,2)}
    gui.attach(f)
    w = gui.window
    gui.select([1,2])
    freeze_bonds(f, w.render_options.bond_cutoff)
    assert set(visible_bonds(f)) == {(0,1), (3,4)}
    assert apply(w, swap=(1,2))
    assert set(visible_bonds(f)) == {(0,2), (3,4)}
    assert not f.hbond_added and not f.hbond_removed and f.bond_added == {(3,4)}
    w.undo_edit()
    assert set(visible_bonds(w.frame)) == {(0,1), (3,4)} and w.frame.hbond_added
    w.redo_edit()
    assert set(visible_bonds(w.frame)) == {(0,2), (3,4)}


def test_periodic_swap_changes_image_bonds(gui):
    from lele.position_edits import apply
    from lele.periodic_geometry import periodic_bonds
    f = Frame(['C','H','H'], [[.2,2,2],[9.13,2,2],[5,2,2]], np.eye(3)*10,(True,)*3)
    gui.attach(f)
    gui.select([1,2])
    w = gui.window
    cutoff = w.render_options.bond_cutoff
    freeze_bonds(f, cutoff)
    assert (0,1,(-1,0,0)) in periodic_bonds(f, cutoff)
    assert apply(w, swap=(1,2))
    assert (0,2,(-1,0,0)) in periodic_bonds(f, cutoff)
    assert (0,1,(-1,0,0)) not in periodic_bonds(f, cutoff)


def test_legend_defaults_vertical_and_export(gui, legend_canvas, tmp_path):
    from PySide6.QtWidgets import QDoubleSpinBox
    gui.attach(Frame(['Na','Cl','O'], [[0,0,0], [2,0,0], [4,0,0]]))
    d = gui.window.show_atom_legend()
    gui.app.processEvents()
    font = next(s for s in d.findChildren(QDoubleSpinBox) if s.accessibleName() == 'Font (%)')
    assert font.value() == 200 and d.legend.font_scale == 2. and not d.legend.vertical
    d.orientation.setCurrentIndex(1)
    xyz = np.array([a.GetPosition() for a in d.legend.actors])
    xy = np.array([a.GetPosition() for a in d.legend.labels])
    assert np.all(np.diff(xyz[:,1]) < 0) and (xyz[:,0] < 0).all()
    assert (xy[:,0] > .5).all()
    np.testing.assert_allclose(xy[:,1], .5 + xyz[:,1]/4)
    d.write_png(tmp_path/'vertical.png')
    assert (tmp_path/'vertical.png').stat().st_size > 500
    d.orientation.setCurrentIndex(0)
    assert np.all(np.diff([a.GetPosition()[0] for a in d.legend.actors]) > 0)
    d.close()


def test_apply_to_all_inactive_views_are_independent(gui, tmp_path):
    from lele.project_file import load_project
    from lele.atom_appearance import AtomAppearance
    from lele.project_actions import camera_data
    w = gui.window
    w.vtk.GetRenderWindow().SetSize(600, 430)
    w._add_document_tree(0, w.doc)
    source = w.doc
    assert not w.apply_all_action.isEnabled()
    target = Document(tmp_path/'cell.vasp', 'VASP', [w.frame.clone(), w.frame.clone()])
    w._attach_loaded_document(target)
    w.change_frame(1)
    gui.select([2])
    frame = Frame(['C','H'], [[100,100,99.],[100.,100.,100.]])
    frame.atom_appearance[0] = AtomAppearance(color='#123456')
    frame.bond_added.add((0,1))
    gas = Document(tmp_path/'gas.xyz', 'XYZ', [frame])
    w._attach_loaded_document(gas)
    w.change_frame(0, switch_doc=0)
    w.preset_combo.setCurrentIndex(w.preset_combo.findData('Space filling (VESTA)'))
    w.label_combo.setCurrentText('Index (1..N)')
    w.light_actions[0].setChecked(False)
    w.cutoff_spin.setValue(.88)
    w.render_options.axes_basis = 'XYZ'
    w.render_options.axes_position = 'Origin'
    w.render_options.boundary_bounds = ((0., 2.), (0., 1.), (0., 1.))
    w.render_options.element_colors = {'C':'#123ABC'}
    w.refresh_scene(reset_camera=True)
    w.set_projection('Orthographic')
    gui.select([1])
    camera = w.scene.GetActiveCamera()
    camera.Azimuth(37.)
    camera.Roll(14.)
    camera.SetWindowCenter(.1,-.12)
    camera.Zoom(1.25)
    original = camera_data(camera)
    direction, up = camera.GetDirectionOfProjection(), camera.GetViewUp()
    saved = w._document_views[id(target)]
    gas_state = w._document_views[id(gas)]
    results = gas_state.bands = object()
    assert w.apply_all_action.isEnabled()
    w.apply_all_action.trigger()
    assert w.doc is source and w.selection == [1] and camera_data(camera) == original
    assert saved.options == w.render_options and saved.options is not w.render_options
    assert saved.options.element_colors is not w.render_options.element_colors
    assert saved.frame_index == 1 and saved.selection == (2,)
    assert saved.camera is not camera and gas_state.camera is not saved.camera
    assert camera_data(saved.camera) == original
    assert gas_state.bands is results and frame.atom_appearance[0].color == '#123456'
    assert frame.bond_added == {(0,1)} and frame.info['bond_model'] == saved.options.bond_model
    assert frame.positions[0,0] == 100
    gas_state.bands = None
    w.change_frame(1, switch_doc=1)
    assert w.preset_combo.currentData() == 'Space filling (VESTA)'
    assert w.render_options.axes_basis == 'XYZ' and w.render_options.axes_position == 'Origin'
    assert w.boundary_panel.bounds() == ((0.,2.),(0.,1.),(0.,1.))
    assert not w.light_actions[0].isChecked() and w.label_combo.currentText() == 'Index (1..N)'
    assert w.cutoff_spin.value() == pytest.approx(.88)
    w.change_frame(0, switch_doc=2)
    assert camera.GetParallelProjection()
    np.testing.assert_allclose(camera.GetDirectionOfProjection(), direction, atol=1.e-11)
    np.testing.assert_allclose(camera.GetViewUp(), up, atol=1.e-11)
    assert camera.GetWindowCenter() == (.1,-.12)
    assert np.linalg.norm(np.array(camera.GetFocalPoint()) - frame.positions.mean(axis=0)) < 1.
    w.render_options.element_colors['C'] = '#111111'
    assert saved.options.element_colors['C'] == '#123ABC'
    file = tmp_path/'display.lele'
    assert w.save_project_to(file)
    restored = load_project(file)['documents']
    assert len(restored) == 3 and restored[1]['options'].axes_basis == 'XYZ'
    assert restored[1]['camera']['window_center'] == (.1,-.12)
    assert restored[2]['options'].element_colors['C'] == '#111111'


def test_charge_defaults_preserve_values_and_user_precision(gui):
    from lele.atomic_charges import META, ROWS, MULTIWFN, charge_labels, selected_charges
    from lele.charge_dialog import ChargeDialog
    w = gui.window
    gui.attach(Frame(['C', 'O'], [[0,0,0], [1.2,0,0]]))
    d = ChargeDialog(w.doc, 0, w)
    assert d.decimals.value() == 2
    d.close()
    f = w.frame
    f.info.update({META:dict(quantity='net', method=MULTIWFN, path='test.chg'),
                   ROWS:[['C', .46291], ['O', -.00353]]})
    assert charge_labels(f.symbols, f.info) == ['+0.46', '0.00']
    selection = selected_charges(f, [0,1])
    assert selection.cells == ('+0.46', '0.00') and '+0.459380' in selection.summary
    f.info[META]['decimals'] = 4
    d = ChargeDialog(w.doc, 0, w)
    assert d.decimals.value() == 4
    assert charge_labels(f.symbols, f.info) == ['+0.4629', '-0.0035']
    assert f.info[ROWS][0][1] == .46291
    d.close()
