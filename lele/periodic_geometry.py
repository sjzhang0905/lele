#!/usr/bin/env python3
"""Periodic minimum-image geometry and finite molecular-fragment previews.

Rows of cell are a, b, c. Preview coordinates never modify the source Frame.
A periodic network with nonzero graph winding is deliberately not expanded.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from itertools import product
from functools import lru_cache
import numpy as np

from .core import Frame, SMALL_PAIR_LIMIT, canonical_pair, nearby_pairs, radius
from .pair_candidates import unique_image_neighbors


@lru_cache(maxsize=128)
def _independent_rows(cell_values, pbc):
    rows = np.asarray(cell_values).reshape(3, 3)[np.asarray(pbc, dtype=bool)]
    return bool(len(rows) and np.linalg.matrix_rank(rows) == len(rows))


def valid_periodic_cell(cell, pbc):
    """Test the numerical rank of the periodic lattice rows."""
    return _independent_rows(tuple(np.asarray(cell, dtype=float).ravel()), tuple(pbc))


def full_cell(cell):
    """Whether a cell supplies three independent vectors for 3D coordinates."""
    return valid_periodic_cell(cell, (True, True, True))


def periodic_basis(frame: Frame):
    """Return the original cell when the declared periodic subspace is valid."""
    if not any(frame.pbc):
        return None
    cell = np.asarray(frame.cell, dtype=float)
    return cell if valid_periodic_cell(cell, frame.pbc) else None


def lattice_coordinates(positions, cell, pbc):
    """Use full-cell fractions when available, otherwise projected active fractions."""
    positions = np.asarray(positions, dtype=float)
    if full_cell(cell):
        return positions @ np.linalg.inv(cell)
    coordinates = np.zeros_like(positions)
    active = np.asarray(pbc, dtype=bool)
    if active.any() and valid_periodic_cell(cell, pbc):
        rows = np.asarray(cell)[active]
        tolerance = max(rows.shape) * np.finfo(float).eps
        coordinates[..., active] = positions @ np.linalg.pinv(rows, rcond=tolerance)
    return coordinates


def translations(frame: Frame):
    dimensions = [(-1, 0, 1) if use else (0,) for use in frame.pbc]
    return [tuple(v) for v in product(*dimensions)]


@lru_cache(maxsize=64)
def _reduced_cell(cell_values, pbc):
    """Reduce the lattice with a temporary completion for missing dimensions."""
    from ase.geometry import minkowski_reduce
    cell = np.asarray(cell_values, dtype=float).reshape(3, 3)
    if not full_cell(cell):
        from ase.geometry.cell import complete_cell
        periodic = np.asarray(pbc, dtype=bool)
        working = np.zeros_like(cell)
        working[periodic] = cell[periodic]
        working = complete_cell(working)
        # ASE needs an invertible search cell. Preserve source active rows
        # exactly and use the added vectors only in nonperiodic directions.
        working[periodic] = cell[periodic]
        cell = working
    reduced, operation = minkowski_reduce(cell, pbc=pbc)
    return np.asarray(reduced), np.asarray(operation, dtype=int)


def _small_neighbors(pbc, cell, xyz, cutoff):
    """Exact directed pairs in a small cell, including translated self-images.

    For |d| < cutoff the magnitude of fractional component k is bounded by
    cutoff times the norm of inverse-cell column k. Rounding the center
    of each pair's search adds at most 1/2 to that bound. The center need
    not itself be the closest image, e.g. in a skew cell.
    """
    inv = np.linalg.inv(cell)
    bound = np.where(pbc, cutoff * np.linalg.norm(inv, axis=0), 0.)
    if np.any(bound >= 2.5):
        return None
    spread = np.floor(bound + .5 + 1.e-10).astype(int)
    if len(xyz)**2 * np.prod(2 * spread + 1) > 32768:
        return None
    offsets = np.array(list(product(*(range(-w, w+1) for w in spread))))
    delta = xyz[None, :, :] - xyz[:, None, :]
    center = -np.rint(np.where(pbc, delta @ inv, 0.)).astype(int)
    shifts = center[:, :, None, :] + offsets
    vectors = delta[:, :, None, :] + shifts @ cell
    keep = np.linalg.norm(vectors, axis=-1) < cutoff
    idx = np.arange(len(xyz))
    keep[idx, idx, len(offsets)//2] = False  # Only exclude self at zero shift.
    i, j, image = np.nonzero(keep)
    return i, j, vectors[i, j, image], shifts[i, j, image]


def periodic_neighbors(frame, cutoff, positions=None):
    """Complete cutoff search in a reduced basis, shifts in the source basis."""
    cell = periodic_basis(frame)
    if cell is None:
        pbc = (False, False, False)
        reduced = frame.cell if full_cell(frame.cell) else np.eye(3)
        operation = np.eye(3, dtype=int)
    else:
        pbc = frame.pbc
        reduced, operation = _reduced_cell(tuple(cell.ravel()), pbc)
    xyz = frame.positions if positions is None else np.asarray(positions, dtype=float)
    if len(xyz) <= SMALL_PAIR_LIMIT and cutoff > 0:
        found = _small_neighbors(pbc, reduced, xyz, cutoff)
        if found is not None:
            i, j, vectors, shifts = found
            return i, j, vectors, shifts @ operation
    found = unique_image_neighbors(pbc, reduced, xyz, cutoff)
    if found is not None:
        i, j, vectors, shifts = found
        return i, j, vectors, shifts @ operation
    from ase.neighborlist import primitive_neighbor_list
    i, j, vectors, shifts = primitive_neighbor_list('ijDS', pbc, reduced, xyz, float(cutoff))
    return i, j, vectors, shifts @ operation


def _minimum_images(delta, frame: Frame):
    """Return shortest Cartesian delta + shift @ cell and its lattice shift.

    Reduce the periodic lattice before the nearest-image search; return the
    integer translation in the original basis, including partial periodicity.
    """
    delta = np.asarray(delta, dtype=float)
    lattice = periodic_basis(frame)
    if lattice is None:
        return delta.copy(), np.zeros(delta.shape, dtype=int)
    from ase.geometry import find_mic
    reduced, operation = _reduced_cell(tuple(lattice.ravel()), frame.pbc)
    search_delta = delta
    if not all(frame.pbc):
        # Nonperiodic skew rows must not change the periodic projection or
        # hide a distant image behind a fractional-coordinate wrap.
        periodic = reduced[np.asarray(frame.pbc, dtype=bool)]
        search_delta = (delta @ np.linalg.pinv(periodic)) @ periodic
    vector, _ = find_mic(search_delta, reduced, pbc=frame.pbc)
    reduced_shift = np.rint(np.linalg.solve(reduced.T, (vector - search_delta).T).T).astype(int)
    reduced_shift[..., ~np.asarray(frame.pbc, dtype=bool)] = 0
    shift = reduced_shift @ operation
    return delta + shift @ lattice, shift


def minimum_image(delta, frame: Frame):
    vector, shift = _minimum_images(delta, frame)
    return vector, tuple(int(x) for x in shift)


@dataclass(frozen=True)
class ShortContact:
    first: int
    second: int
    distance: float
    # Translation of the second atom relative to its source coordinates.
    image_shift: tuple[int, int, int] = (0, 0, 0)


def short_contact_details(frame: Frame, threshold=0.6):
    """One shortest contact per distinct source pair, with its periodic image.

    Atom indices are canonical (first < second); image_shift translates the
    original second atom, not its wrapped representation. Display-only cell
    copies do not multiply contacts.
    """
    n = len(frame.symbols)
    if n < 2 or threshold <= 0:
        return []
    cell = periodic_basis(frame)
    if cell is None:
        pairs = nearby_pairs(frame.positions, float(threshold))
        if not len(pairs):
            return []
        d = np.linalg.norm(frame.positions[pairs[:, 0]] - frame.positions[pairs[:, 1]], axis=1)
        rows = [ShortContact(int(i), int(j), float(distance))
                for (i, j), distance in zip(pairs, d) if distance < threshold]
        return sorted(rows, key=lambda r: (r.distance, r.first, r.second))
    # For large radii, enumerating translated copies can dwarf the number of
    # distinct atom pairs, especially in very small periodic cells.
    active = cell[np.asarray(frame.pbc, dtype=bool)]
    if threshold * np.linalg.norm(np.linalg.pinv(active), axis=0).max() > 1.5:
        rows = []
        for i in range(n - 1):
            for start in range(i + 1, n, 2048):
                stop = min(start + 2048, n)
                vectors, shifts = _minimum_images(frame.positions[start:stop]-frame.positions[i], frame)
                distances = np.linalg.norm(vectors, axis=1)
                rows.extend(ShortContact(i, start+j, float(distances[j]), tuple(map(int, shifts[j])))
                            for j in np.flatnonzero(distances < threshold))
        return sorted(rows, key=lambda r: (r.distance, r.first, r.second))
    results = {}
    first, second, vectors, shifts = periodic_neighbors(frame, threshold)
    for i, j, vector, shift in zip(first, second, vectors, shifts):
        if i == j: continue
        pair = canonical_pair(i, j)
        dist = float(np.linalg.norm(vector))
        if dist < threshold and dist < results.get(pair, (float('inf'), None))[0]:
            raw_shift = shift if i < j else -shift
            results[pair] = (dist, tuple(int(x) for x in raw_shift))
    rows = [ShortContact(i, j, distance, shift) for (i, j), (distance, shift) in results.items()]
    return sorted(rows, key=lambda r: (r.distance, r.first, r.second))


def short_contacts(frame: Frame, threshold=0.6):
    """Count distinct atomic pairs shorter than threshold, including PBC images."""
    rows = short_contact_details(frame, threshold)
    if not rows: return 0, None
    first = rows[0]
    return len(rows), (first.first, first.second, first.distance)


def normalized_positions(frame: Frame):
    cell = periodic_basis(frame)
    if cell is None:
        return frame.positions.copy(), np.zeros((len(frame.symbols), 3), dtype=int)
    frac = lattice_coordinates(frame.positions, cell, frame.pbc)
    floors = np.zeros_like(frac, dtype=int)
    for axis, enabled in enumerate(frame.pbc):
        if enabled:
            floors[:, axis] = np.floor(frac[:, axis] + 1e-10).astype(int)
    return frame.positions - floors @ cell, floors


def _ordinary_edges(frame, limits, first, second, vectors, shifts):
    """Canonicalize both directed lists, including self-images and ties."""
    from .bond_filter import default_pair_mask
    keep = default_pair_mask(frame.symbols, limits, first, second, vectors)
    a, b = first[keep], second[keep]
    translations = shifts[keep]
    translations[a > b] *= -1
    edges = set()
    for i, j, sx, sy, sz in np.column_stack((np.minimum(a, b), np.maximum(a, b), translations)).tolist():
        shift = (sx, sy, sz)
        if i == j:
            if not any(shift):
                continue
            shift = max(shift, (-sx, -sy, -sz))
        edges.add((i, j, shift))
    return edges


def periodic_bonds(frame: Frame, cutoff=1.0, *, max_bonds=150000):
    """All periodic covalent edges as (i,j,shift) for normalized coordinates.

    Multiple images of the same atom pair are intentionally retained so
    infinite periodic networks can be detected by graph-winding conflicts.
    """
    xyz, _ = normalized_positions(frame)
    if not len(xyz):
        return []
    cell = periodic_basis(frame)
    if frame.periodic_bond_snapshot is not None:
        _, floors = normalized_positions(frame)
        edges = set()
        for i, j, shift in frame.periodic_bond_snapshot:
            if (i, j) in frame.bond_removed: continue
            current = np.asarray(shift) - floors[i] + floors[j]
            edges.add((i, j, tuple(int(x) for x in current)))
        captured = {(i, j) for i, j, _ in frame.periodic_bond_snapshot}
        for i, j in frame.bond_added - frame.bond_removed:
            if (i, j) not in captured:
                _, shift = minimum_image(xyz[j] - xyz[i], frame)
                edges.add((i, j, shift))
        return sorted(edges)
    from .display_reference import bond_limits
    limits = bond_limits(frame.symbols, cutoff, frame.info.get('bond_model', 'Chemcraft pair ranges'))
    from .element_rules import frame_rules, search_radius
    rules, only = frame_rules(frame)
    search_range = search_radius(rules, max(limits.values(), default=0.), only=only)
    edges = set();explicit = set()
    if search_range <= 0:
        return [(i, j, minimum_image(xyz[j]-xyz[i], frame)[1]) for i, j in sorted(frame.bond_added-frame.bond_removed)]
    first, second, vectors, shifts = periodic_neighbors(frame, search_range+1.e-8, xyz)
    if not rules and not only and not frame.bond_removed and 64 <= len(first) <= 500000:
        edges = _ordinary_edges(frame, limits, first, second, vectors, shifts)
        if len(edges) > max_bonds:
            raise ValueError('Periodic graph is too large for interactive fragment expansion')
    else:
        edges, explicit = _rule_edges(frame, limits, rules, only, first, second, vectors, shifts, max_bonds)
    # A manual link overrides the normal distance rule with the nearest image.
    from .bond_filter import prune_occluded
    edges = set(prune_occluded(xyz, edges, cell)) | explicit
    for pair in frame.bond_added:
        if pair in frame.bond_removed:
            continue
        i, j = pair
        _, shift = minimum_image(xyz[j] - xyz[i], frame)
        edges.add((i, j, shift))
    return sorted(edges)


def _rule_edges(frame, limits, rules, only, first, second, vectors, shifts, max_bonds):
    from .display_reference import pair_limit
    from .element_rules import pair_decision
    edges, explicit = set(), set()
    for i, j, vector, shift_array in zip(first, second, vectors, shifts):
        i, j = int(i), int(j)
        shift = tuple(int(x) for x in shift_array)
        if i == j and shift == (0, 0, 0):
            continue
        pair = (i, j) if i == j else canonical_pair(i, j)
        if pair in frame.bond_removed:
            continue
        d = float(np.linalg.norm(vector))
        include, matched = pair_decision(rules, frame.symbols[i], frame.symbols[j], d,
            .2 < d <= pair_limit(limits, frame.symbols[i], frame.symbols[j]), only=only)
        if not include:
            continue
        oriented_shift = tuple(int(v) for v in (shift if i <= j else tuple(-x for x in shift)))
        if i == j and oriented_shift < tuple(-v for v in oriented_shift):
            oriented_shift = tuple(-v for v in oriented_shift)
        (explicit if matched else edges).add((pair[0], pair[1], oriented_shift))
        if len(edges)+len(explicit) > max_bonds:
            raise ValueError('Periodic graph is too large for interactive fragment expansion')
    return edges, explicit


@dataclass
class FragmentPreview:
    indices: list[int]
    shifts: dict[int, tuple[int, int, int]]
    image_positions: dict[int, np.ndarray]
    extra_tiles: tuple[tuple[int, int, int], ...]
    edges: list[tuple[int, int]]
    supercell_min: tuple[int, int, int] = (0, 0, 0)
    supercell_extent: tuple[int, int, int] = (1, 1, 1)
    infinite: bool = False


def periodic_fragment(frame: Frame, selection, cutoff=1.0, max_atoms=20000, max_tiles=27):
    """Find complete periodic graph components and unwrap finite fragments.

    Returns a preview (no coordinate edits); infinite polymer/crystal networks
    raise ValueError instead of silently selecting an arbitrary finite cluster.
    """
    roots = list(dict.fromkeys(int(i) for i in selection))
    n = len(frame.symbols)
    if not roots or any(i < 0 or i >= n for i in roots):
        raise ValueError('Select valid atoms first')
    cell = periodic_basis(frame)
    if cell is None:
        from .fragment import selected_fragments
        indices = selected_fragments(frame, roots, cutoff)
        return FragmentPreview(indices, {i:(0,0,0) for i in indices},
                               {i:frame.positions[i].copy() for i in indices}, (), [])
    base, floors = normalized_positions(frame)
    graph = [[] for _ in range(n)]
    edges = periodic_bonds(frame, cutoff)
    for i, j, shift in edges:
        s = np.asarray(shift, dtype=int)
        graph[i].append((j, s))
        graph[j].append((i, -s))
    assigned = {}
    all_indices = set()
    for root in roots:
        if root in assigned:
            continue
        assigned[root] = floors[root].copy()
        todo = deque([root])
        while todo:
            i = todo.popleft()
            all_indices.add(i)
            if len(all_indices) > max_atoms:
                raise ValueError('Fragment exceeds safe interactive preview size')
            for j, shift in graph[i]:
                expected = assigned[i] + shift
                if j in assigned:
                    if not np.array_equal(expected, assigned[j]):
                        raise ValueError('Selected fragment forms an infinite periodic network; finite unwrapping is not possible')
                else:
                    assigned[j] = expected
                    todo.append(j)
    tiles = {tuple(int(x) for x in assigned[i]) for i in all_indices}
    bounds_min = tuple(min(0, *(v[k] for v in tiles)) for k in range(3))
    bounds_max = tuple(max(0, *(v[k] for v in tiles)) for k in range(3))
    extent = tuple(bounds_max[k] - bounds_min[k] + 1 for k in range(3))
    all_tiles = [tuple(int(x) for x in t) for t in product(*[
        range(bounds_min[k], bounds_max[k] + 1) for k in range(3)])]
    extra = [t for t in all_tiles if t != (0, 0, 0)]
    if len(all_tiles) > max_tiles or len(frame.symbols) * len(all_tiles) > 75000:
        raise ValueError('Fragment needs too many supercell images for interactive display')
    positions = {i:base[i] + assigned[i] @ cell for i in all_indices}
    selected_edges = [(i, j) for i, j, _ in edges if i in all_indices and j in all_indices]
    return FragmentPreview(sorted(all_indices),
                           {i:tuple(int(x) for x in assigned[i]) for i in all_indices},
                           positions, tuple(extra), selected_edges, bounds_min, extent)
