"""Selections, physical DOS curves and display transforms, independent of any UI."""
import csv
from dataclasses import dataclass
from pathlib import Path
import re
import tempfile

import numpy as np

from .grid_memory import scalar_limit
from .output_text import load_progress
from .saved_fragments import index_summary
from .vasp_dos import DOSData


MAX_CURVES = 64
SPIN_MODES = {1: {'density': 'Density'},
              2: {'mirror': 'Mirror ↑ / ↓', 'sum': 'Sum ↑ + ↓', 'difference': 'Difference ↑ − ↓',
                  'up': '↑ only', 'down': '↓ only'},
              4: {'density': 'Density', 'mx': 'PDOS · mx', 'my': 'PDOS · my', 'mz': 'PDOS · mz'}}


# Names from the VASP Wiki "Angular functions" table. Keep the original keys
# for indexing DOSCAR and grouping shell components, including signed m labels.
F_NAMES = {
    'f-3': 'fy(3x²−y²)', 'f-2': 'fxyz', 'f-1': 'fyz²', 'f0': 'fz³',
    'f+1': 'fxz²', 'f+2': 'fz(x²−y²)', 'f+3': 'fx(x²−3y²)',
}
ORBITAL_NAMES = {'dz2': 'dz²', 'dx2-y2': 'dx²−y²', **F_NAMES}


def orbital_name(key):
    return ORBITAL_NAMES.get(key, key)


def orbital_hint(key):
    if key in F_NAMES:
        return f'{F_NAMES[key]} · {key} (m = {key[1:]})'
    return orbital_name(key)


def resolve_sites(text, symbols):
    """Union of element symbols and inclusive one-based ranges."""
    text = text.strip().replace('–', '-')
    if text.lower() in ('all', '*'):
        return tuple(range(len(symbols)))
    text = re.sub(r'(\d)\s*-\s*(?=\d)', r'\1-', text)
    sites = set()
    for token in re.split(r'[\s,;，]+', text):
        if not token:
            continue
        if re.fullmatch(r'\d+(-\d+)?', token):
            ints = list(map(int, token.split('-')))
            if not 1 <= ints[0] <= ints[-1] <= len(symbols):
                raise ValueError(f'Atom range {token} is outside 1…{len(symbols)} or reversed.')
            sites.update(range(ints[0]-1, ints[-1]))
        elif token.capitalize() in symbols:
            sites.update(i for i, s in enumerate(symbols) if s == token.capitalize())
        else:
            raise ValueError(f'Unknown element or atom range: {token}')
    if not sites:
        raise ValueError('Enter atom numbers, an element, or All.')
    return tuple(sorted(sites))


@dataclass(eq=False)
class Source:
    data: DOSData
    name: str
    shift: float = 0.
    mode: str = ''

    def __post_init__(self):
        self.mode = self.mode or next(iter(SPIN_MODES[len(self.data.channels)]))

    def offset(self, relative):
        return self.shift - (self.data.fermi if relative else 0.)


@dataclass(eq=False)
class Curve:
    source: Source
    label: str
    raw: np.ndarray
    atoms: tuple = ()
    orbitals: tuple = ()
    mean: bool = False
    visible: bool = True
    color: str = ''
    panel: int = 1

    def tracks(self):
        """Display names and y arrays. Do not mutate even a negative input."""
        mode = self.source.mode
        if len(self.raw) == 1:
            return [('density', self.raw[0])]
        if len(self.raw) == 4:
            return [(mode, self.raw[self.source.data.channels.index(mode)])]
        up, down = self.raw
        if mode == 'mirror':
            return [('up', up), ('down_mirrored', -down)]
        if mode == 'sum':
            return [('sum', up + down)]
        if mode == 'difference':
            return [('difference', up - down)]
        return [(mode, up if mode == 'up' else down)]


def total_curve(source):
    return Curve(source, 'Total DOS', source.data.total)


def _partition(rows, key):
    groups = {}
    for item in rows:
        groups.setdefault(key(item), []).append(item)
    return list(map(tuple, groups.values()))


def _orbital_label(keys, available):
    names = []
    for group in _partition(keys, lambda s: s[0]):
        shell = group[0][0]
        if set(group) == {o for o in available if o[0] == shell}:
            names.append(shell)
        else:
            names.extend(map(orbital_name, group))
    return '+'.join(names)


def _site_label(sites, symbols):
    if len(sites) == 1:
        return f'{symbols[sites[0]]} {sites[0]+1}'
    elem = symbols[sites[0]]
    if all(symbols[i] == elem for i in sites) and len(sites) == symbols.count(elem):
        return elem
    if len(sites) == len(symbols):
        return 'All sites'
    short = index_summary(sites)
    return short if len(short) <= 22 else f'{sites[0]+1}, … ({len(sites)} sites)'


