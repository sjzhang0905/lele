"""Physical site equivalence, constraints and preview for cell conversion."""
import numpy as np
import pytest
from ase.build import bulk
from ase.geometry import cell_to_cellpar
from scipy.spatial.transform import Rotation

from lele.cell_conversion import MODES, convert_cell, orthogonal_supercell_matrix
from lele.core import Frame
from test_periodic_fragment_ui_v171 import gui


def sample(atoms):
    return Frame(atoms.get_chemical_symbols(), atoms.positions.copy(), atoms.cell.array.copy(), tuple(atoms.pbc))


@pytest.mark.parametrize('material,structure,a,primitive_count,conventional_count', [
    ('Cu', 'fcc', 3.6, 1, 4), ('Fe', 'bcc', 2.9, 1, 2),
    ('NaCl', 'rocksalt', 5.64, 2, 8), ('Si', 'diamond', 5.43, 2, 8)])
def test_conventional_primitive_round_trip_after_rotation_and_translation(
        material, structure, a, primitive_count, conventional_count):
    atoms = bulk(material, structure, a=a, cubic=True)
    rotation = Rotation.from_rotvec([.2, .5, -.3]).as_matrix()
    atoms.translate([.21, -.08, .32])
    atoms.set_cell(atoms.cell.array @ rotation, scale_atoms=True)
    source = sample(atoms)
    initial_positions = source.positions.copy()
    source.energy_ev = -14.
    reduced = convert_cell(source, MODES[0])
    expanded = convert_cell(reduced.frame, MODES[1])
    assert len(reduced.frame.symbols) == primitive_count
    assert len(expanded.frame.symbols) == conventional_count
    assert sorted(expanded.frame.symbols) == sorted(source.symbols)
    assert abs(np.linalg.det(reduced.transform)) == pytest.approx(primitive_count/conventional_count)
    for converted in (reduced, expanded):
        frame = converted.frame
        assert frame.energy_ev is None
        for symbol, xyz in zip(frame.symbols, frame.positions):
            same = source.positions[np.array(source.symbols) == symbol]
            delta = np.linalg.solve(source.cell.T, (same - xyz).T).T
            assert np.min(np.linalg.norm((delta - np.rint(delta)) @ source.cell, axis=1)) < 1.e-6
    np.testing.assert_equal(source.positions, initial_positions)
    assert source.energy_ev == -14.


def test_site_chemistry_and_constraints_cannot_be_averaged_away():
    source = sample(bulk('Cu', 'fcc', a=3.6, cubic=True))
    source.info.update(site_occupancies=[{'Cu': .5, 'Zn': .5}, {'Cu': 1.}, {'Cu': 1.}, {'Cu': 1.}])
    reduced = convert_cell(source, MODES[0]).frame
    assert len(reduced.symbols) == 4
    assert reduced.info['site_occupancies'].count({'Cu': .5, 'Zn': .5}) == 1
    reduced.info['site_occupancies'][0].clear()
    assert source.info['site_occupancies'][0] == {'Cu': .5, 'Zn': .5}
    source.info = dict(fixed_axes=[[True]*3] + [[False]*3]*3, fixed_axes_basis='cartesian')
    with pytest.raises(ValueError, match='different fixed-atom'):
        convert_cell(source, MODES[0])
    geometry = convert_cell(source, MODES[0], keep_constraints=False).frame
    assert len(geometry.symbols) == 1 and 'fixed_axes' not in geometry.info
    assert source.info['fixed_axes'][0] == [True]*3


def test_sites_with_different_input_masses_remain_distinct():
    source = sample(bulk('Fe', 'bcc', a=2.86, cubic=True))
    source.info['qe_masses_amu'] = [54., 57.]
    conventional = convert_cell(source, MODES[1]).frame
    assert sorted(conventional.info['qe_masses_amu']) == [54., 57.]
    reduced = convert_cell(conventional, MODES[0]).frame
    assert sorted(reduced.info['qe_masses_amu']) == [54., 57.]


