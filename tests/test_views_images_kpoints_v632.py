"""View, k-point and boundary regression cases for both editions."""
from math import tau

import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from vtkmodules.vtkRenderingCore import vtkCamera

from lele.atom_appearance import AtomAppearance, appearance
from lele.boundary import boundary_view
from lele.boundary_selection import AtomImage, selected_images
from lele.camera_views import nearest_camera_basis
from lele.core import Frame
from lele.kpoint_mesh import mesh_choices, mesh_vectors, reciprocal_vectors
from lele.project_file import load_project
from test_periodic_fragment_ui_v171 import gui
from test_boundary_images_cube_v3150 import click_world

CELL = np.array([[2.87649, 1.6607422758, 9.4669333333],
                 [-2.87649, 1.6607422758, 9.4669333333], [0., -8.3037113791, 23.6673333333]])
BOUNDS = ((0, 2), (0, 1), (0, 1))


def structure(cell=CELL):
    return Frame(['O'], [[1., 2., 2.]], cell.copy(), (True,)*3)


@pytest.mark.parametrize('name', ('+a', '-a', '+b', '-b', '+c', '-c'))
def test_minimal_rotation_with_roll_and_display_alignment(name):
    camera = vtkCamera()
    f = structure()
    transform = Rotation.from_euler('xyz', [15, 88, 42], degrees=True).as_matrix()
    z = f.cell['abc'.index(name[1])] @ transform
    z = z/np.linalg.norm(z) * (1 if name[0] == '+' else -1)
    ax = np.cross(z, [.3, -.1, 1.])
    ax /= np.linalg.norm(ax)
    up = Rotation.from_rotvec(.727*z).apply(ax)
    tilt = Rotation.from_rotvec(.03*ax)
    camera.SetFocalPoint(0., 0., 0.)
    camera.SetPosition(*tilt.apply(z))
    camera.SetViewUp(*tilt.apply(up))
    axis, target, new_up, angle = nearest_camera_basis(camera, f, display_rotation=transform)
    assert axis == name and angle == pytest.approx(np.degrees(.03))
    np.testing.assert_allclose(new_up, up, atol=1.e-12)
    np.testing.assert_allclose(target, z, atol=1.e-12)


def test_nearest_button_keeps_pan_perspective_and_zoom(gui):
    w = gui.window
    f = structure(np.diag([4., 5., 6.]))
    gui.attach(f)
    camera = w.scene.GetActiveCamera()
    camera.SetFocalPoint(1., 2., 3.)
    camera.SetPosition(-9., 2., 3.01)
    camera.SetViewUp(.001, 1., 1.)
    camera.ParallelProjectionOff()
    camera.SetViewAngle(22.)
    camera.SetParallelScale(8.)
    dist = camera.GetDistance()
    for _ in range(2):
        assert w.nearest_axis_action.isEnabled()
        w.nearest_axis_action.trigger()
        np.testing.assert_allclose(camera.GetPosition(), [1.-dist, 2., 3.], atol=1.e-11)
        np.testing.assert_allclose(camera.GetFocalPoint(), [1., 2., 3.])
        assert not camera.GetParallelProjection()
        assert camera.GetViewAngle() == 22 and camera.GetParallelScale() == 8.
    gui.attach(Frame(['H'], [[0, 0, 0]]))
    assert not w.nearest_axis_action.isEnabled()


@pytest.mark.parametrize('pbc', ('xyz', 'xy', 'xz', 'yz', 'x', 'y', 'z'))
def test_mesh_keep_three_dimensional_counts(pbc):
    f = structure()
    v = mesh_vectors(f, pbc)
    keep = np.array([x in pbc for x in 'xyz'])
    np.testing.assert_allclose(v[keep], reciprocal_vectors(f)[keep])
    assert mesh_choices(v, .04*tau).upper == tuple(np.where(keep, (6, 6, 3), 1))
    assert all(f.pbc)


def test_pbc_combo_export_and_degenerate_auto(gui):
    f = structure()
    gui.attach(f)
    d = gui.window.show_kpoint_mesh()
    assert d.mesh() == (6, 6, 3)
    d.counts[1].setValue(13)
    d.pbc.setCurrentText('xy')
    assert d.mesh() == (6, 6, 1)
    assert not d.counts[2].isEnabled()
    d.copy_button.click()
    assert gui.app.clipboard().text() == '6 6 1'
    d.pbc.setCurrentText('yz')
    assert d.mesh() == (1, 6, 3)
    f.cell[2] = 0.
    f.pbc = (True, True, False)
    d.sync_kpoint_frame()
    assert not d.save_button.isEnabled()
    d.pbc.setCurrentIndex(0)
    assert d.save_button.isEnabled() and d.mesh() == (5, 5, 1)
    d.close()


