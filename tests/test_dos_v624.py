"""F channels, live legends and the initial TDOS view in LELE 6.2.4."""
import csv
from unittest.mock import patch

import numpy as np
import pytest
from matplotlib.figure import Figure

from lele.dos_curves import Source, export_csv, projection_curves, total_curve
from lele.dos_plot import PlotOptions, draw_dos, panel_groups
from lele.vasp_dos import AmbiguousLayout, read_dos_pair
from test_dos_v510 import pair


KEYS = ('f-3', 'f-2', 'f-1', 'f0', 'f+1', 'f+2', 'f+3')
NAMES = ('fy(3x²−y²)', 'fxyz', 'fyz²', 'fz³', 'fxz²', 'fz(x²−y²)', 'fx(x²−3y²)')


def read_f(folder, channels, resolved=True):
    files = pair(folder, channels, 16 if resolved else 4)
    try:
        data = read_dos_pair(*files)
    except AmbiguousLayout as exc:
        layout = next(c for c in exc.choices if c.resolved == resolved and len(c.channels) == channels)
        data = read_dos_pair(*files, layout=layout)
    return Source(data, 'A')


@pytest.mark.parametrize('channels', [1, 2, 4])
def test_f_components_keep_the_file_columns_in_labels_and_csv(tmp_path, channels):
    source = read_f(tmp_path, channels)
    curves = projection_curves(source, [0], KEYS, by_orbital='component')
    for j, (c, name) in enumerate(zip(curves, NAMES, strict=True)):
        assert c.orbitals == (KEYS[j],)
        assert c.label == 'Fe 1 · ' + name
        for spin in range(channels):
            np.testing.assert_array_equal(c.raw[spin], (9 + j)*100 + 10*spin + np.arange(5))
    combined, = projection_curves(source, [0], KEYS, by_orbital='shell')
    assert combined.label == 'Fe 1 · f'
    np.testing.assert_array_equal(combined.raw, sum(c.raw for c in curves))
    part, = projection_curves(source, [0], ['f0','f-3','f0'])
    assert part.label == 'Fe 1 · fz³+fy(3x²−y²)'
    path = tmp_path / 'seven.csv'
    export_csv(path, curves, True, sigma=0.)
    with path.open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 5 and len(rows[0]) == 1 + (14 if channels == 2 else 7)
    for c in curves:
        for j, row in enumerate(rows):
            if channels == 2:
                assert float(row[c.label+' up']) == c.raw[0,j]
                assert float(row[c.label+' down']) == -c.raw[1,j]
            else:
                assert float(row[c.label]) == c.raw[0,j]


@pytest.mark.parametrize('channels', [1, 2, 4])
def test_shell_only_f_is_never_split(tmp_path, channels):
    src = read_f(tmp_path, channels, resolved=False)
    curve, = projection_curves(src, [0], ['f'])
    assert curve.label == 'Fe 1 · f'
    with pytest.raises(ValueError, match='available'):
        projection_curves(src, [0], ['f0'])


def spectrum(tmp_path, channels=2):
    data = read_dos_pair(*pair(tmp_path, channels, 0, n=1001))
    data.fermi = 4.5
    x = np.linspace(-30., 20., len(data.energy))
    data.energy = x + data.fermi
    data.total.fill(0.)
    data.total[0][(x >= -6.5) & (x <= -1)] = 2.
    data.total[-1][(x >= 1.3) & (x <= 4.8)] = 4.
    data.total[0][(x >= -24.) & (x <= -23.)] = 6000.
    return Source(data, 'Example')


def axes(curves, **settings):
    fig = Figure(layout='constrained')
    draw_dos(fig, panel_groups(curves, 'panels'), PlotOptions(sigma=0., **settings))
    return fig.axes


