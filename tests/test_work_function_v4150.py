"""Native VASP grid, reference energy, script-compatible tables and UI."""
import sys
import subprocess
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from lele.formats import load_document
from lele.work_function import (PotentialSource, analyze, export_data, read_fermi,
                                read_locpot, read_planar_table)
from test_periodic_fragment_ui_v171 import gui


def potential(tmp_path, *, blocks=2, separator='1.0D+00\n1.0E+00\n'):
    path = tmp_path / 'LOCPOT'
    # Surface spacing is 16 Å, whereas the oblique c vector is longer.
    geom = 'slab\n1\n2 0 0\n0 2 0\n4 0 16\nCu H\n1 1\nDirect\n0 0 0\n0 .5 0\n\n'
    channels = []
    for i in range(blocks):
        values = np.repeat(np.r_[[-4., -3.], [5.]*6] + 2*i, 4)
        channels.append('2 2 8\n' + ' '.join(map(str, values)) + '\n')
    path.write_text(geom + separator.join(channels))
    return path


def outcar(tmp_path, value='-1.2D+00'):
    path = tmp_path / 'OUTCAR'
    path.write_text(
        'VRHFIN =Cu : 3d\n VRHFIN =H : 1s\n ions per type = 1 1\n'
        'direct lattice vectors     reciprocal lattice vectors\n'
        '2 0 0 1 0 0\n0 2 0 0 1 0\n4 0 16 0 0 1\n'
        'E-fermi : 8.321\n E-fermi  : ' + value + '    XC(G=0): -1\n'
        ' POSITION          TOTAL-FORCE (eV/Angst)\n------\n'
        '2 0 0 0 0 0\n0 1 0 0 0 0\n')
    return path


def test_collinear_grids_have_correct_unit_distance_and_means(tmp_path):
    path = potential(tmp_path)
    doc = load_document(path)
    assert len(doc.volumes) == 2
    src = PotentialSource.from_document(doc)
    for i, level in enumerate([5., 7., 6.]):
        x, y = src.profile(2, i)
        np.testing.assert_allclose(x, np.arange(8)*2)
        np.testing.assert_allclose(y[2:], level)
        assert np.shares_memory(src.grids[0].data, doc.volumes[0].data)
        result = analyze(x, y, window=1, bounds=(6., 12.), fermi=0.)
        assert result.phi == level and not result.warnings
    assert src.frame.cell[2, 0] == 4
    assert read_fermi(outcar(tmp_path), src.frame) == -1.2  # periodic positions


@pytest.mark.parametrize('blocks', [1, 4])
def test_only_scalar_channel_for_nonmagnetic_or_spinor(tmp_path, blocks):
    src = read_locpot(potential(tmp_path, blocks=blocks))
    assert len(src.channels) == 1
    assert src.profile()[1][-1] == 5.
    with pytest.raises(ValueError):
        src.profile(0, 1)


@pytest.mark.parametrize('separator', ['1.0\n', '1.0 2.0 3.0\n', 'nan 1.0\n', '1.0\ntext\n'])
def test_bad_separator_never_leaves_partial_field(tmp_path, separator):
    doc = load_document(potential(tmp_path, separator=separator))
    assert doc.frames and not doc.volumes and doc.volume is None


def test_missing_second_grid_and_wrong_type(tmp_path):
    path = potential(tmp_path, blocks=1)
    path.write_text(path.read_text() + '1.0 1.0\n')
    with pytest.raises(ValueError, match='Missing mesh'):
        read_locpot(path)
    with pytest.raises(ValueError, match='Choose a LOCPOT'):
        read_locpot(tmp_path / 'CHGCAR')


