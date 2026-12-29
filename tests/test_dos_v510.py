"""DOSCAR channels use deliberately different weights, even for dxz and dyz."""
from pathlib import Path
import csv
import subprocess
import sys

import numpy as np
import pytest

from lele.dos_curves import Source, projection_curves, resolve_sites, total_curve, export_csv
from lele.vasp_dos import AmbiguousLayout, projection_layout, read_dos_pair


def pair(folder, nch=2, norb=9, n=5):
    folder.mkdir(parents=True, exist_ok=True)
    pos = folder / 'POSCAR'
    dos = folder / 'DOSCAR'
    pos.write_text('\n1\n4 0 0\n0 4 0\n0 0 4\nFe O\n2 1\nDirect\n0 0 0\n.5 0 0\n0 .5 0\n')
    header = f'2 -2 {n} 0.25 1'
    lines = [f'3 3 {int(bool(norb))} 0', '21.33333333 4e-10 4e-10 4e-10 0',
             '0', 'CAR', '', header]
    e = np.linspace(-2, 2, n)
    lines.extend(f'{x} ' + ('11 6 30 20' if nch == 2 else '17 50') for x in e)
    for a in range(3) if norb else ():
        lines.append(header)
        for i, x in enumerate(e):
            w = [1000*a + 100*o + 10*s + i for o in range(norb) for s in range(nch)]
            lines.append(f'{x} ' + ' '.join(map(str, w)))
    dos.write_text('\n'.join(lines) + '\n')
    return dos, pos


@pytest.mark.parametrize('nch', [1, 2, 4])
def test_channel_order_and_fermi(tmp_path, nch):
    data = read_dos_pair(*pair(tmp_path, nch))
    src = Source(data, 'a')
    assert src.offset(True) == -.25 and src.offset(False) == 0
    wanted = ['px', 'py', 'pz', 'dxz', 'dyz', 'dz2', 'dx2-y2', 'dxy']
    results = projection_curves(src, [0], wanted, by_orbital='component')
    assert [c.orbitals[0] for c in results] == wanted
    for c, column in zip(results, [3, 1, 2, 7, 5, 6, 8, 4]):
        for k in range(nch):
            np.testing.assert_array_equal(c.raw[k], 100*column + 10*k + np.arange(5))
    if nch == 4:
        src.mode = 'my'
        np.testing.assert_array_equal(results[0].tracks()[0][1], np.arange(5)+320)
        assert total_curve(src).tracks()[0][0] == 'density'


def test_physical_signs_sum_and_difference(tmp_path):
    data = read_dos_pair(*pair(tmp_path))
    data.total[1, 2] = -.01    # possible broadening artefact; never use abs()
    c = total_curve(Source(data, 'a'))
    assert c.tracks()[1][1][0] == -6 and c.tracks()[1][1][2] == .01
    for mode, value in [('down', 6), ('up', 11), ('sum', 17), ('difference', 5)]:
        c.source.mode = mode
        assert c.tracks()[0][1][0] == value
    assert data.total[1, 0] == 6 and data.total[1, 2] == -.01


def test_groups_and_duplicate_selections(tmp_path):
    src = Source(read_dos_pair(*pair(tmp_path)), 'a')
    ids = resolve_sites('Fe, 1 -2  O  1', src.data.frame.symbols)
    assert ids == (0, 1, 2)
    keys = ['px', 'py', 'pz', 'py', 'dxz']
    curves = projection_curves(src, ids, keys, by_site='element', by_orbital='shell', mean=True)
    assert len(curves) == 4 and curves[0].atoms == (0, 1)
    assert curves[0].label == 'Fe · p'
    np.testing.assert_array_equal(curves[0].raw[0], 2100+3*np.arange(5))
    assert len(projection_curves(src, ids, keys, by_site='atom', by_orbital='component')) == 12
    with pytest.raises(ValueError, match='limit'):
        projection_curves(src, ids, keys, by_site='atom', remaining=1)
    for bad in ('', '-1', '0', '4', '2-1', '1-500000000', 'Na', '3.5'):
        with pytest.raises(ValueError):
            resolve_sites(bad, src.data.frame.symbols)


@pytest.mark.parametrize('nch', [1, 2, 4])
def test_shell_only_never_invents_directional_dos(tmp_path, nch):
    data = read_dos_pair(*pair(tmp_path, nch, 3))
    assert 'LORBIT = 11' in data.note
    with pytest.raises(ValueError, match='available'):
        projection_curves(Source(data, 'a'), [0], ['dyz'])


def test_no_projection_and_ambiguous_layout(tmp_path):
    data = read_dos_pair(*pair(tmp_path, norb=0))
    assert data.projected is None and 'Total DOS only' in data.note
    paths = pair(tmp_path, 1, 16)
    with pytest.raises(AmbiguousLayout) as exc:
        read_dos_pair(*paths)
    choice = next(c for c in exc.value.choices if len(c.channels) == 1)
    assert read_dos_pair(*paths, layout=choice).projected.shape == (3, 16, 1, 5)
    for n, cols in [(1, 4), (2, 8)]:
        with pytest.raises(AmbiguousLayout):
            projection_layout(n, cols)