@pytest.mark.parametrize('channels', [1, 2])
def test_tdos_auto_suppresses_empty_edges_and_separated_deep_states(tmp_path, channels):
    src = spectrum(tmp_path, channels)
    c = total_curve(src)
    original = c.raw.copy()
    ax, = axes([c])
    a, b = ax.get_xlim()
    assert -15 < a < -6.5 and 4.8 < b < 14
    assert ax.get_ylim() == pytest.approx((0. if channels == 1 else -4.36, 4.36))
    assert len(ax.lines[0].get_xdata()) == 1001
    np.testing.assert_array_equal(c.raw, original)
    full, = axes([c], full_range=True)
    assert full.get_xlim() == pytest.approx((-30., 20.))
    assert full.get_ylim()[1] > 6000
    manual, = axes([c], xlim=(-25., 2.), ylim=(-8., 8.))
    assert manual.get_xlim() == (-25., 2.) and manual.get_ylim() == (-8., 8.)
    export_csv(tmp_path/'tdos.csv', [c], True)
    with (tmp_path/'tdos.csv').open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1001 and float(rows[0]['E-Ef (eV)']) == -30.
    assert float(rows[-1]['E-Ef (eV)']) == 20.


def test_auto_handles_gaps_mirrored_spins_shifts_and_file_energy(tmp_path):
    s = spectrum(tmp_path)
    x = s.data.energy - s.data.fermi
    s.data.total.fill(0)
    s.data.total[0, (x >= -12.) & (x <= -9.)] = 1.
    s.data.total[1, (x >= 7.) & (x <= 9.)] = 2.
    s.shift = -1.75
    ax, = axes([total_curve(s)])
    lo, hi = ax.get_xlim()
    assert lo < -12 + s.shift < s.shift < 9 + s.shift < hi
    raw, = axes([total_curve(s)], relative=False)
    assert raw.get_xlim() == pytest.approx((lo + s.data.fermi, hi + s.data.fermi))
    other = Source(s.data, 'B', shift=4.)
    both, = axes([total_curve(s),total_curve(other)])
    assert both.get_xlim() == pytest.approx((lo,hi+other.shift-s.shift))
    s.data.total.fill(0)
    blank, = axes([total_curve(s)])
    assert blank.get_xlim() == pytest.approx((-30 + s.shift,20 + s.shift))
    assert blank.get_ylim()[0] < 0 < blank.get_ylim()[1]


def test_distant_pdos_stays_visible_and_manual_zoom_wins(tmp_path):
    from lele.dos_curves import Curve
    s = spectrum(tmp_path)
    y = np.zeros_like(s.data.total)
    y[0,130] = 3.
    p = Curve(s, 'Ce 1 · fz³', y, (0,), ('f0',), panel=2)
    cs = [total_curve(s), p]
    ax, proj = axes(cs)
    assert ax.get_xlim() == proj.get_xlim() == (-30.,20.)
    assert proj.get_ylim()[1] > 3.
    assert axes(cs,xlim=(-4.,4.))[0].get_xlim() == (-4.,4.)
    p.visible = False
    assert axes(cs)[0].get_xlim()[0] > -20.


def test_continuous_tdos_ends_in_valleys_and_signed_curves_stay_visible(tmp_path):
    s = spectrum(tmp_path)
    x = s.data.energy - s.data.fermi
    s.data.total[0] = 10. - 4.*np.exp(-((x + 7.)**2)) - 5.*np.exp(-((x - 6.)**2))
    s.data.total[1].fill(0.)
    ax, = axes([total_curve(s)])
    assert ax.get_xlim() == pytest.approx((-7., 6.))
    s.mode = 'difference'
    s.data.total[1] = s.data.total[0]
    s.data.total[1, np.abs(x) <= .4] += 2.
    ax, = axes([total_curve(s)])
    assert -3. < ax.get_xlim()[0] < -.4 and .4 < ax.get_xlim()[1] < 3.
    assert ax.get_ylim() == pytest.approx((-2.18,2.18))


