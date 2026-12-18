"""Parse and match one atom-wise analysis. Never change molecular net charge."""
from dataclasses import dataclass
import math
from pathlib import Path
import re

import numpy as np

from .output_text import check_load_cancelled, open_output_text, load_progress

BADER = 'Bader'
DDEC = 'DDEC6'
MULTIWFN = 'Multiwfn'
FORMATS = {BADER: 'Bader · ACF.dat', DDEC: 'DDEC6 · net atomic charges XYZ',
           MULTIWFN: 'Multiwfn · CHG'}
BADER_MODES = {
    'potcar': 'Net charge · VASP POTCAR (ZVAL − N)',
    'manual': 'Net charge · enter ZVAL (ZVAL − N)',
    'all': 'Net charge · all-electron density only (Z − N)',
    'population': 'Electron population N · no POTCAR',
}
TOLERANCE = .01  # Angstrom
DEFAULT_DECIMALS = 2
ROWS = 'atomic_charge_rows'
META = 'charge_assignment'


def guess_format(filename):
    name = Path(filename).name.lower()
    if name.startswith('acf') or name.endswith('.dat'):
        return BADER
    if name.endswith('.chg'):
        return MULTIWFN
    if name.endswith('.xyz'):
        return DDEC
    return None


def _number(token):
    value = float(token.replace('D', 'E').replace('d', 'e'))
    if not math.isfinite(value):
        raise ValueError('Non-finite value')
    return value


def _element(token):
    from ase.data import atomic_numbers, chemical_symbols
    if token.isdigit() and 0 < int(token) < len(chemical_symbols):
        return chemical_symbols[int(token)]
    symbol = token.capitalize()
    if not atomic_numbers.get(symbol):
        raise ValueError(f'Unknown atom symbol {token!r}')
    return symbol


@dataclass(frozen=True)
class ChargeTable:
    symbols: list | None
    coordinates: np.ndarray
    values: np.ndarray


def read_charge_table(filename, method, count):
    """Read only the leading DDEC charge table, ignoring subsequent multipoles."""
    path = Path(filename)
    if method not in FORMATS or count < 1:
        raise ValueError('Choose a charge format and a structure with atoms.')
    symbols = None if method == BADER else []
    rows = []
    header = False
    report = load_progress('Reading atomic charges', count)
    with open_output_text(path) as stream:
        lines = enumerate(stream, 1)
        if method == DDEC:
            _, line = next(lines, (1, ''))
            if not line.strip().isdigit() or int(line.strip()) != count:
                raise ValueError(f'DDEC6 atom count does not match the {count} atoms in this frame.')
            next(lines, None)  # XYZ comment, which can be empty.
        for no, line in lines:
            if no % 256 == 1:
                check_load_cancelled()
                report(len(rows))
            line = line.strip()
            if not line:
                continue
            if method == BADER:
                if re.match(r'^#?\s*X\s+Y\s+Z\s+(CHARGE|BADER)\b', line, re.I):
                    if header:
                        raise ValueError('Expected one Bader ACF table.')
                    header = True
                    continue
                if set(line) == {'-'} or line.startswith('#'):
                    continue
                if not header:
                    raise ValueError('Missing Bader ACF header (# X Y Z CHARGE).')
                if line.upper().startswith(('VACUUM ', 'NUMBER OF ELECTRONS')):
                    continue
            elif method == MULTIWFN and line.startswith(('#', '!')):
                continue
            fields = line.split()
            try:
                if len(fields) < 5 or (method != BADER and len(fields) != 5):
                    raise ValueError('Expected an atom, X Y Z and one value')
                if method == BADER:
                    if int(fields[0]) != len(rows) + 1:
                        raise ValueError('ACF atom numbers must run from 1 to N in order')
                else:
                    symbols.append(_element(fields[0]))
                row = [_number(s) for s in fields[1:5]]
                if method == BADER and row[3] < 0.:
                    raise ValueError('Expected electron counts from an electron density')
                rows.append(row)
            except ValueError as error:
                raise ValueError(f'{path.name}, line {no}. {error}.') from error
            if len(rows) > count:
                raise ValueError(f'{path.name} has more than {count} atoms.')
            if method == DDEC and len(rows) == count:
                break
    if len(rows) != count:
        raise ValueError(f'{path.name} has {len(rows)} atoms. The structure has {count}.')
    check_load_cancelled()
    report(count)
    records = np.asarray(rows)
    return ChargeTable(symbols, records[:, :3], records[:, 3])


def _check_positions(frame, table, matching):
    if matching not in ('angstrom', 'bohr', 'index'):
        raise ValueError('Choose a coordinate unit or explicit mapping by atom order.')
    if table.symbols is not None and frame.symbols != table.symbols:
        raise ValueError('Element order differs. Use the same atom order as in the calculation.')
    if matching == 'index':
        return
    from ase.units import Bohr
    delta = table.coordinates * (Bohr if matching == 'bohr' else 1.) - frame.positions
    distance = np.linalg.norm(delta, axis=1)
    wrong = np.flatnonzero(distance > TOLERANCE)
    if len(wrong) and any(frame.pbc):
        from .periodic_geometry import _minimum_images
        for offset in range(0, len(wrong), 2048):
            check_load_cancelled()
            idx = wrong[offset:offset+2048]
            delta_mic, _ = _minimum_images(delta[idx], frame)
            distance[idx] = np.linalg.norm(delta_mic, axis=1)
    i = int(np.argmax(distance))
    if not np.isfinite(distance).all() or distance[i] > TOLERANCE:
        raise ValueError(f'Atom {i+1} differs by {distance[i]:.5g} Å. Check the frame, units and atom order. '
                         'Use atom order only if you have independently verified the correspondence.')


