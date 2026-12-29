"""Conservative readers for plain molecular Cartesian blocks only."""
import re

import numpy as np
from ase.data import atomic_numbers

from .core import Frame
from .output_text import check_load_cancelled, read_output_lines


def simple_molecule(path, kind):
    """Return None for the complete grammar, special atom labels or extra jobs."""
    lines = read_output_lines(path)
    gaussian = kind == 'gaussian_in'
    if gaussian:
        from .atom_constraints import _gaussian_geometry_start
        start = _gaussian_geometry_start(lines)
        if not start:
            return None
        charge_line = lines[start-1].replace(',', ' ').split()
        if len(charge_line) != 2:
            return None
        header = '\n'.join(lines[:start-1])
        if re.search(r'(?i)\b(?:units?|readopt(?:imize)?|rdopt|readfreeze|rdfreeze|nofreeze|'
                     r'addredundant|modredundant|qst[23]|oniom|geom|gic|gen|genecp)\b', header):
            return None
        charge, mult = charge_line
    else:
        marker = next((i for i, line in enumerate(lines) if line.lstrip().startswith('*')), None)
        if marker is None:
            return None
        match = re.fullmatch(r'\s*\*\s*xyz\s+([+-]?\d+)\s+(\d+)\s*', lines[marker], re.I)
        if not match:
            return None
        charge, mult = match.groups()
        start = marker + 1
        header = '\n'.join(lines[:marker])
        if re.search(r'(?i)bohrs|\$new_job|%coords|%casscf|%lft|frag|constraint|(?:freeze|optimize)hydrogens', header):
            return None
    positions, symbols, frozen = [], [], []
    seen = False
    for i in range(start, len(lines)):
        if i % 512 == 0:
            check_load_cancelled()
        row = lines[i].split()
        if (not row if gaussian else row == ['*']):
            if any(line.strip() for line in lines[i+1:]):
                return None
            break
        freeze = gaussian and len(row) == 5 and row[1] in ('-1', '0')
        if (not freeze and len(row) != 4) or not atomic_numbers.get(row[0]):
            return None
        symbols.append(row[0])
        positions.append(row[-3:])
        if gaussian:
            seen |= freeze
            frozen.append(freeze and row[1] == '-1')
    else:
        if not gaussian:
            return None
    if not symbols:
        return None
    try:
        xyz = np.asarray(positions, dtype=float)
    except ValueError:
        return None
    if not np.isfinite(xyz).all():
        return None
    info = dict(converter_charge=str(int(charge)), converter_mult=str(int(mult)))
    if seen:
        info.update(fixed_axes=[[flag]*3 for flag in frozen], fixed_axes_basis='cartesian',
                    fixed_axes_source='Gaussian freeze codes / atom constraints')
    return Frame(symbols, xyz, info=info)