def test_out_of_grid_fermi_and_coarse_data_keep_full_grid(tmp_path):
    s = spectrum(tmp_path)
    s.data.fermi = 52.
    ax, = axes([total_curve(s)], relative=False)
    assert ax.get_xlim() == pytest.approx(s.data.energy[[0,-1]])
    s.data.fermi = 0.
    s.data.energy = np.linspace(-30.,20.,6)
    s.data.total = np.ones((2,6))
    ax, = axes([total_curve(s)])
    assert ax.get_xlim() == (-30.,20.)


def test_hover_legend_and_editable_exports(tmp_path):
    from PySide6.QtWidgets import QApplication, QWidget
    from matplotlib.backend_bases import MouseEvent
    from lele.dos_dialog import DensityOfStatesDialog
    from lele.figure_export import export_figure
    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    owner.doc = None
    dlg = DensityOfStatesDialog(owner)
    try:
        dlg.show()
        dlg.resize(1160, 800)
        app.processEvents()
        dlg.open_pair(*pair(tmp_path, 2, 16))
        for k, expected in zip(KEYS,NAMES):
            button = dlg.picker.checks[k]
            assert button.text() == expected
            assert k in button.toolTip() and f'm = {k[1:]}' in button.toolTip()
        dlg.picker.shells['f'].click()
        dlg.add.click()
        app.processEvents()
        dlg.canvas.draw()
        ax = dlg.figure.axes[1]
        legend = ax.get_legend()
        assert legend.get_window_extent().y0 >= ax.bbox.y1
        assert len(legend.get_texts()) == 7
        for i, text in enumerate(legend.get_texts()):
            assert NAMES[i] in text.get_text()
            assert dlg.artists[text] is dlg.curves[i+1]
            assert KEYS[i] in dlg.items.item(i+1).toolTip()
            x,y = text.get_window_extent().get_points().mean(axis=0)
            ev = MouseEvent('motion_notify_event', dlg.canvas, x, y)
            dlg.canvas.callbacks.process('motion_notify_event', ev)
            assert KEYS[i] in dlg.canvas.toolTip()
        dlg.legend_hover(MouseEvent('motion_notify_event', dlg.canvas, 0, 0))
        assert not dlg.canvas.toolTip()
        export_figure(tmp_path/'pdos.svg', dlg.figure)
        svg = (tmp_path/'pdos.svg').read_text(encoding='utf-8')
        assert all(name in svg for name in NAMES)
        ax.set_xlim(-1.,1.)
        count = len(dlg.artists)
        for width in (802, 1230):
            dlg.resize(width, 790)
            for _ in range(3):
                app.processEvents()
            dlg.canvas.draw()
            assert ax.get_xlim() == (-1.,1.) and len(dlg.artists) == count
            legend = ax.get_legend()
            extent = legend.get_window_extent()
            assert extent.x0 >= 0 and extent.x1 <= dlg.figure.bbox.x1
            assert dlg.artists[legend.get_texts()[3]] is dlg.curves[4]
        dlg.items.setCurrentRow(4)
        assert 'fz³' in dlg.details.text()
        dlg.items.item(4).setText('Ce local')
        with patch('lele.dos_dialog.QFileDialog.getSaveFileName', return_value=(str(tmp_path/'edited.csv'), '')):
            dlg.save_data()
        assert 'Ce local' in (tmp_path/'edited.csv').read_text(encoding='utf-8-sig')
        dlg.plot.full_range.click()
        assert dlg.plot.options().full_range
        dlg.plot.near_fermi()
        assert not dlg.plot.options().full_range and dlg.plot.options().xlim == (-6.,4.)
        dlg.plot.reset_limits()
        assert dlg.plot.options().xlim is None and not dlg.plot.options().full_range
    finally:
        dlg.close()
        owner.close()
        app.processEvents()


def test_picker_preserves_independent_procar_headers():
    from PySide6.QtWidgets import QApplication
    from lele.dos_controls import OrbitalPicker
    app = QApplication.instance() or QApplication([])
    headers = tuple(f'f{i}' for i in range(7))
    picker = OrbitalPicker(headers)
    try:
        assert [picker.checks[k].text() for k in headers] == list(headers)
    finally:
        picker.close()
        app.processEvents()
