"""Reciprocal lattice and uniform k-point spacings. All internal lengths are in Å⁻¹."""
from dataclasses import dataclass
from math import ceil, floor, isclose, isfinite, tau
from operator import index

import numpy as np


@dataclass(frozen=True)
class MeshChoices:
    ratios: tuple
    lower: tuple
    upper: tuple


def reciprocal_vectors(frame):
    """Rows dual to periodic cell rows, lying in their span for wires and slabs.

    Inactive rows are zero sentinels, never reciprocal vectors along vacuum.
    """
    from .periodic_geometry import valid_periodic_cell
    mask = np.asarray(frame.pbc, dtype=bool)
    cell = np.asarray(frame.cell, dtype=float)
    if (cell.shape != (3, 3) or mask.shape != (3,) or not mask.any()
            or not np.isfinite(cell).all() or not valid_periodic_cell(cell, mask)):
        raise ValueError('Use a structure with independent periodic cell vectors.')
    rows = cell[mask]
    result = np.zeros_like(cell)
    result[mask] = tau * (np.linalg.inv(rows).T if mask.all() else
                          np.linalg.pinv(rows, rcond=3*np.finfo(float).eps).T)
    if not np.isfinite(result).all():
        raise ValueError('Invalid reciprocal lattice.')
    return result


def mesh_vectors(frame, pbc=None):
    """KPOINTS only. An explicit PBC mask acts on the complete 3D mesh.

    Automatic mode uses the input periodicity, including rank-deficient slabs.
    Do not change the physical reciprocal basis used by BZ and band tools.
    """
    if pbc is None:
        return reciprocal_vectors(frame)
    from .periodic_geometry import full_cell
    cell = np.asarray(frame.cell, dtype=float)
    if not isinstance(pbc, str) or pbc not in ('x', 'y', 'z', 'xy', 'xz', 'yz', 'xyz'):
        raise ValueError('Select x, y, z, xy, xz, yz or xyz.')
    if cell.shape != (3, 3) or not np.isfinite(cell).all() or not full_cell(cell):
        raise ValueError('Explicit PBC requires a full 3D cell. Use From file for a slab or wire.')
    vectors = tau * np.linalg.inv(cell).T
    if not np.isfinite(vectors).all():
        raise ValueError('Invalid reciprocal lattice.')
    # Rounding is component-wise. A zero sentinel forces N=1 and no spacing
    # for omitted axes without reprojecting any of the retained vectors.
    vectors[[axis not in pbc for axis in 'xyz']] = 0.
    return vectors


def mesh_choices(vectors, spacing):
    """Return both roundings, snapping only floating-point noise near integers."""
    if not isfinite(spacing) or spacing <= 0:
        raise ValueError('Target spacing must be finite and positive.')
    ratios = []
    for length in np.linalg.norm(vectors, axis=1):
        ratio = float(length) / spacing
        if not isfinite(ratio):
            raise ValueError('Choose a larger target spacing.')
        nearest = round(ratio)
        ratios.append(float(nearest) if isclose(ratio, nearest, rel_tol=2.e-14) else ratio)
    return MeshChoices(tuple(ratios), tuple(max(1, floor(n)) for n in ratios),
                       tuple(max(1, ceil(n)) for n in ratios))


def spacings(vectors, counts):
    """Per-direction spacing, with None for a non-periodic direction."""
    counts = tuple(index(x) for x in counts)
    if len(counts) != 3 or min(counts) < 1:
        raise ValueError('Enter three positive subdivision counts.')
    result = []
    for length, count in zip(np.linalg.norm(vectors, axis=1), counts):
        if not length and count != 1:
            raise ValueError('Non-periodic directions must have one subdivision.')
        result.append(float(length) / count if length else None)
    return tuple(result)


def kpoints_text(vectors, counts, *, gamma=True):
    """VASP automatic subdivisions with zero extra shift."""
    spacings(vectors, counts)
    kind = 'Gamma' if gamma else 'Monkhorst-Pack'
    return f'LELE uniform mesh\n0\n{kind}\n' + ' '.join(str(index(n)) for n in counts) + '\n0 0 0\n'