def projection_curves(source, sites, keys, *, by_site='combined', by_orbital='combined',
                      mean=False, remaining=MAX_CURVES):
    data = source.data
    if data.layout is None:
        raise ValueError(data.note)
    names = data.frame.symbols
    sites, keys = tuple(sorted(set(sites))), tuple(dict.fromkeys(keys))
    if not sites or sites[0] < 0 or sites[-1] >= len(names):
        raise ValueError('Select valid POSCAR sites.')
    if not keys or any(key not in data.layout.orbitals for key in keys):
        raise ValueError('Check at least one orbital available in this DOSCAR.')
    atom_groups = _partition(sites, {'combined': lambda _: 0, 'element': names.__getitem__,
                                     'atom': lambda i: i}[by_site])
    orbital_groups = _partition(keys, {'combined': lambda _: 0, 'shell': lambda k: k[0],
                                        'component': lambda k: k}[by_orbital])
    count = len(atom_groups) * len(orbital_groups)
    if count > remaining:
        raise ValueError(f'This would add {count} curves. Combine groups or remove curves (limit {MAX_CURVES}).')
    if count * len(data.channels) * len(data.energy) > scalar_limit():
        raise MemoryError('Insufficient memory for these curves. Select fewer groups.')
    result = []
    report = load_progress('Summing projections', len(sites) * len(orbital_groups))
    done = 0
    for atoms in atom_groups:
        for orbs in orbital_groups:
            columns = [data.layout.orbitals.index(k) for k in orbs]
            out = np.zeros((len(data.channels), len(data.energy)))
            for atom in atoms:
                for col in columns:
                    out += data.projected[atom, col]
                done += 1
                report(done)
            if mean:
                out /= len(atoms)
            name = _site_label(atoms, names) + ' · ' + _orbital_label(orbs, data.layout.orbitals)
            result.append(Curve(source, name, out, atoms, orbs, mean, panel=2))
    return result


def _wide_columns(curves):
    """Keep the two collinear spin channels adjacent, regardless of display mode."""
    multiple = len({c.source for c in curves}) > 1
    used = set()
    for curve in curves:
        label = (curve.source.name + ' · ' if multiple else '') + curve.label
        if curve.mean:
            label += ' / atom'
        if len(curve.raw) == 2:
            tracks = [('up', curve.raw[0], 1), ('down', curve.raw[1], -1)]
        else:
            mode, values = curve.tracks()[0]
            tracks = [('' if mode == 'density' else mode, values, 1)]
        for mode, values, sign in tracks:
            base = label + (' ' + mode if mode else '')
            name, i = base, 1
            while name in used or name == 'E-Ef (eV)':
                i += 1
                name = f'{base} ({i})'
            used.add(name)
            yield name, curve.source, values, sign


def export_csv(path, curves, relative=True, sigma=0., sigma_unit='grid'):
    """One raw column per track. Display range, broadening and offsets are plot-only."""
    import heapq
    path = Path(path)
    columns = list(_wide_columns([c for c in curves if c.visible]))
    if not columns:
        raise ValueError('No visible curves.')
    groups = {}
    for col, (_, src, values, sign) in enumerate(columns, 1):
        groups.setdefault(src, []).append((col, values, sign))
    sources = list(groups)
    total = sum(len(s.data.energy) for s in sources)
    report = load_progress('Exporting DOS curves', total)
    def records(i, source):
        for j, energy in enumerate(source.data.energy):
            yield float(energy) - source.data.fermi, i, j
    # Merge original grids in order. Missing points stay blank, with no resampling.
    points = heapq.merge(*(records(i, s) for i, s in enumerate(sources)))
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        with temp.open('w', newline='', encoding='utf-8-sig') as stream:
            writer = csv.writer(stream)
            writer.writerow(['E-Ef (eV)', *(c[0] for c in columns)])
            row = None
            for done, (x, i, j) in enumerate(points, 1):
                # Different absolute grids can differ by a few floating-point
                # ulps after subtracting Ef. Never merge two points of one file.
                if (row is None or abs(x - row[0]) > 1.e-12
                        or row[groups[sources[i]][0][0]] != ''):
                    if row is not None:
                        writer.writerow(row)
                    row = [x] + [''] * len(columns)
                for col, values, sign in groups[sources[i]]:
                    row[col] = float(values[j]) * sign
                if done % 512 == 0:
                    report(done)
            if row is not None:
                writer.writerow(row)
        report(total)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
