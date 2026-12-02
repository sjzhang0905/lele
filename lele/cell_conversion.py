"""Crystallographic changes of basis and commensurate orthogonal supercells.

Lattice vectors are rows. None of the conversions fits a strained orthogonal box.
"""
from dataclasses import dataclass
from itertools import permutations, product
from math import gcd

import numpy as np

from .atom_constraints import constraint_rows
from .core import Frame
from .output_text import check_load_cancelled
from .periodic_geometry import full_cell
from .supercell import MAX_SUPERCELL_ATOMS

ORTHOGONAL_ANGLE_TOL = 0.001  # degrees, allowing for printed lattice precision
MODES = ('Primitive cell', 'Conventional cell', 'Orthogonal supercell')


@dataclass
class CellConversion:
    frame: Frame
    transform: np.ndarray
    source_count: int
    mode: str


def _metric_orthogonal(cell):
    lengths = np.linalg.norm(cell, axis=1)
    unit = cell / lengths[:, None]
    return np.max(np.abs(np.triu(unit @ unit.T, 1))) <= np.sin(np.radians(ORTHOGONAL_ANGLE_TOL))


def _orient_rows(matrix, cell, periodic):
    """Keep the new a, b, c directions as close as possible to the input axes."""
    vectors = matrix @ cell
    cosines = (vectors @ cell.T) / np.outer(np.linalg.norm(vectors, axis=1), np.linalg.norm(cell, axis=1))
    free = np.flatnonzero(periodic)
    order = np.arange(3)
    order[free] = max(permutations(free), key=lambda perm: sum(abs(cosines[j, i]) for i, j in zip(free, perm)))
    matrix = matrix[order].copy()
    scores = cosines[order, np.arange(3)]
    matrix[scores < 0] *= -1
    if np.linalg.det(matrix) < 0:
        matrix[free[np.argmin(abs(scores[free]))]] *= -1
    return matrix


def orthogonal_supercell_matrix(cell, pbc=(True, True, True), max_coefficient=4):
    """Find the smallest-index orthogonal triplet within the supplied integer bound."""
    cell = np.asarray(cell, float)
    if not full_cell(cell) or not any(pbc):
        raise ValueError('An orthogonal supercell needs three independent cell vectors and a periodic direction.')
    if not isinstance(max_coefficient, (int, np.integer)) or not 1 <= max_coefficient <= 8:
        raise ValueError('Use a maximum integer coefficient from 1 to 8.')
    if _metric_orthogonal(cell):
        return np.eye(3, dtype=int)
    active = np.flatnonzero(pbc)
    vectors = []
    for coefficients in product(range(-max_coefficient, max_coefficient + 1), repeat=len(active)):
        # Multiples and opposite signs cannot improve the smallest volume.
        if next((v for v in coefficients if v), 0) <= 0 or gcd(*coefficients) != 1:
            continue
        row = np.zeros(3, dtype=int)
        row[active] = coefficients
        vectors.append(row)
    fixed = np.flatnonzero(np.logical_not(pbc))
    vectors.extend(np.eye(3, dtype=int)[fixed])
    coeff = np.asarray(vectors)
    cart = coeff @ cell
    lengths2 = np.einsum('ij,ij->i', cart, cart)
    unit = cart / np.sqrt(lengths2)[:, None]
    tolerance = np.sin(np.radians(ORTHOGONAL_ANGLE_TOL))
    neighbors = []
    for i, direction in enumerate(unit):
        if i % 64 == 0:
            check_load_cancelled()
        neighbors.append(set((i + 1 + np.flatnonzero(abs(unit[i+1:] @ direction) <= tolerance)).tolist()))
    best = None
    for i, matches in enumerate(neighbors):
        if i % 32 == 0:
            check_load_cancelled()
        for j in matches:
            common = matches & neighbors[j]
            if not common:
                continue
            cross = np.cross(coeff[i], coeff[j])
            for k in common:
                copies = abs(int(cross @ coeff[k]))
                if not copies:
                    continue
                score = (copies, lengths2[i] + lengths2[j] + lengths2[k], i, j, k)
                if best is None or score < best:
                    best = score
    if best is None:
        raise ValueError(f'No orthogonal cell found within integer coefficients ±{max_coefficient} '
                         f'and {ORTHOGONAL_ANGLE_TOL:g}° of 90°. Nonperiodic vectors are kept fixed.')
    rows = coeff[list(best[-3:])]
    # Candidates for nonperiodic directions are the original unit rows.
    matrix = np.eye(3, dtype=int)
    matrix[active] = rows[np.any(rows[:, active] != 0, axis=1)]
    return _orient_rows(matrix, cell, pbc)


