"""Exercise actual canvas controls, file switching, profile plots and projects."""
from dataclasses import replace
from unittest.mock import patch

import numpy as np
import pytest

from lele.boundary_selection import AtomImage, _set_images
from lele.core import Frame, Volume
from lele.fitted_plane import PIN, validate_saved_fit
from lele.slice_colors import BGR, RGB, FIELD_PALETTES, slice_colormap, slice_norm
from test_periodic_fragment_ui_v171 import gui


def setup(gui):
    f = Frame(['C', 'O', 'H', 'He'], [[1.,1.,1.], [2.,1.,1.5], [1.,2.,1.], [3.,1.,2.]])
    v = Volume(np.indices((5,5,5))[0] - 2., [0]*3, np.eye(3), 'Test field', 'e/Å³')
    gui.attach(f, volume=v, second_frame=f.clone())
    w = gui.window
    w.field_signs.setCurrentText('None')
    gui.select([0,1,2])
    return w


def test_pinned_fit_survives_selection_failed_refit_and_frame_changes(gui):
    w = setup(gui)
    assert not w.keep_plane_check.isChecked() and not w.clear_plane_btn.isEnabled()
    w.keep_plane_check.setChecked(True)
    w.fit_plane_btn.click()
    original = w.renderer.fitted_plane
    w.clear_selection()
    assert not w.selection and w.renderer.fitted_plane is original and original is not None
    assert len(w.renderer.plane_field_actors) == 1
    gui.select([0,1,3])
    w.fit_plane_btn.click()  # Collinear. A failed replacement must not lose the fit.
    assert w.renderer.fitted_plane is original and 'retained' in w.plane_label.text()
    w.show_plane_check.setChecked(False)
    assert w.renderer.fitted_plane is None and w.frame.info[PIN] is original
    w.show_plane_check.setChecked(True)
    w.change_frame(1)
    assert w.renderer.fitted_plane is None
    w.change_frame(0)
    assert w.renderer.fitted_plane is original
    gui.select([1,2,3])
    w.fit_plane_btn.click()
    assert w.renderer.fitted_plane.indices == (1,2,3)
    w.clear_plane_btn.click()
    assert not w.renderer.plane_field_actors and w.renderer.fitted_plane is None and PIN not in w.frame.info
    assert w.selection == [1,2,3] and w.doc.volume is not None


def test_pin_after_fit_align_without_selection_undo_and_unpin(gui):
    w = setup(gui)
    w.fit_plane_btn.click()
    w.keep_plane_check.setChecked(True)
    w.clear_selection()
    before = w.renderer.fitted_plane
    w.plane_align_btn.click()
    np.testing.assert_allclose(w.renderer.fitted_plane.normal, [0,0,1], atol=1.e-12)
    assert abs(w.renderer.fitted_plane.center[2]) < 1.e-12
    w.undo_edit()
    np.testing.assert_allclose(w.renderer.fitted_plane.center, before.center)
    w.redo_edit()
    assert abs(w.renderer.fitted_plane.center[2]) < 1.e-12
    w.keep_plane_check.setChecked(False)
    gui.select([1,2])
    assert PIN not in w.frame.info and w.renderer.fitted_plane is None


def test_fixed_fit_is_document_local_and_restored_with_project(gui, tmp_path):
    w = setup(gui)
    w.keep_plane_check.setChecked(True)
    w.fitted_plane_controls.palette.setCurrentText(RGB)
    w.fit_plane_btn.click()
    fit = w.renderer.fitted_plane
    w.clear_selection()
    path = tmp_path/'saved.lele'
    assert w.save_project_to(path)
    other = tmp_path/'another.xyz'
    other.write_text('2\n\nH 1 0 0\nH 0 1 0\n')
    w._open_path_now(other)
    assert not w.keep_plane_check.isChecked() and w.renderer.fitted_plane is None
    assert not w.average_button.isEnabled() and not w.line_profile_button.isEnabled()
    w.change_frame(0, switch_doc=0)
    assert w.renderer.fitted_plane is fit
    w.clear_fitted_plane()
    w._load_project_path(path)
    assert w.keep_plane_check.isChecked() and w.fitted_plane_controls.palette.currentText() == RGB
    assert not w.selection and w.renderer.plane_field_actors
    np.testing.assert_array_equal(w.renderer.fitted_plane.points, fit.points)
    with pytest.raises(ValueError, match='plane geometry'):
        validate_saved_fit(replace(fit, normal=np.zeros(3)))


def test_fixed_plane_follows_global_origin_and_axes_but_not_local_edits(gui):
    from lele.coordinate_reorientation import transform_complete_frame
    w = setup(gui)
    w.keep_plane_check.setChecked(True)
    w.fit_plane_btn.click()
    gui.select([1])
    center = w.renderer.fitted_plane.center.copy()
    delta = -w.frame.positions[1].copy()
    w.move_selected_to_origin()
    np.testing.assert_allclose(w.renderer.fitted_plane.center, center + delta)
    rotation = np.array([[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]])
    transform_complete_frame(w.frame, rotation, [0.,0.,0.], volume=w.doc.volume)
    w.frame.positions[2,2] += 1.
    w.refresh_scene()
    np.testing.assert_allclose(w.renderer.fitted_plane.center, (center+delta) @ rotation.T)


