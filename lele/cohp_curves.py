"""Bond totals and orbital selections on the original LOBSTER energy grid."""
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import tempfile

import numpy as np

from .output_text import load_progress


def orbital_text(pair):
    return ' – '.join(part.replace('_', '').replace('^2', '²') for part in pair)


def shared_pairs(bonds):
    if not bonds:
        return ()
    shared = set(bonds[0].orbitals)
    for bond in bonds[1:]:
        shared.intersection_update(bond.orbitals)
        if not shared:
            break
    return tuple(p for p in bonds[0].orbitals if p in shared)


def terms(bond, pairs):
    if pairs is None:
        return (bond.total,)
    if not pairs:
        raise ValueError('Select one or more orbital pairs.')
    try:
        return tuple(bond.orbitals[p] for p in dict.fromkeys(pairs))
    except KeyError as exc:
        raise ValueError(f'{bond.name} does not contain {orbital_text(exc.args[0])}.') from None


def projection_text(pairs):
    if pairs is None:
        return 'Bond total'
    if len(pairs) == 1:
        return orbital_text(pairs[0])
    return f'Sum of {len(pairs)} orbital pairs'


@dataclass(eq=False, frozen=True)
class Curve:
    title: str
    pairs: tuple | None
    ef: float
    values: np.ndarray


def make_curve(data, indices, pairs=None, *, mean=False):
    ids = tuple(dict.fromkeys(indices))
    if not ids or (not mean and len(ids) != 1):
        raise ValueError('Choose one bond or average a nonempty bond selection.')
    if pairs is not None:
        pairs = tuple(dict.fromkeys(pairs))
    # Accumulate in one working buffer, irrespective of the selection size.
    values = np.zeros((len(data.energy), 2))
    ef = []
    report = load_progress('Combining selected bonds', len(ids))
    for k, index in enumerate(ids):
        if not 0 <= index < len(data.bonds):
            raise ValueError('Unknown bond index.')
        parts = terms(data.bonds[index], pairs)
        for part in parts:
            values += data.curves[part.column]
        ef.append(math.fsum(t.ef for t in parts))
        report(k + 1)
    title = data.bonds[ids[0]].name if len(ids) == 1 else f'Mean of {len(ids)} bonds'
    values /= len(ids)
    return Curve(title, pairs, math.fsum(ef) / len(ids), values)


def export_csv(path, data, indices, pairs, *, mean):
    """Write raw signed values and the exact selection, without smoothing or cropping."""
    path = Path(path)
    indices = tuple(dict.fromkeys(indices))
    if not indices:
        raise ValueError('Select at least one bond.')
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        _write_csv(temp, data, indices, pairs, mean)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _write_csv(path, data, indices, pairs, mean):
    n = len(data.energy)
    groups = (indices,) if mean else ((idx,) for idx in indices)
    report = load_progress('Exporting COHP data', n if mean else n * len(indices))
    parts = 'total' if pairs is None else ' + '.join('->'.join(p) for p in pairs)
    with open(path, 'w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.writer(handle)
        writer.writerow(['series', 'bond_ids', 'orbitals', 'minus_ICOHP_at_EF_eV',
                         'E_minus_EF_eV', 'minus_COHP', 'minus_ICOHP_eV'])
        for j, ids in enumerate(groups):
            c = make_curve(data, ids, pairs, mean=mean)
            labels = ','.join(str(data.bonds[i].number) for i in ids)
            for k, (energy, (a, b)) in enumerate(zip(data.energy, c.values)):
                writer.writerow([c.title, labels, parts, f'{c.ef:.12g}', f'{energy:.12g}',
                                 f'{a:.12g}', f'{b:.12g}'])
                if k % 512 == 0 or k + 1 == n:
                    report(j*n + k + 1)
