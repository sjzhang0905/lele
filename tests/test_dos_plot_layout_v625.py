"""Fixed plot rectangles, independent preview geometry and published images."""
import re
from unittest.mock import patch
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import pytest
from matplotlib.figure import Figure
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget, QDialog

from lele.figure_export import FigureExportToolbar, export_figure, save_figure_dialog
from lele.plot_canvas import PlotCanvas, PlotSize
from lele.plot_layout import DEFAULT_MM, MM, Panel3D, PREVIEW_DPI, PORTRAIT_MM
from lele.png_dialog import PngExportDialog
from lele.png_export import PngSettings


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def flush(app):
    for _ in range(4):
        app.processEvents()


def assert_box(ax, expected):
    np.testing.assert_allclose(ax.bbox.size / ax.figure.dpi * MM, expected, atol=1.e-7)
    box = ax.get_tightbbox(ax.figure.canvas.get_renderer())
    assert box.x0 >= 0 and box.y0 >= 0
    assert box.x1 <= ax.figure.bbox.x1 and box.y1 <= ax.figure.bbox.y1


def svg_boxes(path):
    root = ET.parse(path).getroot()
    rects = root.findall('.//{*}clipPath/{*}rect')
    return np.array([[float(r.get(k)) for k in ('width', 'height')] for r in rects]) * MM / 72


def widget_point(canvas, xy):
    r = canvas.preview_rect()
    fx, fy = xy / canvas.figure.bbox.size
    return QPointF(r.x() + fx * r.width(), r.bottom() - fy * r.height())


def test_dos_plot_fields_zoom_hover_and_resize(app, tmp_path):
    from lele.dos_dialog import DensityOfStatesDialog
    from test_dos_v510 import pair
    owner = QWidget()
    owner.doc = None
    dialog = DensityOfStatesDialog(owner)
    try:
        dialog.show()
        flush(app)
        dialog.open_pair(*pair(tmp_path, 2, 16))
        dialog.picker.shells['f'].click()
        dialog.add.click()
        dialog.tabs.setCurrentIndex(2)
        fields = dialog.plot.plot_size
        assert fields.values() == DEFAULT_MM
        canvas, fig = dialog.canvas, dialog.figure
        flush(app)
        canvas.draw()
        assert len(fig.axes) == 2
        ax = fig.axes[-1]
        ax.set_xlim(-1., 1.)
        fields.width_mm.setValue(112.5)
        fields.height_mm.setValue(58.)
        flush(app)
        expected = (112.5, 58.)
        assert ax.get_xlim() == (-1., 1.)
        for item in fig.axes:
            assert_box(item, expected)
        legend = ax.get_legend()
        assert legend.get_window_extent().y1 < fig.axes[0].bbox.y0
        initial_size = fig.get_size_inches().copy()
        initial_rects = [item.bbox.bounds for item in fig.axes]
        images, page_dimensions, scales = [], [], []
        for index, shape in enumerate(((830, 850), (1480, 675), (1220, 980))):
            dialog.resize(*shape)
            flush(app)
            assert ax.get_legend() is legend
            np.testing.assert_array_equal(fig.get_size_inches(), initial_size)
            np.testing.assert_allclose([a.bbox.bounds for a in fig.axes], initial_rects)
            r = canvas.preview_rect()
            assert r.width() / r.height() == pytest.approx(initial_size[0] / initial_size[1])
            scales.append(r.width())
            text = legend.get_texts()[3]
            center = text.get_window_extent().get_points().mean(axis=0)
            point = widget_point(canvas, center)
            np.testing.assert_allclose(canvas.mouseEventCoords(point), center)
            QTest.mouseMove(canvas, point.toPoint())
            flush(app)
            assert 'f0' in canvas.toolTip()
            svg = export_figure(tmp_path / f'dos{index}.svg', fig)
            np.testing.assert_allclose(svg_boxes(svg), [expected, expected], atol=1.e-5)
            pdf = export_figure(tmp_path / f'dos{index}.pdf', fig)
            page_dimensions.append(re.search(rb'/MediaBox\s*\[([^]]+)\]', pdf.read_bytes())[1])
            png = tmp_path / f'dos{index}.png'

            def accept(options):
                assert options.scale_combo.currentText() == '300 dpi'
                options.crop_check.setChecked(False)
                return QDialog.DialogCode.Accepted

            with patch('lele.figure_export.QFileDialog.getSaveFileName', return_value=(str(png), '')), \
                    patch.object(PngExportDialog, 'exec', accept):
                assert save_figure_dialog(dialog, fig) == png
            with Image.open(png) as image:
                np.testing.assert_array_equal(image.size, np.rint(300 * initial_size))
                assert image.info['dpi'][0] == pytest.approx(300, abs=.1)
                images.append(image.tobytes())
        assert max(scales) - min(scales) > 20
        assert len(set(images)) == len(set(page_dimensions)) == 1
        fields.reset_size()
        flush(app)
        assert canvas.axes_mm == DEFAULT_MM
        assert_box(ax, DEFAULT_MM)
        assert ax.get_xlim() == (-1., 1.)
    finally:
        dialog.close()
        owner.close()
        flush(app)


