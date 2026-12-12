"""LELE 6.0.0. Cross-check optimized paths against scalar and VTK reference paths."""
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtGui import QIcon, QImage, QPalette
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkRenderingCore import vtkRenderer

from lele.atom_appearance import AtomAppearance
from lele.boundary_selection import toggle_atom_image
from lele.core import Frame, Volume, find_bonds
from lele.periodic_geometry import periodic_bonds
from lele.renderer import MoleculeRenderer
from test_periodic_fragment_ui_v171 import gui


def lattice():
    xyz = np.indices((6, 6, 5)).reshape(3, -1).T * 1.38 + .2
    xyz += np.random.default_rng(600).normal(0, .06, xyz.shape)
    return Frame(['C', 'N', 'O'] * 60, xyz, [[8.28, 0, 0], [.3, 8.28, 0], [0, .8, 6.9]], (True,) * 3)


@pytest.mark.parametrize('cutoff', [.93, 1., 1.4])
def test_ordinary_bonds_equal_independent_rule_path(cutoff):
    fast = lattice()
    fast.positions[1] = fast.positions[0] + [.2, 0, 0]
    fast.bond_added.add((0, 100))
    scalar = fast.clone()
    # A disabled rule dispatches to the scalar path with identical semantics.
    from lele.element_rules import default_rule
    scalar.info['element_pair_rules'] = [dict(default_rule(), enabled=False)]
    assert find_bonds(fast, cutoff) == find_bonds(scalar, cutoff)
    assert periodic_bonds(fast, cutoff) == periodic_bonds(scalar, cutoff)
    with pytest.raises(ValueError, match='too large'):
        periodic_bonds(fast, cutoff, max_bonds=10)


def test_bulk_mask_preserves_rounding_at_both_cutoffs():
    from lele.bond_filter import default_pair_mask
    v = np.array([[.2, 0, 0], [np.nextafter(.2, 1.), 0, 0], [1., 0, 0],
                  [np.nextafter(1., 2.), 0, 0], [.6, .8, 0]])
    mask = default_pair_mask(['C'], {('C', 'C'): 1.}, np.zeros(5, int), np.zeros(5, int), v)
    assert mask.tolist() == [.2 < np.linalg.norm(x) <= 1. for x in v]


@pytest.mark.parametrize('style', ['Ball and stick', 'Sticks', 'Wireframe'])
def test_batched_tubes_preserve_endpoints_colors_and_drag_records(style):
    frame = lattice()
    draw = MoleculeRenderer(vtkRenderer())
    draw.options.style = style
    draw.options.element_colors = {'N': '#F43201'}
    draw.fixed_bonds = find_bonds(frame)
    assert len(draw.fixed_bonds) >= 32

    def collect():
        draw._bonds(frame)
        points, ids, fractions = draw.drag_bond_points[-1]
        geometry = draw._keepalive[-1][2]
        return [vtk_to_numpy(array).copy() for array in (
            points.GetData(), geometry.GetPointData().GetScalars(),
            geometry.GetLines().GetConnectivityArray(), geometry.GetLines().GetOffsetsArray())] + [ids, fractions]

    actual = collect()
    frame.atom_appearance[0] = AtomAppearance()  # force the individually styled path
    for fast, reference in zip(actual, collect()):
        np.testing.assert_array_equal(fast, reference)


@pytest.mark.parametrize('parallel', [False, True])
def test_batched_pick_agrees_with_projecting_every_image(gui, parallel):
    w = gui.window
    frame = lattice()
    frame.atom_appearance[7] = AtomAppearance(size_scale=2.3)
    frame.atom_appearance[15] = AtomAppearance(visible=False)
    frame.atom_appearance[22] = AtomAppearance(representation='Wireframe')
    gui.attach(frame)
    rw = w.vtk.GetRenderWindow()
    rw.SetSize(851, 473)
    draw = w.renderer
    cam = w.scene.GetActiveCamera()
    cam.SetParallelProjection(parallel)
    cam.Azimuth(22.)
    cam.Elevation(37.)
    w.scene.ResetCamera()
    atoms = draw.displayed_atoms()
    for _, p in atoms[::11]:
        w.scene.SetWorldPoint(*p, 1.)
        w.scene.WorldToDisplay()
        x, y, _ = w.scene.GetDisplayPoint()
        x += 4.
        with patch.object(draw, '_pick_candidates', return_value=atoms):
            expected = draw.pick_index(x, y)
            pos = draw.last_pick_position
        actual = draw.pick_index(x, y)
        assert actual == expected
        if expected is not None:
            np.testing.assert_array_equal(draw.last_pick_position, pos)
    assert len(draw._pick_candidates(-500, -500, np.array([1, 0, 0]))) < len(atoms)


