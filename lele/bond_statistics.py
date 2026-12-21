"""Element-pair distances and unique periodic bonds per reference cell."""
from itertools import product

import numpy as np

from .output_text import check_load_cancelled
from .periodic_geometry import normalized_positions, periodic_basis, periodic_bonds
from .site_occupancy import site_species


def _pairs_in_range(frame, left, right, radius):
    """Search the two selected populations, one periodic image at a time."""
    from scipy.spatial import cKDTree
    from .periodic_geometry import _reduced_cell

    cell = periodic_basis(frame)
    positions = frame.positions
    if cell is None:
        basis = np.zeros((0, 3))
        operation = np.zeros((0, 3), dtype=int)
        floors = np.zeros((len(positions), 0), dtype=int)
        ranges = []
    else:
        reduced, rotation = _reduced_cell(tuple(cell.ravel()), frame.pbc)
        active = np.asarray(frame.pbc, dtype=bool)
        basis, operation = reduced[active], rotation[active]
        dual = np.linalg.pinv(basis)
        fractional = positions @ dual
        floors = np.floor(fractional).astype(int)
        positions = positions - floors @ basis
        fractional -= floors
        # If |r_j + shift - r_i| <= R, its projection on dual_k has
        # magnitude <= R |dual_k|. This covers triclinic and partial PBC.
        reach = radius * np.linalg.norm(dual, axis=0)
        lo = np.ceil(fractional[left].min(0) - fractional[right].max(0) - reach).astype(int)
        hi = np.floor(fractional[left].max(0) - fractional[right].min(0) + reach).astype(int)
        ranges = [range(a, b + 1) for a, b in zip(lo, hi)]

    tree = cKDTree(positions[right])
    for shift in product(*ranges):
        check_load_cancelled()
        shift = np.asarray(shift, dtype=int)
        offset = shift @ basis
        for start in range(0, len(left), 128):
            check_load_cancelled()
            batch = left[start:start+128]
            neighbors = tree.query_ball_point(positions[batch] - offset, radius)
            for i, hits in zip(batch, neighbors):
                if not hits:
                    continue
                partners = right[hits]
                distances = np.linalg.norm(positions[partners] - positions[i] + offset, axis=1)
                shifts = (shift + floors[i] - floors[partners]) @ operation
                yield from zip([i]*len(hits), partners, shifts, distances)


def _chemical_bonds(frame, cutoff):
    if periodic_basis(frame) is None:
        from .core import visible_bonds
        for i, j in visible_bonds(frame, cutoff):
            yield i, j, (0, 0, 0), np.linalg.norm(frame.positions[j] - frame.positions[i])
    else:
        wrapped, floors = normalized_positions(frame)
        for i, j, shift in periodic_bonds(frame, cutoff):
            vector = wrapped[j] - wrapped[i] + np.asarray(shift) @ frame.cell
            yield i, j, np.asarray(shift) + floors[i] - floors[j], np.linalg.norm(vector)


def bond_sample(frame, first, second, low, high, *, bonded=False, cutoff=1.,
                first_atom=None, second_atom=None, selected_images=None):
    """Measure element pairs, optionally within a snapshot of picked atom images.

    A selection restricts both endpoints. A relative lattice shift is allowed
    only if those two copies were actually selected, including in bonded mode.
    An empty selection must never expand to all atoms.
    """
    if not 0 <= low <= high or not np.isfinite([low, high]).all():
        raise ValueError('Choose a nonnegative range with minimum ≤ maximum.')
    images = None
    if selected_images is not None:
        images = {}
        for atom in selected_images:
            images.setdefault(atom.index, set()).add(atom.shift)
    indices = range(len(frame.symbols)) if images is None else images
    left, right = [], []
    for i in indices:
        site = site_species(frame, i)
        if first in site and (first_atom is None or i == first_atom):
            left.append(i)
        if second in site and (second_atom is None or i == second_atom):
            right.append(i)
    left, right = np.asarray(left, dtype=int), np.asarray(right, dtype=int)
    if not len(left) or not len(right):
        return []
    left_sites, right_sites = set(left), set(right)
    tolerance = 1.e-10
    candidates = (_chemical_bonds(frame, cutoff) if bonded
                  else _pairs_in_range(frame, left, right, high + tolerance))
    rows = {}
    for i, j, shift, distance in candidates:
        if not low-tolerance <= distance <= high+tolerance:
            continue
        i, j = int(i), int(j)
        shift = tuple(map(int, shift))
        if i == j and not any(shift):
            continue
        forward = (i, j, shift)
        reverse = (j, i, tuple(-v for v in shift))
        matches = i in left_sites and j in right_sites
        reversed_matches = j in left_sites and i in right_sites
        if not matches and not reversed_matches:
            continue
        if images is not None and not any(
                (x + shift[0], y + shift[1], z + shift[2]) in images[j]
                for x, y, z in images[i]):
            continue
        if matches and reversed_matches:
            if images is None and i == j and (first_atom is not None or second_atom is not None):
                # Both neighbours touch this particular atom in the reference cell.
                rows[forward] = rows[reverse] = float(distance)
                continue
            pair = min(forward, reverse)
        else:
            pair = forward if matches else reverse
        rows[pair] = float(distance)
    return [(*pair, distance) for pair, distance in sorted(rows.items(), key=lambda item: (item[1], item[0]))]


def export_bond_csv(filename, elements, rows):
    """Write the displayed sample with the source indices and relative lattice shift."""
    import csv
    import os
    from pathlib import Path
    from tempfile import NamedTemporaryFile
    from .output_text import progress_items

    path = Path(filename)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8-sig', newline='', dir=path.parent,
                                prefix='.' + path.name + '.', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream)
            writer.writerow(('atom_1', 'element_1', 'atom_2', 'element_2',
                             'image_a', 'image_b', 'image_c', 'length_angstrom'))
            for i, j, shift, distance in progress_items(rows, 'Writing bond lengths'):
                writer.writerow((i + 1, elements[0], j + 1, elements[1], *shift, distance))
        check_load_cancelled()
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