def test_planar_table_header_extra_column_smoothing_and_roundtrip(tmp_path):
    path = tmp_path / 'PLANAR_AVERAGE.dat'
    path.write_text('# Averaged potential\nDistance(A) Potential(eV)\n'
                    '0 -8 99\n1 0D+00 22\n2 4\n3 5\n4 6\n5 6\n')
    x, y = read_planar_table(path).profile()
    result = analyze(x, y, window=2, bounds=(2., 4.), fermi=-1.)
    assert result.window == 3
    expected = np.array([-16, -4, 9, 15, 17, 18]) / 3.
    np.testing.assert_allclose(result.smooth, expected)
    assert result.phi == pytest.approx(expected[2:5].mean()+1.)
    assert result.slope == pytest.approx(1.)
    assert result.spread == 2. and 'Potential is not flat' in result.warnings
    export_data(path, result)
    np.testing.assert_array_equal(read_planar_table(path).table, (x, y))
    csv = tmp_path/'v.csv'
    export_data(csv, result)
    np.testing.assert_allclose(np.loadtxt(csv, skiprows=1, delimiter=',').T,
                               (x, y, expected, [0, 0, 1, 1, 1, 0]))


def test_auto_rightmost_tie_no_fermi_and_top_five_percent():
    y = np.r_[np.ones(12), np.zeros(26), np.ones(12)]
    result = analyze(np.arange(50), y, window=1)
    assert result.method == 'Automatic' and result.phi is None
    assert result.selected[-1] and not result.selected[0]
    x = np.arange(-25., 26.)
    r = analyze(x, x**2, window=1)
    assert r.method == 'Top 5%' and 'No plateau found' in r.warnings
    assert r.selected[0] and r.selected[-1] and not r.selected[25]
    assert r.vacuum == pytest.approx((625+576)/2)


@pytest.mark.parametrize('kw', [dict(fermi=np.nan), dict(bounds=(9, 10)), dict(bounds=(3, 2)),
                                dict(bounds=(0, np.inf)), dict(window=-1)])
def test_analysis_input_errors(kw):
    with pytest.raises(ValueError):
        analyze([0., 1., 2.], [0., 1., 2.], **kw)


@pytest.mark.parametrize('data', ['# Empty\n', '0 4\n0 1\n', '1 8\n0 4\n',
                                  '0 nan\n1 1\n', '0 3\n1 nope\n', '0 3\n'])
def test_invalid_table(tmp_path, data):
    path = tmp_path / 'PLANAR_AVERAGE.dat'
    path.write_text(data)
    with pytest.raises(ValueError):
        read_planar_table(path)


@pytest.mark.parametrize('old, new', [('1 1\n', '1 5\n'), ('Cu :', 'Fe :'), ('4 0 16', '4 0 19'),
                                     ('0 1 0 0 0 0', '0 1.3 0 0 0 0'), ('-1.2D+00', 'NaN'),
                                     ('-1.2D+00', '****'), ('E-fermi', 'Something else')])
def test_wrong_outcar_or_invalid_final_energy(tmp_path, old, new):
    src = read_locpot(potential(tmp_path))
    path = outcar(tmp_path)
    path.write_text(path.read_text().replace(old, new))
    with pytest.raises(ValueError):
        read_fermi(path, src.frame)


def test_analysis_only_does_not_import_gui_or_plotter():
    subprocess.run([sys.executable, '-c', '''
import sys
from lele.work_function import analyze
assert analyze([0., 1.], [3., 3.], fermi=-1.).phi == 4.
assert not {'PySide6', 'vtkmodules', 'matplotlib'} & sys.modules.keys()
'''], check=True)


def test_synthetic_example_pair():
    folder = Path(__file__).resolve().parents[1] / 'examples' / 'synthetic_work_function'
    table = read_planar_table(folder / 'PLANAR_AVERAGE.dat')
    r = analyze(*table.profile(), fermi=read_fermi(folder / 'OUTCAR'))
    assert r.phi == pytest.approx(4.25) and not r.warnings