def test_selection_retains_fields_and_geometry_but_not_after_change(gui):
    w = gui.window
    f = Frame(['C', 'C'], [[0, 0, 0], [1.4, 0, 0]])
    f2 = f.clone()
    f2.positions[1, 0] = 1.5
    grid = Volume(np.indices((5, 5, 5))[0] - 2., np.zeros(3), np.eye(3))
    gui.attach(f, volume=grid, second_frame=f2)
    w.render_options.show_volume = True
    w.refresh_scene()
    r = w.renderer
    geometry, fields = r.drag_atom_points[0][0], tuple(r.field_actors)
    assert fields
    with patch.object(r, 'set_scene', wraps=r.set_scene) as build:
        w.atom_table.selectRow(0)
        assert r.highlight_indices == w.selection == [0]
        w.select_named_fragment([0, 1])
        assert r.drag_atom_points[0][0] is geometry and tuple(r.field_actors) == fields
        assert w.measurement_value.value() == pytest.approx(1.4)
        w.clear_selection()
        assert not r.atom_highlights and not build.called
        w.change_frame(1)
        assert build.called and r.source_frame is f2
        w.bond_length_check.setChecked(True)
        build.reset_mock()
        w.select_named_fragment([0, 1])
        assert build.called and len(r._length_segments) == 1
        w.clear_selection()
        assert not r._length_segments


def test_two_images_of_one_site_keep_their_selected_locations(gui):
    w = gui.window
    gui.attach(Frame(['C'], [[0, 0, 0]], np.diag([1.4, 8, 8]), (True,) * 3))
    w.render_options.boundary_enabled = True
    w.refresh_scene()
    with patch.object(w.renderer, 'set_scene', side_effect=AssertionError('unnecessary geometry build')):
        for x in (0., 1.4):
            toggle_atom_image(w, 0, [x, 0., 0.])
            w._sync_selection_to_table(preserve_images=True)
            w._refresh_selection_scene()
        assert w.selection == [0]
        assert w.renderer.highlight_indices == [0, 0]
        assert [r.GetPosition()[0] for r in w.renderer.atom_highlights] == pytest.approx([0., 1.4])
        w.clear_selection()
        assert not w.renderer.atom_highlights


def test_table_bulk_selection_keeps_order_in_sorted_view(gui):
    w = gui.window
    gui.attach(lattice())
    table = w.atom_table
    table._change_sort(2)
    w.selection = [4, 70, 3, 49, 21, 22, 23, 24, 110]
    order = list(w.selection)
    from PySide6.QtTest import QSignalSpy
    spy = QSignalSpy(table.selectionModel().selectionChanged)
    w._sync_selection_to_table()
    assert spy.count() == 1
    assert {table.atom_at(x.row()) for x in table.selectionModel().selectedRows()} == set(order)
    assert w.selection == order


def test_quick_operations_skip_popup_but_long_jobs_still_get_one(gui, monkeypatch):
    from lele import operations
    w = gui.window
    with patch.object(operations, 'OperationProgress', wraps=operations.OperationProgress) as build:
        monkeypatch.setattr(operations, 'DELAY_MS', 60000)
        w.atom_table.selectRow(0)
        assert not build.called
        monkeypatch.setattr(operations, 'DELAY_MS', 0)
        with operations.ui_operation(w, 'Testing progress', defer=True):
            operations.ui_checkpoint('Preparing', 5, 20)
            operations.ui_checkpoint('Finishing', 15, 20)
        assert build.call_count == 1
    assert not operations.ui_busy()


@pytest.mark.parametrize('native', [True, False])
def test_xdatcar_fast_reader_handles_width_changes_and_truncated_tail(tmp_path, monkeypatch, native):
    from lele import trajectory_storage, _cube_native
    from lele.vasp_results import read_xdatcar
    header = 'Test\n1\n10 0 0\n0 8 0\n0 0 7\nC\n30\n'
    tables = ['0.100 0 0', '0.250 0 0', '0.357891 0 0', '1D-1 0 0']
    text = header + ''.join(f'Direct configuration= {i}\n' + (v + '\n') * 30
                            for i, v in enumerate(tables, 1))
    filename = tmp_path / 'XDATCAR'
    filename.write_text(text + 'Direct configuration= 5\n.1 .2 .3\n', encoding='utf-16')
    if not native:
        monkeypatch.setattr(_cube_native, '_coordinate_reader', lambda: None)
    monkeypatch.setattr(trajectory_storage, 'MIN_SOURCE_BYTES', 1)
    result = read_xdatcar(filename)
    assert len(result.steps) == 4 and 'Incomplete' in result.note
    np.testing.assert_allclose([s.geometry.positions[-1, 0] for s in result.steps], [1., 2.5, 3.57891, 1.])


def test_lovebird_assets_palette_and_scientific_canvas_are_separate(gui):
    from lele.theme import explorer_palette
    from lele.app import ICON_PATH
    palette = explorer_palette(gui.window.palette())
    assert palette.color(QPalette.ColorRole.Highlight).name() == '#49667e'
    assert gui.window.scene.GetBackground() == (1., 1., 1.)
    for name in ('lele_icon', 'lele_face', 'caption_close', 'caption_minimize', 'caption_restore', 'caption_maximize'):
        im = QImage(Path(ICON_PATH).with_name(name + '.png').as_posix())
        assert im.hasAlphaChannel() and im.pixelColor(0, 0).alpha() == 0
    assert {16, 24, 32, 48, 64, 128, 256} <= {s.width() for s in QIcon(str(ICON_PATH)).availableSizes()}