def _remap_mask(mask, old_basis, new_basis):
    """Represent both the definitely free and the possibly free displacement subspaces."""
    coefficients = np.linalg.solve(old_basis.T, new_basis.T).T
    coefficients /= np.max(np.abs(coefficients), axis=1)[:, None]
    support = abs(coefficients) > 1e-8
    allowed = np.array([v is not True for v in mask])
    free = np.array([v is False for v in mask])
    possible = ~support[:, ~allowed].any(axis=1)
    certain = ~support[:, ~free].any(axis=1)
    if possible.sum() != allowed.sum() or certain.sum() != free.sum():
        return None
    return [False if f else None if p else True for f, p in zip(certain, possible)]


def _converted_constraints(source, target_cell, indices):
    flags = constraint_rows(source.info)
    if flags is None:
        return {}
    if len(flags) != len(source.symbols) or any(len(row) != 3 for row in flags):
        raise ValueError('Fixed-axis records do not match the input sites.')
    basis = source.info.get('fixed_axes_basis', 'direct' if 'vasp_fixed_axes' in source.info else 'cartesian')
    rows = [tuple(None if v is None else bool(v) for v in flags[i]) for i in indices]
    if basis == 'direct':
        for basis, axes in (('direct', target_cell), ('cartesian', np.eye(3))):
            mapping = {row: _remap_mask(row, source.cell, axes) for row in set(rows)}
            if all(mask is not None for mask in mapping.values()):
                rows = [mapping[row] for row in rows]
                break
        else:
            raise ValueError('Some fixed directions cannot be expressed along the new lattice or Cartesian axes. '
                             'Clear “Copy fixed-atom constraints” to create a geometry-only copy.')
    return dict(fixed_axes=[list(row) for row in rows], fixed_axes_basis=basis,
                fixed_axes_source=source.info.get('fixed_axes_source', 'Input structure'))


def _source_sites(cell, positions, types, tolerance):
    """Match positions modulo the unrotated input cell. Return source site indices."""
    from scipy.spatial import cKDTree
    inverse = np.linalg.inv(cell)
    fractions = np.mod(positions @ inverse, 1.) % 1.
    groups = {}
    for kind in np.unique(types):
        ids = np.flatnonzero(types == kind)
        groups[kind] = (ids, cKDTree(fractions[ids], boxsize=1.))

    def match(points, kinds):
        scaled = np.mod(points @ inverse, 1.) % 1.
        result = np.empty(len(points), dtype=int)
        for kind in np.unique(kinds):
            selected = np.flatnonzero(kinds == kind)
            ids, tree = groups[kind]
            _, nearest = tree.query(scaled[selected])
            result[selected] = ids[nearest]
        delta = scaled - fractions[result]
        if np.any(np.linalg.norm((delta - np.rint(delta)) @ cell, axis=1) > tolerance):
            raise ValueError('Could not match the converted sites to the input at this symmetry tolerance.')
        return result
    return match