def prepare(gui):
    f = structure(np.eye(3)*6)
    gui.attach(f, second_frame=f.clone())
    w = gui.window
    w.render_options.boundary_bounds = BOUNDS
    w.vtk.GetRenderWindow().SetSize(900, 450)
    w.refresh_scene(reset_camera=True)
    camera = w.scene.GetActiveCamera()
    camera.SetFocalPoint(4., 2., 2.)
    camera.SetPosition(4., 2., 50.)
    camera.SetViewUp(0., 1., 0.)
    camera.ParallelProjectionOn()
    camera.SetParallelScale(5.)
    w.scene.ResetCameraClippingRange()
    return w


def test_per_image_style_through_history_project_and_motion(gui, tmp_path):
    w = prepare(gui)
    click_world(w, [7, 2, 2])
    assert selected_images(w) == [AtomImage(0, (1, 0, 0))]
    p = w.atom_panel
    assert 'Image [1, 0, 0]' in p.target_label.text()
    p.transparency_spin.setValue(35)
    w._change_atom_appearance([0], dict(color='#880055', size_scale=1.5, label_mode='Custom',
                                        label_text='one', representation='Sticks'))
    key = (0, (1, 0, 0))
    for f in w.doc.frames:
        assert not f.atom_appearance
        assert f.image_appearance[key].opacity == .65
        assert f.image_appearance[key].color == '#880055'
    assert p._items[0].text(2) == '35'
    assert len(w.renderer.atom_highlights) == 1
    assert w.renderer.atom_highlights[0].GetProperty().GetOpacity() == pytest.approx(.65)
    display = w.renderer.boundary_display.frame
    assert appearance(display, 0) == AtomAppearance()
    assert appearance(display, 1).label_text == 'one'
    assert len(w.renderer._label_actors) == 1
    w.undo_edit()
    assert selected_images(w)[0].shift == (1, 0, 0)
    assert w.frame.image_appearance[key].color is None
    w.redo_edit()
    assert w.frame.image_appearance[key].color == '#880055'
    from lele.position_edits import apply
    before = w.renderer.boundary_display.frame.positions.copy()
    assert apply(w, distance=.12)
    delta = w.renderer.boundary_display.frame.positions - before
    np.testing.assert_allclose(delta[0], delta[1], atol=1.e-10)
    assert np.linalg.norm(delta[0]) == pytest.approx(.12)
    assert selected_images(w) == [AtomImage(0, (1, 0, 0))]
    path = tmp_path / 'copies.lele'
    assert w.save_project_to(path)
    restored = load_project(path)['documents'][0]['document'].frames[0]
    assert restored.image_appearance == w.frame.image_appearance
    p.all_images.click()
    assert p._items[0].text(2) == '0'
    p.transparency_spin.setValue(20)
    assert all(appearance(w.renderer.boundary_display.frame, i).opacity == .8 for i in range(2))
    assert w.frame.image_appearance[key].color == '#880055'
    p.reset_button.click()
    assert not w.frame.image_appearance and not w.frame.atom_appearance


def test_hidden_image_does_not_block_other_copy_or_pick(gui):
    w = prepare(gui)
    click_world(w, [1, 2, 2])
    w._change_atom_appearance([0], {'visible':False})
    assert not w.renderer.atom_highlights
    w.clear_selection()
    click_world(w, [1, 2, 2])
    assert not w.selection
    click_world(w, [7, 2, 2])
    assert selected_images(w) == [AtomImage(0, (1, 0, 0))]
    w._change_atom_appearance([0], {'color':'#0000ff'})
    w._reset_atom_appearance([0])
    assert list(w.frame.image_appearance) == [(0, (0, 0, 0))]


def test_box_two_copies_one_source(gui):
    w = prepare(gui)
    for p in ([7., 2., 2.], [1., 2., 2.]):
        w.scene.SetWorldPoint(*p, 1.)
        w.scene.WorldToDisplay()
        x, y, _ = w.scene.GetDisplayPoint()
        width, height = w.vtk.GetRenderWindow().GetSize()
        x, y = x*w.vtk.width()/width, (1-y/height)*w.vtk.height()
        w._rectangle_selected(x-3, y-3, x+3, y+3)
    assert w.selection == [0]
    assert selected_images(w) == [AtomImage(0, (1,0,0)), AtomImage(0)]
    assert len(w.renderer.atom_highlights) == 2
    w.undo_edit()
    assert selected_images(w) == [AtomImage(0, (1,0,0))]
    w.redo_edit()
    assert len(selected_images(w)) == 2


def test_wrapped_negative_shift_and_reindex():
    from lele.atom_indices import reorder_atoms
    from lele.selection_geometry import delete_selected_atoms
    f = Frame(['C', 'O'], [[8., 2., 2.], [1., 2., 2.]], np.eye(3)*6, (True,)*3)
    style = AtomAppearance(color='#aa3311')
    f.image_appearance[0, (-1,0,0)] = style
    assert boundary_view(f, BOUNDS).frame.atom_appearance == {0: style}
    reorder_atoms(f, [1,0])
    assert f.image_appearance == {(1, (-1,0,0)): style}
    delete_selected_atoms(f, [0])
    assert f.clone().image_appearance == {(0, (-1,0,0)): style}
    delete_selected_atoms(f, [0])
    assert not f.image_appearance
