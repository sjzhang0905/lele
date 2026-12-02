from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image, ImageDraw

from lele.core import Frame
from lele.png_export import PngSettings, content_box, export_png
from test_periodic_fragment_ui_v171 import gui
from test_png_export import drawing


@pytest.mark.parametrize('boundary', [False, True])
def test_cropped_periodic_scene_tracks_visible_cell_only(drawing, tmp_path, boundary):
    draw, scene, window = drawing
    positions = [[6., 6., 6.], [6.9, 6., 6.]]
    molecule = Frame(['O', 'H'], positions)
    periodic = Frame(['O', 'H'], positions, np.eye(3)*12, (True,)*3)
    draw.options.boundary_enabled = boundary
    draw.options.unit_cell = True
    draw.set_scene(periodic, reset_camera=True)
    cam = scene.GetActiveCamera()
    cam.ParallelProjectionOn()
    cam.SetFocalPoint(6, 6, 6)
    cam.SetPosition(6, 6, 42)
    cam.SetViewUp(0, 1, 0)
    cam.SetParallelScale(8.)
    scene.ResetCameraClippingRange()
    settings = PngSettings(480, 360, 2, cropped=True)
    def capture(name):
        path = export_png(tmp_path/name, window, settings, mesh_items=draw._keepalive)
        assert path == tmp_path/(name+'.png')
        with Image.open(path) as image:
            return np.array(image)
    shown = capture('outline-shown')
    draw.options.unit_cell = False
    draw.set_scene(periodic)
    hidden = capture('outline-hidden')
    draw.set_scene(molecule)
    cluster = capture('cluster')
    # Cropped hidden-cell output must match the isolated cluster pixel for pixel.
    np.testing.assert_equal(hidden, cluster)
    assert shown.shape[0] > 4*hidden.shape[0] and shown.shape[1] > 4*hidden.shape[1]
    # All four projected edges survive cropping.
    ink = np.any(shown < 200, axis=2)
    assert sum(np.count_nonzero(ink, axis=0) > shown.shape[0]*.8) >= 2
    assert sum(np.count_nonzero(ink, axis=1) > shown.shape[1]*.8) >= 2


def test_transparent_cell_outline_adds_no_crop_margin():
    image = Image.new('RGBA', (800, 600), (255, 255, 255, 0))
    pen = ImageDraw.Draw(image)
    pen.rectangle((3, 9, 780, 590), outline=(40, 60, 120, 0), width=3)
    pen.rectangle((380, 290, 419, 309), fill=(24, 66, 189, 255))
    assert content_box(image, (255, 255, 255)) == (378, 288, 422, 312)


def test_image_chooser_prompts_for_resolved_file_before_overwrite(gui, tmp_path, monkeypatch):
    from lele.dialog_policy import QFileDialog, QDialog, QMessageBox
    from lele.figure_export import FILTERS
    clicked = []
    (tmp_path/'figure.png').write_bytes(b'original')
    monkeypatch.setattr(QFileDialog, 'exec', lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QFileDialog, 'selectedFiles', lambda self: [str(tmp_path/'figure')])
    def decline(parent, title, message, *args):
        clicked.append(message)
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, 'question', decline)
    name, _ = QFileDialog.getSaveFileName(None, 'Save', str(tmp_path), FILTERS, 'PNG image (*.png)')
    assert not name and len(clicked) == 1 and 'figure.png' in clicked[0]
    name, _ = QFileDialog.getSaveFileName(None, 'Save', str(tmp_path), FILTERS, 'SVG vector (*.svg)')
    assert Path(name) == tmp_path/'figure.svg' and len(clicked) == 1
    assert (tmp_path/'figure.png').read_bytes() == b'original'


def test_suffixless_plot_and_explicit_aliases(tmp_path):
    from matplotlib.figure import Figure
    from lele.figure_export import export_figure, figure_output_path
    figure = Figure()
    figure.subplots().plot([0, 1], [1, 0])
    name = export_figure(tmp_path/'path', figure)
    assert name == tmp_path/'path.svg' and ET.parse(name).getroot().tag.endswith('svg')
    for suffix in ('.TIFF', '.jpeg', '.PDF', '.SVG'):
        assert figure_output_path('a'+suffix).name == 'a'+suffix
