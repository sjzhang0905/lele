"""Analytic references for exact plane means, section quadrature and line samples."""
import csv
from pathlib import Path

import numpy as np
import pytest

from lele.boundary_selection import AtomImage
from lele.core import Frame, Volume
from lele.field_profiles import (atom_line, export_profile_csv, grid_average,
                                grid_families, parallel_average)
from lele.field_slice import grid_plane_slice
from lele.formats import load_document
from lele.output_text import LoadCancelled, output_read_session


def ramp(periodic=False, order='C'):
    basis = np.array([[.5, 0, 0], [.125, .375, 0], [.25, -.25, .625]])
    origin = np.array([-1.5, 2.5, -1.])
    points = np.moveaxis(np.indices((7, 6, 5)), 0, -1) @ basis + origin
    values = np.array(points @ [1, -2, 3] + .25, dtype='f4', order=order)
    return Volume(values, origin, basis, 'Analytic field', 'eV', periodic)


@pytest.mark.parametrize('axis', [0, 1, 2])
@pytest.mark.parametrize('order', ['C', 'F'])
@pytest.mark.parametrize('periodic', [True, False])
def test_native_mean_matches_existing_slices_and_two_physical_distances(monkeypatch, axis, order, periodic):
    monkeypatch.setattr('lele.field_profiles.BLOCK_SAMPLES', 80)
    v = ramp(periodic, order)
    n = v.data.shape[axis]
    before = v.data.copy()
    by_normal = grid_average(v, axis)
    along = grid_average(v, axis, along_vector=True)
    expected = [grid_plane_slice(v, axis, j/(n if periodic else n-1)).mean for j in range(n)]
    np.testing.assert_allclose(by_normal.values, expected, atol=1.e-6)
    np.testing.assert_array_equal(by_normal.values, along.values)
    np.testing.assert_allclose(by_normal.distance, np.arange(n)/np.linalg.norm(np.linalg.inv(v.voxel_vectors)[:, axis]))
    np.testing.assert_allclose(along.distance, np.arange(n)*np.linalg.norm(v.voxel_vectors[axis]))
    np.testing.assert_array_equal(v.data, before)
    assert by_normal.unit == 'eV' and len(by_normal.values) == n


def test_arbitrary_section_mean_of_linear_field_and_fitted_zero(tmp_path):
    v = ramp()
    center = v.origin + np.array([2, 1, 1]) @ v.voxel_vectors
    coeff = np.array([1., -2., 3.])
    p = parallel_average(v, coeff, center, planes=18, subdivisions=6)
    # Every point at distance d must have exactly this value.
    np.testing.assert_allclose(p.values, p.distance*np.linalg.norm(coeff) + center@coeff + .25, atol=2.e-13)
    assert len(p.values) == 19 and (p.distance == 0).sum() == 1
    assert np.all(p.area > 0) and p.area.max() > p.area[0]
    path = tmp_path/'planes.csv'
    export_profile_csv(p, path)
    with path.open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    np.testing.assert_allclose([float(row['area_A2']) for row in rows], p.area)


@pytest.mark.parametrize('periodic', [False, True])
def test_section_area_and_mean_of_constant_skew_grid(periodic):
    v = ramp(periodic)
    v.data[:] = -3.
    p = parallel_average(v, [0., 0., 1.], planes=8, subdivisions=6)
    nx, ny, nz = np.asarray(v.data.shape)-(0 if periodic else 1)
    np.testing.assert_allclose(p.distance, (np.arange(8)+.5)*(.625*nz/8))
    np.testing.assert_allclose(p.area, .5*nx*.375*ny)
    np.testing.assert_allclose(p.values, -3.)


def test_area_weighted_triangle_integration_converges():
    # Interpolation of x*y is exact on this grid. The diagonal section at the
    # center of the unit cube has y=1-x, so its mean is 1/6.
    x, y, _ = np.indices((2, 2, 2))
    v = Volume(x*y, [0, 0, 0], np.eye(3))
    def middle(refinement):
        p = parallel_average(v, [1, 1, 0], [.5]*3, planes=3, subdivisions=refinement)
        assert p.area[1] == pytest.approx(2**.5)
        return p.values[1]
    assert abs(middle(24)-1/6) < 1.e-4
    assert abs(middle(24)-1/6) < abs(middle(6)-1/6)/10


def test_fitted_grid_face_is_a_valid_zero_section():
    v = ramp()
    p = parallel_average(v, [0, 0, 1], v.origin, planes=5, subdivisions=3)
    assert p.distance[0] == 0. and len(p.values) == 6
    assert p.values[0] == pytest.approx(v.data[:, :, 0].mean())