def test_menu_and_all_source_combinations(gui, tmp_path):
    w = gui.window
    assert w.work_function_action in w.analysis_menu.actions()
    # Start without a potential, then browse as a standalone analysis.
    w.work_function_action.trigger()
    dlg = w._analysis_windows[-1]
    gui.addCleanup(dlg.close)
    assert not dlg.save_button.isEnabled() and dlg.result is None
    path = potential(tmp_path)
    with patch('lele.work_function_dialog.QFileDialog.getOpenFileName', return_value=(str(path), '')):
        dlg.locpot.click()
    assert dlg.result.phi is None and not dlg.save_button.isEnabled()
    dlg.window_size.setValue(1)
    dlg.fermi.setText('0')
    dlg.refresh()
    assert dlg.result.phi == 5 and dlg.save_button.isEnabled()
    ef = outcar(tmp_path)
    dlg.load_outcar(ef)
    assert dlg.result.phi == pytest.approx(6.2)
    dlg.channel.setCurrentIndex(2)
    assert dlg.result.phi == pytest.approx(7.2)
    table = tmp_path / 'PLANAR_AVERAGE.dat'
    export_data(table, dlg.result)
    with patch('lele.work_function_dialog.QFileDialog.getOpenFileName', return_value=(str(table), '')):
        dlg.table.click()
    assert dlg.axis.isHidden() and dlg.result.phi == pytest.approx(7.2)
    assert 'OUTCAR' in dlg.fermi_source.text()
    dlg.fermi.setText('-2.1')
    dlg.refresh()
    assert 'Manual' in dlg.fermi_source.text() and dlg.result.phi == pytest.approx(8.1)
    # New source in a different directory does not inherit E_F.
    sub = tmp_path/'another_run'
    sub.mkdir()
    dlg.set_source(read_locpot(potential(sub)))
    assert dlg.result.fermi is None and not dlg.save_button.isEnabled()
    assert w.doc.format_name == 'XYZ'


def test_loaded_locpot_manual_ranges_and_gated_export(gui, tmp_path):
    from PIL import Image
    w = gui.window
    doc = load_document(potential(tmp_path))
    w._attach_loaded_document(doc)
    outcar(tmp_path)
    dlg = w.show_work_function()
    gui.addCleanup(dlg.close)
    gui.app.processEvents()
    assert dlg.result.fermi == -1.2 and dlg.source.grids[0].data is doc.volumes[0].data
    dlg.auto_vac.setChecked(False)
    dlg.xmin.setText('7.5')
    dlg.xmax.setText('12')
    dlg.auto_y.setChecked(False)
    dlg.ymin.setText('-8')
    dlg.ymax.setText('6.5')
    dlg.window_size.setValue(1)
    dlg.title.setText('Test slab')
    dlg.dpi.setValue(125)
    dlg.refresh()
    assert dlg.result.phi == pytest.approx(6.2) and dlg.result.selected.sum() == 3
    assert dlg.figure.axes[0].get_ylim() == (-8., 6.5)
    for ext in ('svg', 'pdf', 'png'):
        with patch('lele.work_function_dialog.QFileDialog.getSaveFileName',
                   return_value=(str(tmp_path/'figure'), f'{ext.upper()} (*.{ext})')):
            dlg.save_plot()
        assert (tmp_path / ('figure.' + ext)).stat().st_size > 500
    assert '6.200 eV' in (tmp_path/'figure.svg').read_text(encoding='utf-8')
    with Image.open(tmp_path/'figure.png') as img:
        assert img.info['dpi'][0] == pytest.approx(125, abs=0.02)
    dlg.fermi.clear()
    assert not dlg.save_button.isEnabled()
    dlg.refresh()
    assert dlg.result.phi is None and dlg.export_button.isEnabled()
    with patch('lele.work_function_dialog.QFileDialog.getSaveFileName') as choose:
        dlg.nav.save_figure()
        choose.assert_not_called()
    dlg.fermi.setText('not an energy')
    dlg.refresh()
    assert dlg.result is None and not dlg.save_button.isEnabled()


def test_conflicting_adjacent_outcar_does_not_silently_populate_fermi(gui, tmp_path):
    doc = load_document(potential(tmp_path))
    wrong = outcar(tmp_path)
    wrong.write_text(wrong.read_text().replace('VRHFIN =Cu', 'VRHFIN =Fe'))
    gui.window._attach_loaded_document(doc)
    dlg = gui.window.show_work_function()
    gui.addCleanup(dlg.close)
    assert dlg.result.phi is None and 'different elements' in dlg.fermi_source.text()
    assert not dlg.save_button.isEnabled()
