"""The fast path must return the same directed images as the general search."""
import numpy as np
import pytest

from lele import periodic_geometry as geometry
from lele.core import Frame, nearby_pairs
from lele.pair_candidates import PAIR_SCAN_LIMIT, cartesian_pairs, unique_image_neighbors


def sorted_arrays(result):
    i, j, vectors, shifts = result
    rows = np.column_stack((i, j, shifts))
    order = np.lexsort(rows.T[::-1])
    return rows[order], vectors[order]


@pytest.mark.parametrize('pbc,c', [
    ((True, True, True), [[11,0,0],[0,12,0],[0,0,14]]),
    ((True, True, True), [[13,0,0],[21,11,0],[7,17,-12]]),
    ((True, True, False), [[12,2,0],[23,13,0],[0,0,0]]),
    ((True, False, True), [[13,2,1],[0,0,0],[33,9,13]]),
    ((False, True, False), [[0,0,0],[10,4,0],[0,0,0]]),
])
def test_periodic_medium_matches_ase_with_unwrapped_coordinates(monkeypatch,pbc,c):
    rng = np.random.default_rng(5000)
    cell = np.asarray(c, dtype=float)
    xyz = rng.uniform(-4,4,(180,3)) + (rng.integers(-6,6,(180,3)) * pbc) @ cell
    axis = pbc.index(True)
    xyz[1] = xyz[0] + 3 * cell[axis] + [.15,.05,.08]
    frame = Frame(['C'] * len(xyz), xyz, cell, pbc)
    reduced, _ = geometry._reduced_cell(tuple(cell.ravel()), pbc)
    assert unique_image_neighbors(pbc, reduced, xyz, 1.88) is not None
    fast, vectors = sorted_arrays(geometry.periodic_neighbors(frame, 1.88))
    bonds = geometry.periodic_bonds(frame, .88)
    contacts = geometry.short_contact_details(frame, .6)
    assert bonds and contacts
    monkeypatch.setattr(geometry, 'unique_image_neighbors', lambda *args: None)
    expected, general_vectors = sorted_arrays(geometry.periodic_neighbors(frame, 1.88))
    np.testing.assert_array_equal(fast, expected)
    np.testing.assert_allclose(vectors, general_vectors, atol=5e-12, rtol=0)
    assert bonds == geometry.periodic_bonds(frame, .88)
    reference = geometry.short_contact_details(frame, .6)
    def ids(rows):
        return [(r.first, r.second, r.image_shift) for r in rows]
    assert ids(contacts) == ids(reference)
    np.testing.assert_allclose([r.distance for r in contacts], [r.distance for r in reference],
                               atol=5e-12, rtol=0)


def test_cutoff_ties_multiple_self_images_and_size_fall_back():
    pbc = (True, True, True)
    cell = np.diag([3.,50.,50.])
    xyz = np.array([[0.,0.,0.],[1.5,0.,0.]])
    assert unique_image_neighbors(pbc,cell,xyz,1.5) is None
    assert unique_image_neighbors(pbc,cell,xyz,4.) is None
    assert unique_image_neighbors(pbc,cell,xyz + 1e12,.6) is None
    assert unique_image_neighbors(pbc,cell,np.zeros((PAIR_SCAN_LIMIT+1,3)),.6) is None
    xyz = np.vstack((xyz, np.random.default_rng(3).random((130,3)) * [3,50,50]))
    frame = Frame(['H']*len(xyz), xyz, cell, pbc)
    rows, _ = sorted_arrays(geometry.periodic_neighbors(frame,3.1))
    pairs = set(map(tuple, rows))
    assert {(0,1,-1,0,0), (0,1,0,0,0), (0,0,-1,0,0), (0,0,1,0,0)} <= pairs
    assert (0,0,0,0,0) not in pairs


@pytest.mark.parametrize('n', [0,1,128,129,500,1024,1025])
def test_nonperiodic_pairs_match_scipy_including_equal_distance(n):
    from scipy.spatial import cKDTree
    xyz = np.random.default_rng(35).uniform(-3.,3.,(n,3))
    if n >= 2:
        xyz[:2] = [[0.,0.,0.],[0.,.5,0.]]
    result = nearby_pairs(xyz, .5)
    assert result.shape[1] == 2
    assert set(map(tuple,result)) == cKDTree(xyz).query_pairs(.5)
    if not n:
        assert cartesian_pairs(xyz,.5).shape == (0,2)


def test_periodic_radius_strict_even_at_cutoff_and_after_edit():
    cell = np.eye(3)*10
    xyz = np.array([[0.,0.,0.],[9.,0.,0.]])
    pbc = (True,True,True)
    assert not len(unique_image_neighbors(pbc,cell,xyz,1.)[0])
    xyz[1,0] = 9.5
    rows, _ = sorted_arrays(unique_image_neighbors(pbc,cell,xyz,1.))
    np.testing.assert_array_equal(rows, [[0,1,-1,0,0],[1,0,1,0,0]])