@pytest.mark.parametrize('bad', ['nan', 'short_row', 'short_file', 'grid', 'counts', 'nedos',
                                 'cell', 'append', 'wrong_format', 'reverse', 'empty_sites'])
def test_invalid_file_is_not_silently_plotted(tmp_path, bad):
    dos, pos = pair(tmp_path)
    lines = dos.read_text().splitlines()
    if bad == 'nan': lines[-1] = lines[-1].rsplit(' ', 1)[0]+' nan'
    if bad == 'short_row': lines[-1] = lines[-1].rsplit(' ', 1)[0]
    if bad == 'short_file': lines.pop()
    if bad == 'grid': lines[-1] = '1.5 '+lines[-1].split(' ', 1)[1]
    if bad == 'counts': lines[0] = '2 2 1 0'
    if bad == 'nedos': lines[11] = '2 -2 3 .25 1'
    if bad == 'cell': lines[1] = '99.2 1e-10 1e-10 1e-10'
    if bad == 'append': lines.append('2 4 12')
    if bad == 'wrong_format': lines[0] = '#Energy s p d tot'
    if bad == 'reverse': lines[7], lines[8] = lines[8], lines[7]
    if bad == 'empty_sites': del lines[11:]
    dos.write_text('\n'.join(lines))
    with pytest.raises(ValueError):
        read_dos_pair(dos, pos)


def test_memory_guard_and_partial_last_chunk(tmp_path):
    paths = pair(tmp_path, n=1029)
    with pytest.raises(MemoryError):
        read_dos_pair(*paths, max_values=6000)
    assert read_dos_pair(*paths).projected[2, 7, 1, 1028] == 3738


def test_native_csv_and_vector_export(tmp_path):
    from matplotlib.figure import Figure
    from lele.dos_plot import PlotOptions, panel_groups, draw_dos
    from lele.figure_export import export_figure
    a = Source(read_dos_pair(*pair(tmp_path/'a', n=5)), 'A')
    b = Source(read_dos_pair(*pair(tmp_path/'b', n=7)), 'B', .5)
    curves = [total_curve(a), *projection_curves(b, [1], ['dxz'])]
    path = tmp_path/'test.csv'
    export_csv(path, curves, True)
    with path.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 9
    assert float(rows[0]['E-Ef (eV)']) == -2.25
    assert float(rows[-1]['E-Ef (eV)']) == 1.75
    assert len(rows[0]) == 5 and float(list(rows[0].values())[-1]) == -1710
    assert list(rows[1].values())[1:3] == ['', '']
    fig = Figure(layout='constrained')
    mapping = draw_dos(fig, panel_groups(curves, 'panels'), PlotOptions(share_y=True))
    assert len(fig.axes) == 2 and len(mapping) >= 4
    assert fig.axes[0].get_ylim() == fig.axes[1].get_ylim()
    export_figure(tmp_path/'pdos.svg', fig)
    assert 'dxz' in (tmp_path/'pdos.svg').read_text(encoding='utf-8')


def test_dos_business_modules_are_headless_and_deferred():
    source = ('import sys, lele.analysis_targets, lele.vasp_dos, lele.dos_curves; '
              'assert not {"PySide6", "vtk", "matplotlib"}.intersection(sys.modules)')
    subprocess.run([sys.executable, '-c', source], cwd=Path(__file__).parents[1], check=True)
    source = ('import sys, lele.app; '
              'assert not {"lele.vasp_dos", "lele.dos_dialog", "matplotlib"}.intersection(sys.modules)')
    subprocess.run([sys.executable, '-c', source], cwd=Path(__file__).parents[1], check=True)


def test_nonstandard_poscar_scale_retains_constraints(tmp_path):
    dos, pos = pair(tmp_path)
    pos.write_text('Example\n-64\n1 0 0\n0 1 0\n0 0 1\nFe O\n2 1\nSelective dynamics\n'
                   'Direct\n0 0 0 T T F\n.5 0 0 T T T\n0 .5 0 F F F\n')
    frame = read_dos_pair(dos, pos).frame
    assert frame.info['vasp_fixed_axes'][0] == [False, False, True]
    assert frame.info['poscar_groups'] == [('Fe', 2),('O', 1)]


def test_read_and_export_cancellation_preserves_data(tmp_path):
    from lele.output_text import output_read_session, LoadCancelled
    files = pair(tmp_path)
    src = Source(read_dos_pair(*files), 'a')
    path = tmp_path / 'test.csv'
    path.write_text('original')
    cancelled = False
    with output_read_session(cancelled=lambda: cancelled):
        cancelled = True
        with pytest.raises(LoadCancelled):
            read_dos_pair(*files)
        with pytest.raises(LoadCancelled):
            export_csv(path, [total_curve(src)], True)
    assert path.read_text() == 'original'
    assert len(list(tmp_path.iterdir())) == 3
