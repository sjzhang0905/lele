"""LELE 6.0.6 — steady measurements, tab typography, menu and unlit lattice lines."""
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QLabel
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkRenderingCore import vtkPolyDataMapper, vtkWindowToImageFilter

from lele.caterpillar_display import draw_guides
from lele.core import Frame
from test_periodic_fragment_ui_v171 import gui
from test_png_export import drawing
from test_workspace_v602 import show


@pytest.mark.parametrize('style', ['Fusion', 'Windows'])
def test_measurement_editor_never_moves_the_inspectors(gui, style):
    app = gui.app
    previous = app.style().objectName()
    if not app.setStyle(style):
        pytest.skip(f'{style} unavailable')
    try:
        w = show(gui)
        footer = w.footer_row

        def heights():
            app.processEvents()
            app.processEvents()
            return tuple(widget.height() for widget in
                         (footer, w.tabs, w.atom_table, w.selection_tabs, w.vtk))

        for width in (1600, 1280, 1100, 800):
            w.resize(width, 820)
            initial = heights()
            for count in (1, 2, 3, 4, 2, 0):
                gui.select(range(count))
                assert heights() == initial
                assert w.measurement_value.isVisible() == (count >= 2)
                assert w.measurement_set.isVisible() == (count >= 2)
                if count < 2:
                    continue
                controls = (w.summary_label, w.short_contacts_button, w.measurement_label,
                            w.measurement_value, w.measurement_set)
                for control in controls:
                    assert footer.rect().contains(control.geometry())
                    assert abs(control.geometry().center().y() - footer.rect().center().y()) <= 1
                assert all(a.geometry().right() < b.x() for a, b in zip(controls, controls[1:]))
                if count == 2:
                    assert 'C1—C2' in QLabel.text(w.measurement_label)
                    assert 'Bond length' in w.measurement_label.toolTip()
                    assert w.measurement_value.value() == pytest.approx(np.sqrt(2), abs=.0001)
    finally:
        app.setStyle(previous)


def test_tab_font_is_local_and_dipole_is_grouped_with_orbitals(gui):
    w = show(gui)
    for tabs in (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs):
        font = tabs.tabBar().font()
        if tabs.font().pointSizeF() > 0:
            assert font.pointSizeF() == pytest.approx(tabs.font().pointSizeF() + 1.5)
        else:
            assert font.pixelSize() == tabs.font().pixelSize() + 2
        assert tabs.font().pointSizeF() == w.font().pointSizeF()
    items = w.analysis_menu.actions()
    assert items[0] == w.overview_action
    pos = items.index(w.dipole_action)
    assert items.count(w.dipole_action) == 1
    assert items[pos-2].text() == 'Electronic structure'
    assert items[pos-1:pos+2] == [w.orbital_action, w.dipole_action, w.transition_action]


def lattice_actors(draw):
    return [a for a in draw.dynamic if a.IsA('vtkActor')
            and isinstance(a.GetMapper(), vtkPolyDataMapper)
            and a.GetMapper().GetInput().GetNumberOfLines()]


def assert_black_line(actor):
    assert not actor.GetPickable()
    assert not actor.GetMapper().GetScalarVisibility()
    assert not actor.GetProperty().GetLighting()
    assert actor.GetProperty().GetColor() == (0., 0., 0.)


@pytest.mark.parametrize('boundary', [False, True])
def test_unit_cell_is_black_and_pixel_identical_after_lighting_changes(drawing, boundary):
    draw, scene, window = drawing
    frame = Frame(['C'], [[2, 2, 2]], np.eye(3) * 4, (True,) * 3)
    draw.options.unit_cell = True
    draw.options.boundary_enabled = boundary
    draw.options.boundary_bounds = ((0, 2), (0, 1), (0, 1))
    draw.set_scene(frame, reset_camera=True)
    line, = lattice_actors(draw)
    assert_black_line(line)
    assert line.GetProperty() not in draw._finished_properties
    assert any(p.GetLighting() for p in draw._finished_properties)
    for actor in draw.dynamic:
        actor.SetVisibility(actor == line)
    scene.GradientBackgroundOff()
    scene.SetBackground(1., 1., 1.)

    def pixels():
        window.Render()
        image = vtkWindowToImageFilter()
        image.SetInput(window)
        image.ReadFrontBufferOff()
        image.Update()
        return vtk_to_numpy(image.GetOutput().GetPointData().GetScalars()).copy()

    before = pixels()
    assert (before == 0).all(axis=1).sum() > 50
    draw.options.light_enabled = (True,) * 4
    draw.options.light_intensities = (4.,) * 4
    draw.options.surface_finish = 'Glossy'
    draw.options.highlight_brightness = 100.
    draw.apply_lighting()
    draw.refresh_surface_finish()
    assert_black_line(line)
    np.testing.assert_array_equal(pixels(), before)
    draw.options.unit_cell = False
    draw.set_scene(frame)
    assert not lattice_actors(draw)


def test_extra_tile_outline_and_neb_guide_use_the_same_black_lines(drawing):
    draw, scene, window = drawing
    frame = Frame(['C'], [[2, 2, 2]], np.eye(3) * 4, (True,) * 3)
    draw.clear()
    draw.periodic_preview = SimpleNamespace(supercell_min=(-1, 0, 0), supercell_extent=(2, 1, 1))
    draw._periodic_supercell_outline(frame)
    line, = lattice_actors(draw)
    assert_black_line(line)
    assert line.GetMapper().GetInput().GetNumberOfLines() == 12
    np.testing.assert_allclose(line.GetBounds(), [-4, 4, 0, 4, 0, 4])
    draw.clear()
    frame.info['neb_cell_lines'] = [([0, 0, 0], [4, 0, 0])]
    draw_guides(draw, frame)
    guide, = lattice_actors(draw)
    assert_black_line(guide)
    assert guide.GetMapper().GetInput().GetNumberOfLines() == 1