@pytest.mark.parametrize('pbc', [(True, True, True), (True, True, False)])
def test_hexagonal_orthogonal_double_cell_preserves_sites_vacuum_and_free_motion(pbc):
    source = sample(bulk('Ti', 'hcp', a=2.95, c=8.))
    source.pbc = pbc
    if not pbc[2]:
        source.positions[:, 2] += 8.5
    source.info = dict(fixed_axes=[[True, True, False], [False]*3], fixed_axes_basis='direct',
                       poscar_block_ids=[0, 1], poscar_groups=[('Ti', 1), ('Ti', 1)])
    source_positions = source.positions.copy()
    out = convert_cell(source, MODES[2])
    frame = out.frame
    assert len(frame.symbols) == 4
    assert abs(round(np.linalg.det(out.transform))) == 2
    np.testing.assert_allclose(frame.cell, out.transform @ source.cell, atol=1.e-12)
    np.testing.assert_allclose(cell_to_cellpar(frame.cell)[3:], 90, atol=1.e-8)
    np.testing.assert_allclose(frame.cell[2], source.cell[2])
    assert frame.pbc == pbc
    assert frame.info['fixed_axes_basis'] == 'direct'
    assert sorted(frame.info['poscar_block_ids']) == [0, 0, 1, 1]
    for pos, mask, original in zip(frame.positions, frame.info['fixed_axes'], frame.info['poscar_block_ids']):
        assert mask == source.info['fixed_axes'][original]
        frac = np.linalg.solve(source.cell.T, pos - source.positions[original])
        np.testing.assert_allclose(frac, np.rint(frac), atol=1.e-8)
        if not pbc[2]:
            assert pos[2] == pytest.approx(source.positions[original, 2])
    np.testing.assert_equal(source.positions, source_positions)
    assert len(convert_cell(frame, MODES[2]).frame.symbols) == 4


def test_general_metric_search_limit_and_two_dimensional_axes():
    skew = np.array([[2, 0, 0], [0, 3, 0], [1, 0, 4]])
    matrix = orthogonal_supercell_matrix(skew)
    assert abs(round(np.linalg.det(matrix))) == 2
    np.testing.assert_allclose(cell_to_cellpar(matrix @ skew)[3:], 90)
    generic = [[1., 0., 0.], [.317, 1.13, 0.], [.143, .281, 1.51]]
    with pytest.raises(ValueError, match='No orthogonal cell'):
        orthogonal_supercell_matrix(generic, max_coefficient=2)
    with pytest.raises(ValueError, match='periodicity along all three'):
        convert_cell(Frame(['C'], [[0, 0, 0]], skew, (True, True, False)), MODES[0])
    with pytest.raises(ValueError, match='independent'):
        orthogonal_supercell_matrix(np.zeros((3, 3)))


def test_unrepresentable_direction_blocks_only_the_copy_of_constraints():
    source = sample(bulk('Cu', 'fcc', a=4.))
    source.info = dict(fixed_axes=[[False, True, True]], fixed_axes_basis='direct')
    with pytest.raises(ValueError, match='fixed directions'):
        convert_cell(source, MODES[1])
    assert len(convert_cell(source, MODES[1], keep_constraints=False).frame.symbols) == 4


def test_overlapping_sites_surface_as_user_readable_error(monkeypatch):
    monkeypatch.setenv('SPGLIB_OLD_ERROR_HANDLING', '0')
    with pytest.raises(ValueError, match='Symmetry determination failed'):
        convert_cell(Frame(['Cu', 'Cu'], np.zeros((2, 3)), np.eye(3)*4., (True,)*3), MODES[0])


def test_menu_previews_counts_and_opens_independent_document(gui, monkeypatch):
    from lele.cell_conversion_dialog import CellConversionDialog
    from lele.dialog_policy import QDialog
    source = sample(bulk('Ti', 'hcp', a=2.95, c=4.66))
    source.energy_ev = -12.
    gui.attach(source)
    window = gui.window
    original = window.doc
    action = next(act for act in window.edit_menu.actions() if 'Convert crystal cell' in act.text())
    assert action.isEnabled()
    def accept_preview(dialog):
        dialog.mode.setCurrentText(MODES[2])
        assert not dialog.open_button.isEnabled()
        dialog.preview()
        assert dialog.open_button.isEnabled() and '2 → 4' in dialog.summary.text()
        assert '90.00000' in dialog.summary.text()
        dialog.bound.setValue(3)
        assert dialog.conversion is None and not dialog.open_button.isEnabled()
        dialog.preview()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(CellConversionDialog, 'exec', accept_preview)
    action.trigger()
    assert window.doc is not original and original in window.documents and window.doc.modified
    assert len(window.frame.symbols) == 4 and len(window.doc.frames) == 1
    assert window.frame.energy_ev is None and source.energy_ev == -12.
