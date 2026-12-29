"""Bounded, single-block CIF fast path. All ambiguous records use the full reader."""
import re
from pathlib import Path

import numpy as np
from ase.data import atomic_numbers
from ase.geometry import cellpar_to_cell

from .core import Frame
from .output_text import check_load_cancelled

_MAX_BYTES = 512 * 1024
_MAX_SITES = 16384
_CELL = ('_cell_length_a', '_cell_length_b', '_cell_length_c',
         '_cell_angle_alpha', '_cell_angle_beta', '_cell_angle_gamma')
_XYZ = ('_atom_site_fract_x', '_atom_site_fract_y', '_atom_site_fract_z')
_NUMBERS = ('_space_group_it_number', '_space_group.it_number', '_symmetry_int_tables_number')
_NAMES = ('_space_group_name_h-m_alt', '_symmetry_space_group_name_h-m',
          '_space_group.patterson_name_h-m', '_space_group_name_h-m', '_space_group_name_hall')
_OPS = ('_symmetry_equiv_pos_as_xyz', '_space_group_symop_operation_xyz',
        '_space_group_symop.operation_xyz')
_VALUE = re.compile(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)(?:\(\d+\))?')
_SYMBOL = re.compile(r'([A-Z][a-z]?)\d*')


def _number(text):
    match = _VALUE.fullmatch(text)
    if not match:
        raise ValueError
    return float(match[1])


def _tokens(line):
    if not any(c in line for c in "'\"#\\"):
        return line.split()
    if '\\' in line:
        raise ValueError
    from shlex import split
    return split(line, comments=True)


def _block(text):
    """Accept only unambiguous one-record-per-line data, including ASE exports."""
    lines = [s for line in text.splitlines() if (s := line.strip()) and s[0] != '#']
    if not lines or not lines[0].lower().startswith('data_'):
        raise ValueError
    tags, columns = {}, {}
    i = 1
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith('_'):
            name, value = _tokens(line)
            name = name.lower()
            if name in tags or name in columns:
                raise ValueError
            tags[name] = value
            continue
        if line.lower() != 'loop_':
            raise ValueError
        names = []
        while i < len(lines) and lines[i].startswith('_'):
            name, = _tokens(lines[i].lower())
            if name in columns or name in tags:
                raise ValueError
            names.append(name)
            columns[name] = []
            i += 1
        if not names or len(names) > 64:
            raise ValueError
        while i < len(lines) and not lines[i].lower().startswith(('_', 'loop_', 'data_')):
            if i % 256 == 0:
                check_load_cancelled()
            if lines[i].startswith(';'):
                raise ValueError
            row = _tokens(lines[i])
            if len(row) != len(names) or len(columns[names[0]]) >= _MAX_SITES:
                raise ValueError
            for key, value in zip(names, row):
                columns[key].append(value)
            i += 1
        if not columns[names[0]]:
            raise ValueError
    return {**tags, **columns}


def _identity_only(data):
    for key, value in data.items():
        if key in _NUMBERS:
            if value != '1':
                return False
        elif key in _NAMES:
            if not isinstance(value, str) or ''.join(value.split()).upper() != 'P1':
                return False
        elif key in _OPS:
            operations = [value] if isinstance(value, str) else value
            if len(operations) != 1 or ''.join(operations[0].lower().split()) != 'x,y,z':
                return False
        elif key.startswith(('_space_group', '_symmetry_')) and key not in (
                '_space_group_symop_id', '_space_group_symop.id', '_symmetry_equiv_pos_site_id',
                '_symmetry_cell_setting', '_space_group_crystal_system'):
            return False
    return True


def _has_aliases(frac):
    # ASE's default 0.001 tolerance applies independently to the three
    # fractional coordinates and includes sites across the unit-cell faces.
    # Reject near coincidences too, leaving all merging to the reference reader.
    if len(frac) >= 64:
        # Eight overlapping periodic grids. Two sites within the tolerance
        # must share a bin on at least one grid (half-bin width 1/512).
        # A collision only triggers the exact test below, never a merge.
        bins = np.floor(frac * 512).astype(np.int64)
        for i in range(8):
            shift = [i & 1, (i >> 1) & 1, i >> 2]
            keys = ((bins + shift) // 2 % 256) @ [65536, 256, 1]
            if np.unique(keys).size != len(keys):
                break
        else:
            return False
    order = np.argsort(frac[:, 0])
    xyz = frac[order]
    n = len(xyz)
    extended = np.vstack((xyz, xyz + [1, 0, 0]))
    tol = .001000001
    ends = np.searchsorted(extended[:, 0], xyz[:, 0] + tol, side='right')
    for i, end in enumerate(ends):
        if i % 512 == 0:
            check_load_cancelled()
        if end > i + 1:
            delta = extended[i+1:end, 1:] - xyz[i, 1:]
            if np.any(np.all(np.abs(delta - np.rint(delta)) <= tol, axis=1)):
                return True
    return False


def simple_cif_frame(path):
    """Return an ordered, fully occupied P1 frame or None to request ASE."""
    path = Path(path)
    if path.stat().st_size > _MAX_BYTES:
        return None
    with path.open('rb') as stream:
        raw = stream.read(_MAX_BYTES + 1)
    if len(raw) > _MAX_BYTES or not raw.isascii() or b'\0' in raw:
        return None
    check_load_cancelled()
    try:
        data = _block(raw.decode('ascii'))
        if not _identity_only(data) or any(k.startswith('_atom_site_cartn_') for k in data):
            return None
        labels = data.get('_atom_site_type_symbol', data.get('_atom_site_label'))
        if not isinstance(labels, list) or not labels:
            return None
        for key in _XYZ:
            if not isinstance(data[key], list) or len(data[key]) != len(labels):
                return None
        for key in ('_atom_site_occupancy', '_atom_site_symmetry_multiplicity'):
            if key in data and (not isinstance(data[key], list) or len(data[key]) != len(labels)
                                or any(_number(s) != 1. for s in data[key])):
                return None
        symbols = []
        for label in labels:
            match = _SYMBOL.fullmatch(label)
            if not match or not atomic_numbers.get(match[1]):
                return None
            symbols.append(match[1])
        parameters = [_number(data[key]) for key in _CELL]
        if not (np.isfinite(parameters).all() and min(parameters) > 0 and max(parameters[3:]) < 180):
            return None
        cell = cellpar_to_cell(parameters)
        if not np.isfinite(cell).all() or abs(np.linalg.det(cell)) < 1.e-10:
            return None
        values = np.array([[_number(s) for s in data[key]] for key in _XYZ]).T
        if not np.isfinite(values).all():
            return None
        # Use ASE's fractional-to-Cartesian transform and wrapping convention,
        # including its floating point behaviour on skew cell faces.
        from ase import Atoms
        sites = Atoms(symbols, cell=cell, scaled_positions=values)
        frac = sites.get_scaled_positions(wrap=False) % 1.
        if _has_aliases(frac):
            return None
        info = {'unit_cell': 'conventional'}
        if '_atom_site_occupancy' in data:
            info['site_occupancies'] = [{s: 1.} for s in symbols]
            info['cif_row_order'] = list(enumerate(symbols))
        return Frame(symbols, frac @ cell, cell, (True,)*3, info=info)
    except (AssertionError, KeyError, ValueError, TypeError, OverflowError, np.linalg.LinAlgError):
        return None