@pytest.mark.parametrize('font,digits', [(8, 1), (12, 7), (20, 10)])
def test_axis_labels_ticks_and_legend_only_change_margins(app, tmp_path, font, digits):
    fig = Figure()
    canvas = PlotCanvas(fig)
    ax = fig.add_subplot()
    ax.plot([0, 1], [1, 0], label='Measured series with an external legend')
    ax.set_yticks([0., 1.], ['0', '9' * digits], fontsize=font)
    ax.set_ylabel('Projected density (states/eV)', fontsize=font)
    ax.set_xlabel('Energy (eV)', fontsize=font)
    ax.set_title('Test signal', fontsize=font)
    ax.legend(loc='center left', bbox_to_anchor=(1., .5), fontsize=font)
    canvas.draw()
    assert_box(ax, DEFAULT_MM)
    np.testing.assert_allclose(svg_boxes(export_figure(tmp_path/'plot.svg', fig)),
                               [DEFAULT_MM], atol=1.e-5)
    canvas.close()


def test_actual_toolbar_edits_and_qt_picking(app):
    fig = Figure()
    canvas = PlotCanvas(fig)
    host = QWidget()
    toolbar = FigureExportToolbar(canvas, host)
    action = next(a for a in toolbar.actions() if a.text() == 'Plot…')

    def edit(dialog):
        fields = dialog.findChild(PlotSize)
        fields.width_mm.setValue(99.5)
        fields.height_mm.setValue(88.)
        return QDialog.DialogCode.Accepted

    with patch('lele.plot_canvas.QDialog.exec', edit):
        action.trigger()
    assert canvas.axes_mm == (99.5, 88.)
    with patch('lele.plot_canvas.QDialog.exec', return_value=QDialog.DialogCode.Rejected):
        action.trigger()
    ax = fig.add_subplot()
    line, = ax.plot([0., .5, 1.], [0., .5, 1.], 'o', picker=5)
    picked = []
    canvas.mpl_connect('pick_event', lambda e: picked.append((e.artist, e.ind[0])))
    canvas.show()
    canvas.draw()
    for size in ((1020, 400), (360, 750)):
        canvas.resize(*size)
        flush(app)
        assert_box(ax, (99.5, 88.))
        p = widget_point(canvas, ax.transData.transform((.5, .5)))
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=p.toPoint())
        assert picked[-1] == (line, 1)
    assert len(picked) == 2
    toolbar.zoom()
    p, q = [widget_point(canvas, ax.transData.transform((v, v))).toPoint() for v in (.2, .8)]
    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=p)
    QTest.mouseMove(canvas, q)
    flush(app)
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=q)
    flush(app)
    np.testing.assert_allclose(ax.get_xlim(), (.2, .8), atol=.01)
    np.testing.assert_allclose(ax.get_ylim(), (.2, .8), atol=.01)
    assert_box(ax, (99.5, 88.))
    canvas.close()
    host.close()


@pytest.mark.parametrize('side', ['top', 'left', 'right', 'bottom'])
def test_physical_maps_retain_proportions_and_colorbar(app, side):
    fig = Figure()
    canvas = PlotCanvas(fig)
    ax = fig.add_subplot()
    image = ax.imshow(np.arange(15).reshape(5, 3))
    ax.set(xlabel='u (Å)', ylabel='v (Å)', title='Potential')
    bar = fig.colorbar(image, ax=ax, location=side, shrink=.5, aspect=10)
    bar.set_label('Potential (eV)')
    for size in (DEFAULT_MM, (80., 170.), DEFAULT_MM):
        canvas.set_axes_size(*size)
        canvas.draw()
        assert_box(ax, size)
        assert not ax.get_tightbbox(canvas.renderer).overlaps(bar.ax.get_tightbbox(canvas.renderer))
        x, y = np.abs(np.diag(ax.transData.get_matrix())[:2])
        assert x == pytest.approx(y)
        assert ax.get_xlim()[0] <= -.5 and ax.get_xlim()[1] >= 2.5
        assert ax.get_ylim()[0] >= 4.5 and ax.get_ylim()[1] <= -.5
        length = size[0] if side in ('top', 'bottom') else size[1]
        assert max(bar.ax.bbox.size) / fig.dpi * MM == pytest.approx(.5 * length)
    np.testing.assert_allclose(ax.get_ylim(), (4.5, -.5))
    canvas.close()


