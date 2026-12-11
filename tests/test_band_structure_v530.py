"""Analytic VASP fixtures, with an oblique cell, a path jump and a near-degeneracy."""
from pathlib import Path
import csv

import numpy as np
import pytest

from lele.band_analysis import atom_shares, band_weights, export_bands, main_sites, path_gap, reference
from lele.band_path import equivalent, read_path
from lele.band_plot import Style, draw_bands, nearest_states
from lele.vasp_bands import read_bands

FILES = Path(__file__).resolve().parents[1]/'examples'/'synthetic_bands'
INPUTS = {key:FILES/key.upper() for key in ('poscar','kpoints','procar')}
RAW = INPUTS['procar'].read_text()


def load(**overrides):
    return read_bands(**(INPUTS | overrides))


def tmpcar(folder,text):
    path = folder/'PROCAR'
    path.write_text(text)
    return path


def spins(folder):
    up = RAW.replace('occ. 2.000000','occ. 1.000000')
    down = up[up.index('# of k-points'):].replace('energy 6.0000000','energy 5.0000000')
    return tmpcar(folder,up+'\nspin component 2\n'+down)


def test_scalar_cells_and_metric():
    d = load(fermi=5.)
    assert d.energies.shape==(1,6,3) and d.weights[0].shape==(6,3,2,10)
    assert d.path.breaks==(3,) and d.path.labels==('Γ','X|Y','Γ')
    assert d.path.label(2)=='X' and d.path.label(3)=='Y' and 'k2' in d.path.label(1)
    np.testing.assert_array_equal(d.path.starts,[0,1,3,4])
    assert d.path.x[2]==d.path.x[3]==pytest.approx(np.pi*np.sqrt(1/4**2+1/12**2))
    assert d.path.x[5]-d.path.x[3]==pytest.approx(np.pi/3)
    assert d.orbitals==('s','py','pz','px','dxy','dyz','dz2','dxz','dx2-y2')
    assert not d.spinor and d.spins==('Scalar',)
    gap = path_gap(d)
    assert (gap.v,gap.c,gap.value,gap.direct)==((0,0,0),(0,2,1),2.,False)


def test_cartesian_path(tmp_path):
    d = load()
    x = tmp_path/'KP'
    x.write_text('Cartesian path\n3\nLine\nCartesian\n0 0 0 G\n.125 -.04166666666666667 0 X\n'
                 '0 .1666666666666667 0 Y\n0 0 0 G\n')
    cart = load(kpoints=x)
    np.testing.assert_allclose(d.path.x,cart.path.x)
    np.testing.assert_allclose(d.path.points,cart.path.points,atol=1.e-12)


def test_long_path_never_reduced_to_shortest_image(tmp_path):
    kp = tmp_path/'long'
    kp.write_text('unwrapped\n5\nLine\nReciprocal\n0 0 0\n1 0 0\n')
    path = read_path(kp,np.eye(3),5,None)
    assert path.x[-1]==pytest.approx(2*np.pi)
    assert equivalent(path.points[0],path.points[-1])


def test_fermi_independent_gap_and_last_record():
    d = load(outcar=FILES/'OUTCAR.example')
    assert d.fermi==5.
    g = path_gap(d)
    for mode,val in [('fermi',5.),('vbm',4.),('raw',0.)]:
        assert reference(d,g,mode)[0]==val
    for ef in (4.,0.,-62.,7.,None):
        assert path_gap(load(fermi=ef)).value==2.
    with pytest.raises(ValueError):
        load(fermi=4,outcar=FILES/'OUTCAR.example')
    with pytest.raises(ValueError):
        load(fermi=float('nan'))


@pytest.mark.parametrize('record',['NIONS = 4','E-fermi : ****','E-fermi : nan',
    'VRHFIN =C:\nVRHFIN =Si:\nions per type = 1 1',
    'direct lattice vectors\n1 0 0\n0 1 0\n0 0 1',
    'POSITION   TOTAL-FORCE\n----\n.1 0 0\n0 0 0'])
def test_outcar_disagreement(tmp_path,record):
    oc = tmp_path/'OUTCAR'
    oc.write_text('E-fermi : 1.0\n'+record)
    with pytest.raises(ValueError):
        load(outcar=oc)


def test_projected_weights_overlap_and_coverage():
    d = load()
    weights = band_weights(d,[0],None)
    assert weights[0,2,1]==pytest.approx(.1) and weights[0,2,2]==pytest.approx(.9)
    np.testing.assert_allclose(band_weights(d,[0,1],['s']),weights)
    assert band_weights(d,[],None) is None
    assert band_weights(d,[0],['pz']).max()==0
    for b,main in ((1,(1,)),(2,(0,))):
        shares,_ = atom_shares(d,(0,2,b))
        assert main_sites(shares)==main
        assert len(main_sites(shares,1.))==2
    shares,ids = atom_shares(d,(0,2,1),tolerance=.001)
    assert ids==(1,2) and main_sites(shares,.01)==(0,1)
    zero,_ = atom_shares(d,(0,2,1),['dyz'])
    assert main_sites(zero)==()
    d.weights[0][2,1] = 0
    assert band_weights(d,[1])[0,2,1]==0


def test_use_printed_ion_totals_for_unfiltered_requests():
    d = load()
    d.weights[0][2,1,0,0] = .099
    assert band_weights(d,[0])[0,2,1]==pytest.approx(.1)
    assert band_weights(d,[0],['s'])[0,2,1]==pytest.approx(.099)