def prepare_charges(frame, filename, method, *, bader_mode='potcar', potentials=(),
                    manual='', decimals=DEFAULT_DECIMALS, matching='angstrom'):
    """Return persistent display metadata after all checks, without mutating a frame."""
    path = Path(filename).expanduser().resolve()
    count = len(frame.symbols)
    if decimals < 0 or decimals > 10:
        raise ValueError('Use 0 through 10 decimal places.')
    table = read_charge_table(path, method, count)
    _check_positions(frame, table, matching)
    values = table.values
    meta = dict(method=method, path=str(path), quantity='net', decimals=int(decimals), matching=matching)
    if method == BADER:
        from .potential_valences import read_potcar, manual_valences, assign_valences
        if bader_mode not in BADER_MODES:
            raise ValueError('Choose the density convention for the Bader electron counts.')
        meta['bader_mode'] = bader_mode
        if bader_mode == 'population':
            meta['quantity'] = 'population'
        elif bader_mode == 'all':
            from ase.data import atomic_numbers
            charges = np.array([atomic_numbers.get(s, 0) for s in frame.symbols])
            if not charges.all():
                raise ValueError('Known elements are required to use all-electron nuclear charges.')
            values = charges - values
        else:
            if bader_mode == 'potcar':
                if not potentials:
                    raise ValueError('Choose the matching POTCAR, enter explicit ZVAL values, '
                                     'or select electron population.')
                records = [p for name in potentials for p in read_potcar(name)]
                meta['potcar_names'] = [Path(name).name for name in potentials]
            else:
                records = manual_valences(manual)
            zvals = assign_valences(frame, records, ordered=bader_mode=='potcar' and len(potentials)==1)
            values = np.asarray(zvals) - values
            present = set(frame.symbols)
            meta['valences'] = [[r.label, r.zval] for r in records if r.element in present]
    return {ROWS: [[s, float(v)] for s, v in zip(frame.symbols, values)], META: meta}


def matching_frames(document, frame_id, data, all_frames):
    """Reject an inconsistent trajectory before applying any static charge rows."""
    frames = range(len(document.frames)) if all_frames else (frame_id,)
    source = document.frames[frame_id]
    order = [row[0] for row in data[ROWS]]
    for i in frames:
        f = document.frames[i]
        if f.symbols != order or f.info.get('atom_source_order') != source.info.get('atom_source_order'):
            raise ValueError(f'Atom order differs in frame {i+1}. No charges were attached.')
    return frames


def _values(symbols, info):
    rows = info.get(ROWS, ())
    if len(rows) != len(symbols):
        return [None] * len(symbols)
    return [r[1] if r and s == r[0] else None for s, r in zip(symbols, rows)]


def charge_labels(symbols, info):
    meta = info.get(META, {})
    decimals = max(0, min(10, int(meta.get('decimals', DEFAULT_DECIMALS))))
    population = meta.get('quantity') == 'population'

    def format_value(value):
        if value is None:
            return ''
        if population:
            return f'N={value:.{decimals}f}'
        if round(value, decimals) == 0:
            return f'{0:.{decimals}f}'
        return f'{value:+.{decimals}f}'

    return [format_value(v) for v in _values(symbols, info)]


def describe_charges(symbols, info):
    meta = info[META]
    values = [v for v in _values(symbols, info) if v is not None]
    total = math.fsum(values)
    quantity = f'ΣN {total:.6f} electrons' if meta['quantity'] == 'population' else f'Σq {total:+.6f} e'
    parts = [meta['method'], Path(meta['path']).name, f'{len(values)} atoms', quantity]
    if 'bader_mode' in meta:
        parts.append(BADER_MODES[meta['bader_mode']])
    if 'valences' in meta:
        parts.append('ZVAL ' + ', '.join(f'{s}={v:g}' for s, v in meta['valences']))
    if meta['matching'] == 'index':
        parts.append('atom order only')
    if meta.get('static'):
        parts.append(f'static values from frame {meta["frame"]}')
    return ' · '.join(parts)


def charge_description(frame):
    return describe_charges(frame.symbols, frame.info)


@dataclass(frozen=True)
class SelectedCharges:
    header: str
    cells: tuple
    summary: str


def selected_charges(frame, indices):
    """Summarize unique sites with valid associated values, before rounding.

    Use only the requested indices, even on very large structures. New or
    substituted atoms may not have an assignment. They have no numeric weight.
    """
    meta = frame.info.get(META)
    if not meta:
        return None
    population = meta.get('quantity') == 'population'
    digits = min(10, max(0, int(meta.get('decimals', DEFAULT_DECIMALS))))
    rows = frame.info.get(ROWS, ())
    complete = len(rows) == len(frame.symbols)
    cells, numbers = [], []

    def formatted(value, decimals=max(6, digits)):
        if round(value, decimals) == 0:
            return f'{0:.{decimals}f}'
        return f'{value:.{decimals}f}' if population else f'{value:+.{decimals}f}'

    for atom in dict.fromkeys(indices):
        row = rows[atom] if complete else None
        if not row or row[0] != frame.symbols[atom] or row[1] is None or not math.isfinite(row[1]):
            cells.append('—')
        else:
            cells.append(formatted(row[1], digits))
            numbers.append(row[1])
    header = 'Population (electrons)' if population else 'Charge (e)'
    if not cells:
        return SelectedCharges(header, (), '')
    unit = 'electrons' if population else 'e'
    total = math.fsum(numbers)
    summary = (f'Sum {formatted(total)} {unit} · Mean {formatted(total / len(numbers))} {unit}'
               if numbers else 'Sum — · Mean —')
    if len(cells) != len(numbers):
        summary += f' · {len(numbers)}/{len(cells)} assigned'
    return SelectedCharges(header, tuple(cells), summary)