def test_atom_line_in_oblique_grid_has_analytic_values_and_signed_units():
    v = ramp()
    xyz = v.origin + np.array([[1., 2., 3.], [4.5, .25, 1.]]) @ v.voxel_vectors
    f = Frame(['O', 'H'], xyz)
    p = atom_line(v, f, AtomImage(0), AtomImage(1), samples=11)
    np.testing.assert_allclose(p.xyz, np.linspace(*xyz, 11))
    np.testing.assert_allclose(p.values, p.xyz @ [1, -2, 3] + .25)
    np.testing.assert_allclose(p.distance, np.linspace(0., np.linalg.norm(xyz[1]-xyz[0]), 11))
    assert p.unit == 'eV' and p.title == 'O1 → H2'


def test_periodic_images_are_explicit_and_shortest_path_optional():
    v = Volume(np.indices((4, 4, 4))[0], [0]*3, np.eye(3), periodic=True)
    f = Frame(['C', 'C'], [[.25, 0, 0], [3.75, 0, 0]], np.eye(3)*4, (True,)*3)
    a, b = AtomImage(0), AtomImage(1)
    direct = atom_line(v, f, a, b, samples=3)
    near = atom_line(v, f, a, b, samples=3, shortest=True)
    picked = atom_line(v, f, a, AtomImage(1, (-1, 0, 0)), samples=3)
    np.testing.assert_array_equal(picked.values, near.values)
    np.testing.assert_allclose(near.values, [.25, 0., .75])
    np.testing.assert_allclose(direct.values, [.25, 2., .75])
    assert near.distance[-1] == .5 and direct.distance[-1] == 3.5
    assert 'C2[-1,0,0]' in near.title
    copy = atom_line(v, f, a, AtomImage(0, (1, 0, 0)))
    assert copy.distance[-1] == 4.


def test_nonperiodic_samples_outside_field_are_gaps_in_plot_and_csv(tmp_path):
    v = Volume(np.ones((3, 2, 2)), [0]*3, np.eye(3), unit='e/Å³')
    f = Frame(['H']*2, [[-1, 0, 0], [3, 0, 0]])
    p = atom_line(v, f, AtomImage(0), AtomImage(1), samples=5)
    np.testing.assert_array_equal(p.values, [np.nan, 1., 1., 1., np.nan])
    assert '2 uncovered' in p.detail
    path = tmp_path/'line.csv'
    export_profile_csv(p, path)
    with path.open(encoding='utf-8-sig') as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]['value'] == rows[-1]['value'] == ''
    assert rows[2]['unit'] == 'e/Å³' and float(rows[0]['x_A']) == -1.
    f.positions[:,2] = 3
    with pytest.raises(ValueError, match='no finite'):
        atom_line(v, f, AtomImage(0), AtomImage(1))


def test_source_readers_use_the_active_units_and_no_extra_volume_division(tmp_path):
    from test_volumetric_readers_v320 import vasp_text
    path = tmp_path/'CHGCAR'
    path.write_text(vasp_text([-24]*4+[24]*4))
    doc = load_document(path)
    p = grid_average(doc.volume)
    assert p.unit == 'e/Å³'
    np.testing.assert_array_equal(p.values, [-1., 1.])
    np.testing.assert_allclose(atom_line(doc.volume, doc.frames[0], AtomImage(0),
                                        AtomImage(1), samples=3).values, [-1., 0., 1.])
    example = Path(__file__).resolve().parents[1]/'examples'/'artificial_signed_field.cube'
    doc = load_document(example)
    p = atom_line(doc.volume, doc.frames[0], AtomImage(0), AtomImage(1))
    assert np.all(np.isfinite(p.values)) and p.unit == doc.volume.unit
    assert 'XY / Z' in grid_families(doc.volume)[2]
    skew = ramp(True)
    f = Frame(['C'], [[0,0,0]], np.array(skew.data.shape)[:,None]*skew.voxel_vectors, (True,)*3)
    assert 'ab / c' in grid_families(skew, f)[2] and 'XY' not in grid_families(skew)[2]


def test_cancelled_sampling_and_export_leave_existing_destination_intact(tmp_path):
    v = ramp()
    path = tmp_path/'existing.csv'
    path.write_text('keep')
    p = grid_average(v)
    cancelled = False
    with output_read_session(cancelled=lambda: cancelled):
        cancelled = True
        with pytest.raises(LoadCancelled):
            grid_average(v)
        with pytest.raises(LoadCancelled):
            parallel_average(v, [0, 0, 1])
        with pytest.raises(LoadCancelled):
            export_profile_csv(p, path)
        cancelled = False
    assert path.read_text() == 'keep'
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize('normal', [[0,0,0], [1,0], [np.nan,0,1]])
def test_invalid_normal(normal):
    with pytest.raises(ValueError, match='normal'):
        parallel_average(ramp(), normal)


def test_degenerate_grid_and_bad_values_are_rejected():
    v = ramp()
    v.data[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match='non-finite'):
        grid_average(v)
    v.voxel_vectors[0] = 0.
    with pytest.raises(ValueError, match='nonsingular'):
        grid_average(v)
    f = Frame(['C'], [[0, 0, 0]])
    with pytest.raises(ValueError, match='distinct atom'):
        atom_line(ramp(), f, AtomImage(0), AtomImage(0))
