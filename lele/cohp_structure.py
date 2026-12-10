"""Associate printed atom numbers and translations with a specific VASP frame."""
from dataclasses import dataclass

import numpy as np

from .analysis_targets import reference_mapping
from .atom_indices import source_order
from .core import Frame
from .lobster_cohp import ZERO
from .output_text import load_progress

DISTANCE_TOLERANCE = .02  # Å, to allow for rounded coordinate files
MAX_LABELS = 300


@dataclass(eq=False)
class Association:
    data: object
    reference: Frame
    frame_index: int
    label_mode: str = 'all'
    selected: tuple = (0,)
    decimals: int = 3
    font: int = 15

    def mapping(self, frame):
        return reference_mapping(self.reference, frame, periodic=True)

    def labels(self):
        if self.label_mode == 'selected':
            return self.selected
        return range(len(self.data.bonds)) if self.label_mode == 'all' else ()


def associate(data, frame, frame_index):
    order = source_order(frame)
    if sorted(order) != list(range(len(frame.symbols))):
        raise ValueError('Load the original VASP structure with its complete atom numbering.')
    rows = np.argsort(order)
    reference = Frame([frame.symbols[i] for i in rows], frame.positions[rows].copy(),
                      frame.cell.copy(), frame.pbc)
    report = load_progress('Checking COHP bonds against the VASP structure', len(data.bonds))
    for n, bond in enumerate(data.bonds):
        for a in bond.atoms:
            if a.index >= len(rows) or reference.symbols[a.index] != a.symbol:
                raise ValueError(f'{bond.name} needs {a} at atom {a.index+1} in the original structure.')
        if any(t and not periodic for t, periodic in zip(bond.shift, reference.pbc)):
            raise ValueError(f'{bond.name} translates along a nonperiodic axis.')
        i, j = (a.index for a in bond.atoms)
        delta = reference.positions[j] - reference.positions[i] + np.asarray(bond.shift) @ reference.cell
        actual = float(np.linalg.norm(delta))
        if abs(actual - bond.distance) > DISTANCE_TOLERANCE:
            raise ValueError(f'{bond.name} measures {actual:.5f} Å at translation {bond.image}. '
                             f'LOBSTER reports {bond.distance:.5f} Å.\n'
                             'Use the structure, wrapping and atom order from the same calculation.')
        report(n+1)
    mode = 'all' if len(data.bonds) <= MAX_LABELS else 'selected'
    return Association(data, reference, frame_index, mode)


def matching_bonds(link, source, selected, images=None):
    """Filter by atoms, or by the exact displacement of two picked images."""
    mapping = link.mapping(source)
    if mapping is None:
        return ()
    if images is not None:
        a, b = images
        delta = tuple(y-x for x, y in zip(a.shift, b.shift))
        edges = {(a.index, b.index, delta), (b.index, a.index, tuple(-d for d in delta))}
    matches = []
    for idx, bond in enumerate(link.data.bonds):
        i, j = (mapping[a.index] for a in bond.atoms)
        if images is not None:
            match = (i, j, bond.shift) in edges
        elif len(selected) == 1:
            match = i in selected or j in selected
        else:
            match = i in selected and j in selected
        if match:
            matches.append(idx)
    return tuple(matches)


def visible_pairs(link, source, display=None, preserve=True):
    """One representative per record. Prefer two displayed images with the exact shift."""
    from .atom_appearance import atom_is_drawn
    indices = link.labels()
    if not indices or len(indices) > MAX_LABELS:
        return
    mapping = link.mapping(source)
    if mapping is None:
        return
    targets = {mapping[a.index] for idx in indices for a in link.data.bonds[idx].atoms}
    available = {i: {ZERO} for i in targets}
    if display is not None:
        from .periodic_geometry import normalized_positions
        floors = None if preserve else normalized_positions(source)[1]
        available = {i: set() for i in targets}
        for i, tile in zip(display.source_indices, display.shifts):
            if i in available:
                available[i].add(tuple(tile if preserve else tile - floors[i]))
    for idx in indices:
        bond = link.data.bonds[idx]
        i, j = (mapping[a.index] for a in bond.atoms)
        if not atom_is_drawn(source, i) or not atom_is_drawn(source, j):
            continue
        first = available[i]
        second = {tuple(x-s for x, s in zip(t, bond.shift)) for t in available[j]}
        both = first & second
        # Do not resurrect a source site excluded by a fractional Boundary crop.
        if not first or not second:
            continue
        tile = min(both or first, key=lambda t: (sum(map(abs, t)), t))
        a = source.positions[i] + np.asarray(tile) @ source.cell
        b = source.positions[j] + (np.asarray(tile) + bond.shift) @ source.cell
        yield bond, a, b, j if tile not in second else None
