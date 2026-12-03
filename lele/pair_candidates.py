"""Bounded NumPy searches for interactive structures.

Keep the general ASE/SciPy searches for large systems and for radii that
can reach multiple images. No global coordinate cache is needed after edits.
"""
import numpy as np


PAIR_SCAN_LIMIT = 1024
_BLOCK_ROWS = 64


def unique_image_neighbors(pbc, cell, positions, cutoff):
    """Return directed i, j, D, S in this basis or None for a general search.

    For a displacement shorter than r, absolute fractional component k
    cannot exceed r * ||inv(cell)[:, k]||. Below half a repeat, the only
    possible integer translation is the negative rounded component, even
    for a skew cell. This is a cutoff test, NOT a general minimum-image
    prescription. Self-images and ties require the general search.
    """
    n = len(positions)
    if not 0 < n <= PAIR_SCAN_LIMIT or not 0 < cutoff < np.inf:
        return None
    periodic = np.asarray(pbc, dtype=bool)
    inverse = np.linalg.inv(cell)
    bound = cutoff * np.linalg.norm(inverse, axis=0)
    # Be conservative near half-integers and for far-unwrapped coordinates.
    error = 64 * np.finfo(float).eps * max(
        1., np.linalg.norm(inverse, 1) * max(np.abs(positions).max(), np.linalg.norm(cell, 1)))
    if error >= 1.e-6 or np.any(bound[periodic] + error >= .5):
        return None

    fractional = (positions - positions[0]) @ inverse
    chunks = []
    for start in range(0, n, _BLOCK_ROWS):
        stop = min(n, start + _BLOCK_ROWS)
        possible = np.ones((stop - start, n), dtype=bool)
        possible[np.arange(stop-start), np.arange(start, stop)] = False
        for axis in range(3):
            delta = fractional[None, :, axis] - fractional[start:stop, None, axis]
            if periodic[axis]:
                delta -= np.rint(delta)
            possible &= np.abs(delta) <= bound[axis] + error
        i, j = np.nonzero(possible)
        i += start
        delta = positions[j] - positions[i]
        shift = -np.rint(np.where(periodic, delta @ inverse, 0.)).astype(np.int64)
        vectors = delta + shift @ cell
        inside = np.linalg.norm(vectors, axis=1) < cutoff
        chunks.append((i[inside], j[inside], vectors[inside], shift[inside]))
    return tuple(np.concatenate(arrays) for arrays in zip(*chunks))


def cartesian_pairs(positions, cutoff):
    """Undirected pairs including the cutoff, with bounded temporary storage."""
    xyz = np.asarray(positions, dtype=float)
    n = len(xyz)
    if not n:
        return np.empty((0, 2), dtype=np.intp)
    axis = np.ptp(xyz, axis=0).argmax()
    column = xyz[:, axis]
    indices = np.arange(n)
    chunks = []
    for start in range(0, n, _BLOCK_ROWS):
        stop = min(n, start + _BLOCK_ROWS)
        mask = np.abs(column[start:stop, None] - column[None, :]) <= cutoff
        mask &= indices[start:stop, None] < indices[None, :]
        i, j = np.nonzero(mask)
        i += start
        within = np.linalg.norm(xyz[j] - xyz[i], axis=1) <= cutoff
        chunks.append(np.column_stack((i[within], j[within])))
    return np.concatenate(chunks)