def test_two_spin_channels(tmp_path):
    d = load(procar=spins(tmp_path))
    assert d.spins==('↑','↓') and d.energies.shape==(2,6,3)
    assert path_gap(d).value==1.
    assert path_gap(d,0).value==2. and path_gap(d,1).c[0]==1
    assert path_gap(d).c[0]==path_gap(d).v[0]==1
    d.energies[0,0,0] = 4.1
    assert 'opposite spins' in path_gap(d).label(d.path)
    assert len(atom_shares(d,(1,2,1), tolerance=.001)[1])==1
    assert band_weights(d,[1]).shape==d.energies.shape


def test_noncollinear_charge_only(tmp_path):
    lines = []
    for line in RAW.replace('occ. 2.000000','occ. 1.000000').splitlines():
        lines.append(line)
        if line.startswith('tot '):
            extra = [' '.join([out.split()[0]]+['-0.01']*10) for out in lines[-3:]]
            lines += 3 * extra
    d = load(procar=tmpcar(tmp_path,'\n'.join(lines)))
    assert d.spinor and d.spins==('Spinor',)
    assert path_gap(d).value==2
    np.testing.assert_allclose(band_weights(d,[0]),band_weights(load(),[0]))


def test_direct_by_equivalent_coordinates_even_across_different_samples():
    d = load()
    d.energies[0,5,1] = 5.
    d.energies[0,5,0] = 3.999
    g = path_gap(d)
    assert g.direct and g.v[1]==0 and g.c[1]==5


@pytest.mark.parametrize('change,reason', [('partial','Partial'),('overlap','overlap'),
                                            ('crossing','changes'),('empty','required')])
def test_no_spurious_positive_gap(change,reason):
    d = load()
    if change=='partial':
        d.occupations[0,1,0] = .9
    if change=='overlap':
        d.energies[0,1,0] = 7
    if change=='crossing':
        d.occupations[0,1,0] = 0
    if change=='empty':
        d.occupations[:] = 0
    assert path_gap(d).value is None and reason in path_gap(d).reason


@pytest.mark.parametrize('old,new', [('ions: 2','ions: 3'),('k-point 2','k-point 4'),
    ('0.25 0 0 weight','0.45 0 0 weight'),('band 2 #','band 3 #'),
    ('py pz','pz pz'),('0.500','nan'),('0.500','-0.5'),
    ('ion s py','ion s'),('tot 0.500','1 0.500'),('band 1 # energy 4.0000000','band 1 # energy inf')])
def test_reject_mismatched_files_or_rows(tmp_path,old,new):
    raw = RAW.replace(old,new,1)
    assert raw != RAW
    with pytest.raises(ValueError):
        load(procar=tmpcar(tmp_path,raw))


def test_truncation_and_budget(tmp_path):
    with pytest.raises(ValueError):
        load(procar=tmpcar(tmp_path,RAW[:RAW.rindex('tot ')]))
    with pytest.raises(MemoryError):
        load(max_values=10)
    with pytest.raises(MemoryError):
        load(max_values=700)


def test_draw_and_pick_on_either_side_of_jump():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    d = load(fermi=5)
    fig = Figure()
    canvas = FigureCanvasAgg(fig)
    ax = draw_bands(fig,d,path_gap(d),Style(),band_weights(d,[0]))
    canvas.draw()
    assert len(ax.collections[0].get_segments()) == 3*2
    def hit(k,e):
        xy = ax.transData.transform((d.path.x[k],e-5))
        return nearest_states(ax,d,5.,*xy)
    assert (0,2,1) in hit(2,6) and (0,2,2) in hit(2,6)
    assert (0,3,1) in hit(3,8.2)
    assert not hit(3,7)
    assert len(set(ax.collections[1].get_linewidths()))>1


def test_export_raw_samples(tmp_path):
    d = load(fermi=5)
    path = tmp_path/'data.csv'
    export_bands(path,d,5,[1],['pz'],band_weights(d,[1],['pz']))
    with path.open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows)==18
    a,b = rows[7],rows[10]
    assert a['distance_inv_angstrom']==b['distance_inv_angstrom']
    assert a['segment']!=b['segment'] and a['energy_eV']!=b['energy_eV']
    assert a['selected_atoms']=='2' and float(a['plot_eV'])==1.
    assert float(a['projected_fraction'])==pytest.approx(.9)


def test_display_smoothing_preserves_spins_breaks_and_raw_data():
    from types import SimpleNamespace
    from lele.band_plot import displayed_energies
    from lele.curve_style import gaussian_samples
    # Each spin and path has a distinct baseline; endpoints are symmetry points.
    energies = np.tile([0., 4., 0., 100., 102., 100.], (2, 1)).reshape(2, 6, 1)
    energies[1] += 200.
    original = energies.copy()
    data = SimpleNamespace(energies=energies, path=SimpleNamespace(per_segment=3))
    result = displayed_energies(data, 1.)
    np.testing.assert_array_equal(result[:, [0, 2, 3, 5]], original[:, [0, 2, 3, 5]])
    assert 0. < result[0, 1, 0] < 4. and 100. < result[0, 4, 0] < 102.
    np.testing.assert_allclose(result[1] - result[0], 200.)
    np.testing.assert_array_equal(energies, original)
    np.testing.assert_allclose(gaussian_samples([1., 1., np.nan, 50., 50.], 3),
                               [1., 1., np.nan, 50., 50.], equal_nan=True)