def test_individual_cohp_export_matches_twin_axes_and_page(app, tmp_path):
    from lele.cohp_plot import draw_cohp, Options, individual_svgs
    from lele.cohp_curves import make_curve
    from lele.lobster_cohp import read_cohp_pair
    from test_cohp_v520 import pair
    data = read_cohp_pair(*pair(tmp_path))
    fig = Figure()
    controls = PlotSize(PORTRAIT_MM)
    canvas = PlotCanvas(fig, controls)
    curves = [make_curve(data, [i]) for i in (0, 1)]
    draw_cohp(fig, data.energy, curves, Options())
    controls.width_mm.setValue(62.)
    controls.height_mm.setValue(104.5)
    expected = (62., 104.5)
    canvas.draw()
    for ax in fig.axes:
        assert_box(ax, expected)
    for a, b in zip(fig.axes[:2], fig.axes[2:]):
        np.testing.assert_allclose(a.bbox.bounds, b.bbox.bounds)
    assert fig.axes[0].bbox.x1 < fig.axes[1].bbox.x0
    for path in individual_svgs(tmp_path, data, (0, 1), None, Options(), canvas.axes_mm):
        np.testing.assert_allclose(svg_boxes(path), [expected], atol=1.e-5)
    canvas.close()


def test_3d_viewport_preserves_projected_units(app):
    fig = Figure()
    canvas = PlotCanvas(fig)
    ax = fig.add_subplot(axes_class=Panel3D)
    ax.plot([1, 2], [3, 5], [2, 1])
    ax.set_box_aspect((1., 1., 2.))
    original = ax.get_box_aspect().copy()
    for size in (DEFAULT_MM, PORTRAIT_MM):
        canvas.set_axes_size(*size)
        canvas.draw()
        assert_box(ax, size)
        np.testing.assert_allclose(ax.get_box_aspect(), original)
        x, y = np.diag(ax.transData.get_matrix())[:2]
        assert x == pytest.approx(y)
    canvas.close()


@pytest.mark.parametrize('ext', ['png', 'tif', 'jpg'])
def test_raster_print_density_and_canvas_restore(app, tmp_path, ext):
    fig = Figure()
    canvas = PlotCanvas(fig)
    ax = fig.add_subplot()
    ax.plot([2, 5], [1, 4])
    canvas.draw()
    inches = fig.get_size_inches().copy()
    for scale in (1, 2):
        dpi = PREVIEW_DPI * scale
        width, height = map(round, inches * dpi)
        settings = PngSettings(width, height, supersample=1)
        export_figure(tmp_path / ('test.' + ext), fig, settings)
        with Image.open(tmp_path / ('test.' + ext)) as image:
            assert image.size == (width, height)
            assert image.info['dpi'][0] == pytest.approx(dpi, abs=.1)
        np.testing.assert_allclose(fig.get_size_inches(), inches)
        assert_box(ax, DEFAULT_MM)
    canvas.close()


def test_raster_spine_alignment_at_same_print_density(app, tmp_path):
    sizes = []
    for size in (7, 12, 22):
        fig = Figure()
        canvas = PlotCanvas(fig)
        canvas.set_axes_size(85., 50.)
        ax = fig.add_subplot()
        ax.set_xlabel('X', fontsize=size)
        ax.set_ylabel('Y', fontsize=size)
        ax.set_yticks([.1, .5, .9], ['0', '1', '8' * (size // 2)], fontsize=size)
        for spine in ax.spines.values():
            spine.set_color('red')
        canvas.draw()
        path = tmp_path / 'box.png'
        export_figure(path, fig, PngSettings(*map(round, fig.get_size_inches() * 300), supersample=1))
        with Image.open(path) as image:
            data = np.asarray(image)
            y, x = np.where((data[:, :, 0] > 200) & (data[:, :, 1] < 95))
            sizes.append((np.ptp(x), np.ptp(y)))
        canvas.close()
    assert len(set(sizes)) == 1