@pytest.mark.parametrize('name', FIELD_PALETTES[1:])
def test_matplotlib_and_canvas_use_same_lookup(name):
    from lele.plane_field_rendering import slice_lookup
    from lele.plane_field import validate_plane_style
    validate_plane_style({'field_palette':name})
    limits = -1., 3.
    lut = slice_lookup(name, limits)
    observed = [lut.GetTableValue(j) for j in range(257)]
    expected = slice_colormap(name)(slice_norm(name, limits)(np.linspace(*limits, 257)))
    np.testing.assert_allclose(observed, expected, atol=1./255)
    if name in (BGR, RGB):
        stops = np.eye(3) if name == RGB else np.eye(3)[::-1]
        np.testing.assert_allclose(np.asarray(observed)[[0, 128, 256], :3], stops)


def test_2d_slice_color_limits_do_not_override_explicit_palette(gui):
    w = setup(gui)
    dialog = w._show_field_slice()
    try:
        dialog.palette_combo.setCurrentText(RGB)
        dialog.range_min.setText('-1')
        dialog.range_max.setText('3')
        dialog.manual_range.setChecked(True)
        dialog.canvas.draw()
        mesh = dialog.figure.axes[0].collections[0]
        np.testing.assert_array_equal(mesh.to_rgba(np.array([-1., 1., 3.]))[:, :3], np.eye(3))
        assert not dialog.symmetric.isChecked()
    finally:
        dialog.close()


@pytest.mark.parametrize('mode', ['planes', 'line'])
def test_field_buttons_auto_manual_y_and_exports(gui, tmp_path, mode):
    from lele.figure_export import export_figure
    w = setup(gui)
    w.keep_plane_check.setChecked(True)
    w.fit_plane_btn.click()
    gui.select([2,1])
    button = w.average_button if mode == 'planes' else w.line_profile_button
    assert button.isEnabled()
    button.click()
    d = w._analysis_windows[-1]
    assert d.mode == mode and d.profile is not None
    assert d.volume.data is w.doc.volume.data
    gui.app.processEvents()
    assert not d.grab().isNull()
    try:
        saved = d.profile
        d.auto_y.setChecked(False)
        d.y_min.setText('−3e-1')
        d.y_max.setText('.45')
        d.plot_button.click()
        assert d.profile is saved
        np.testing.assert_allclose(d.axes.get_ylim(), [-.3,.45])
        d.y_min.setText('nan')
        d.y_min.editingFinished.emit()
        assert 'finite' in d.note.text()
        np.testing.assert_allclose(d.axes.get_ylim(), [-.3,.45])
        d.y_min.setText('-.3')
        if mode == 'line':
            assert d.endpoints == [AtomImage(2), AtomImage(1)]
            d.samples.setValue(21)
        else:
            d.family.setCurrentIndex(4)
            d.planes.setValue(13)
            d.divisions.setValue(4)
        assert d.dirty and not d.export.isEnabled()
        d.plot_button.click()
        assert not d.dirty and d.export.isEnabled()
        np.testing.assert_allclose(d.axes.get_ylim(), [-.3,.45])
        if mode == 'planes':
            assert d.profile.area is not None and 0. in d.profile.distance
        d.auto_y.setChecked(True)
        lo, hi = d.axes.get_ylim()
        assert lo <= np.min(d.profile.values) and np.max(d.profile.values) <= hi
        csv = tmp_path/'profile.csv'
        with patch('lele.field_profile_dialog.QFileDialog.getSaveFileName', return_value=(str(csv), '')):
            d.export.click()
        assert csv.read_text(encoding='utf-8-sig').startswith('distance_A')
        svg = tmp_path/'plot.svg'
        export_figure(svg, d.figure)
        assert '<svg' in svg.read_text(encoding='utf-8')
    finally:
        d.close()


def test_canvas_picks_preserve_actual_periodic_images_and_stale_source_is_rejected(gui):
    f = Frame(['C','O'], [[1,1,1],[3,1,1]], np.eye(3)*5, (True,)*3)
    v = Volume(np.indices((5,5,5))[0], [0]*3, np.eye(3), periodic=True)
    gui.attach(f, volume=v)
    w = gui.window
    _set_images(w, [AtomImage(0), AtomImage(1, (-1,0,0))])
    d = w._show_field_profile('line')
    try:
        assert d.profile.distance[-1] == 3.
        gui.select([1,0])
        d.use_selection.click()
        assert d.profile.title == 'O2 → C1' and d.profile.distance[-1] == 2.
        f.positions[0, 0] += 1.
        d.use_selection.click()
        assert 'geometry changed' in d.note.text() and d.profile.distance[-1] == 2.
    finally:
        d.close()