def _standard_cell(frame, mode, symprec, keep_constraints):
    from .site_occupancy import site_species
    try:
        import spglib
    except (ImportError, OSError) as exc:
        raise ValueError('Primitive and conventional cell conversion requires spglib. '
                         'Install the dependencies from the updated LELE requirements.txt.') from exc
    if not all(frame.pbc):
        raise ValueError('Primitive and conventional cells require periodicity along all three lattice directions.')
    if not np.isfinite(symprec) or not 0 < symprec <= .1:
        raise ValueError('Use a symmetry tolerance above zero and at most 0.1 Å.')
    kinds = {}
    types = []
    masses = frame.info.get('qe_masses_amu')
    if masses is not None and len(masses) != len(frame.symbols):
        raise ValueError('Site masses do not match the input atom count.')
    for i in range(len(frame.symbols)):
        # An element with partial occupancy must remain distinct from its fully occupied site.
        signature = (tuple(sorted(site_species(frame, i).items())), masses[i] if masses is not None else None)
        types.append(kinds.setdefault(signature, len(kinds) + 1))
    types = np.asarray(types, dtype=int)
    scaled = np.linalg.solve(frame.cell.T, frame.positions.T).T
    spg_cell = (frame.cell, scaled, types)
    # Determine output size before asking spglib to allocate an expanded conventional cell.
    spglib_error = getattr(spglib, 'SpglibError', RuntimeError)
    try:
        dataset = spglib.get_symmetry_dataset(spg_cell, symprec=symprec)
    except spglib_error as exc:
        raise ValueError(f'Symmetry determination failed: {exc}') from exc
    if dataset is None:
        raise ValueError('Symmetry determination failed. Check for overlapping sites or adjust the tolerance.')
    count = (len(set(dataset.mapping_to_primitive)) if mode == MODES[0] else len(dataset.std_types))
    _check_size(count)
    check_load_cancelled()
    try:
        result = spglib.standardize_cell(spg_cell, to_primitive=(mode == MODES[0]),
                                        no_idealize=True, symprec=symprec)
    except spglib_error as exc:
        raise ValueError(f'Cell standardization failed: {exc}') from exc
    if result is None:
        raise ValueError('Cell standardization failed at this symmetry tolerance.')
    cell, frac, out_types = result
    _check_size(len(frac))
    positions = (frac % 1.) @ cell
    match = _source_sites(frame.cell, frame.positions, types, max(3 * symprec, 1.e-7))
    indices = match(positions, out_types)
    flags = constraint_rows(frame.info) if keep_constraints else None
    if flags is not None and len({tuple(row) for row in flags}) > 1:
        original = np.asarray(flags, dtype=object)
        for vector in cell:
            if not np.array_equal(original, original[match(frame.positions + vector, types)]):
                raise ValueError('The new translations merge sites with different fixed-atom constraints. '
                                 'Clear “Copy fixed-atom constraints” to create a geometry-only copy.')
    return cell, positions, indices


def _check_size(number):
    if not 0 < number <= MAX_SUPERCELL_ATOMS:
        raise ValueError(f'The converted structure would contain {number:,} atoms (limit {MAX_SUPERCELL_ATOMS:,}).')


def convert_cell(frame, mode, *, symprec=1e-4, max_coefficient=4, keep_constraints=True):
    """Return an independent geometry with source-site chemistry and no stale calculation results."""
    from .site_occupancy import subset_info
    if mode not in MODES:
        raise ValueError('Unknown crystal cell conversion.')
    if not frame.symbols or not full_cell(frame.cell):
        raise ValueError('This operation requires atoms and three independent lattice vectors.')
    if mode == MODES[2]:
        from ase import Atoms
        from ase.build import make_supercell
        matrix = orthogonal_supercell_matrix(frame.cell, frame.pbc, max_coefficient)
        _check_size(len(frame.symbols) * abs(round(np.linalg.det(matrix))))
        atoms = Atoms(numbers=np.ones(len(frame.symbols), dtype=int), positions=frame.positions,
                      cell=frame.cell, pbc=frame.pbc)
        atoms.new_array('source_site', np.arange(len(atoms)))
        expanded = make_supercell(atoms, matrix, wrap=False)
        expanded.set_pbc(frame.pbc)
        cell = expanded.cell.array
        positions = expanded.get_scaled_positions(wrap=True) @ cell
        indices = expanded.arrays['source_site']
    else:
        cell, positions, indices = _standard_cell(frame, mode, symprec, keep_constraints)
        matrix = np.linalg.solve(frame.cell.T, cell.T).T
    ratio = abs(np.linalg.det(cell) / np.linalg.det(frame.cell))
    if not np.isclose(len(indices), len(frame.symbols) * ratio, rtol=1.e-7):
        raise ValueError('Site count and cell volume do not preserve the input number density.')
    symbols = [frame.symbols[i] for i in indices]
    site_info = {k: frame.info[k] for k in ('site_occupancies', 'cif_row_order', 'qe_masses_amu') if k in frame.info}
    info = subset_info(site_info, indices)
    if 'poscar_groups' in frame.info or 'poscar_block_ids' in frame.info:
        from .poscar_labels import block_ids, groups_from_ids
        ids = block_ids(frame.info, frame.symbols)
        info['poscar_block_ids'] = [ids[i] for i in indices]
        info['poscar_groups'] = groups_from_ids(symbols, info['poscar_block_ids'])
    if keep_constraints:
        info.update(_converted_constraints(frame, cell, indices))
    new_frame = Frame(symbols, positions, cell, frame.pbc, info=info)
    return CellConversion(new_frame, matrix, len(frame.symbols), mode)
