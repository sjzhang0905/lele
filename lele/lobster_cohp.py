"""Read two-centre atomic LOBSTER COHP data without importing a plotting library."""
from dataclasses import dataclass
from pathlib import Path
import math
import re

import numpy as np

from .grid_memory import scalar_limit
from .output_text import check_load_cancelled, load_progress

ZERO = (0, 0, 0)
_HEADER = re.compile(r'No\.\s*(\d+)\s*:\s*(.*?)\s*->\s*(.*?)\s*\(([-+.0-9eEdD]+)\)')
_SITE = re.compile(r'([A-Z][a-z]?)([1-9][0-9]*)(?:\[([^\[\]\s]+)\]|_([^\s]+))?')


@dataclass(frozen=True)
class Site:
    symbol: str
    index: int  # zero-based in the original structure

    def __str__(self):
        return self.symbol + str(self.index + 1)


@dataclass(frozen=True)
class Term:
    column: int
    ef: float  # signed -ICOHP(EF), from ICOHPLIST


@dataclass(frozen=True)
class Bond:
    number: int
    atoms: tuple
    distance: float
    shift: tuple  # image of the second atom relative to the first
    total: Term
    orbitals: dict  # (orbital on first atom, orbital on second atom) -> Term

    @property
    def pair(self):
        return '–'.join(map(str, self.atoms))

    @property
    def image(self):
        return '[' + ','.join(map(str, self.shift)) + ']'

    @property
    def name(self):
        return f'#{self.number}  {self.pair}' + (f' {self.image}' if any(self.shift) else '')


@dataclass(eq=False)
class CohpData:
    car: Path
    listing: Path
    energy: np.ndarray  # printed E-EF
    fermi: float        # unshifted EF, metadata only
    spins: int
    bonds: tuple
    curves: np.ndarray  # [column, point, -COHP / -ICOHP] after spin summation
    ef_difference: float | None


def _identity(number, first, second):
    sites, orbitals = [], []
    for token in (first, second):
        match = _SITE.fullmatch(token)
        if match is None:
            raise ValueError(f'Unrecognized LOBSTER atom or orbital {token!r}.')
        symbol, index, bracket, suffix = match.groups()
        sites.append(Site(symbol, int(index) - 1))
        orbitals.append(bracket or suffix)
    if int(number) < 1 or bool(orbitals[0]) != bool(orbitals[1]):
        raise ValueError(f'Invalid COHP record #{number}.')
    return int(number), tuple(sites), tuple(orbitals) if orbitals[0] else ()


def _float(token):
    value = float(token.replace('D', 'e').replace('d', 'e'))
    if not math.isfinite(value):
        raise ValueError('Non-finite LOBSTER value.')
    return value


def _lines(stream):
    for line in stream:
        check_load_cancelled()
        if line.strip():
            yield line.strip()


def _read_list(path, spins, columns):
    """Join rows by explicit identities, including old separate spin blocks."""
    rows = {}
    block = 0
    with path.open(encoding='utf-8-sig') as stream:
        lines = _lines(stream)
        header = next(lines, '').lower()
        if 'icohp' not in header or 'translation' not in header:
            raise ValueError('Choose an ICOHPLIST.lobster with lattice translations.')
        for line in lines:
            fields = line.split()
            if not fields[0].isdigit():
                if 'icohp' in line.lower() and 'translation' in line.lower() and rows:
                    block += 1
                    if block != 1 or spins != 2:
                        raise ValueError('Unexpected additional ICOHPLIST spin block.')
                elif not line.lower().startswith('for spin'):
                    raise ValueError(f'Unrecognized ICOHPLIST row {line[:90]!r}.')
                continue
            if len(fields) not in (8, 9):
                raise ValueError(f'Expected 8 or 9 fields for ICOHPLIST #{fields[0]}.')
            key = _identity(*fields[:3])
            distance = _float(fields[3])
            shift = tuple(map(int, fields[4:7]))
            if (distance <= 0 or max(map(abs, shift)) > 1_000_000
                    or key[1][0] == key[1][1] and shift == ZERO):
                raise ValueError(f'Invalid distance or translation for ICOHPLIST #{key[0]}.')
            values = tuple(_float(x) for x in fields[7:])
            if block:
                previous = rows.get(key)
                if (previous is None or previous[:2] != (distance, shift)
                        or len(previous[2]) != 1 or len(values) != 1):
                    raise ValueError(f'Inconsistent spin blocks for ICOHPLIST #{key[0]}.')
                values = previous[2] + values
            elif key in rows:
                raise ValueError(f'Duplicate ICOHPLIST record #{key[0]}.')
            rows[key] = distance, shift, values
            if len(rows) > columns:
                raise ValueError('ICOHPLIST and COHPCAR contain different records.')
    if len(rows) != columns:
        raise ValueError('ICOHPLIST and COHPCAR contain different numbers of records.')
    if any(len(values) != spins for _, _, values in rows.values()):
        raise ValueError('ICOHPLIST and COHPCAR have different spin counts.')
    return rows


def _join(lines, rows, spins, count):
    groups = {}
    printed = np.empty((spins, count))
    for column in range(count):
        match = _HEADER.fullmatch(next(lines, ''))
        if match is None:
            raise ValueError(f'Expected a two-centre COHPCAR bond header at record {column+1}.')
        key = _identity(*match.groups()[:3])
        number, atoms, orbitals = key
        length = _float(match[4])
        entry = rows.pop(key, None)
        if entry is None or length <= 0 or abs(length - entry[0]) > 6.e-5:
            raise ValueError(f'Bond #{number}, its distance or orbital labels differ between the two files.')
        _, shift, channels = entry
        ref, image, distance, terms = groups.setdefault(number, (atoms, shift, length, {}))
        if (ref, image) != (atoms, shift) or abs(distance - length) > 6.e-5:
            raise ValueError(f'Total and orbital rows disagree for bond #{number}.')
        printed[:, column] = channels
        terms[orbitals] = Term(column, -math.fsum(channels))
    bonds = []
    for number, (atoms, shift, distance, terms) in groups.items():
        total = terms.pop((), None)
        if total is None:
            raise ValueError(f'No bond total for #{number}. A complete bond total is required.')
        bonds.append(Bond(number, atoms, distance, shift, total, terms))
    return tuple(bonds), printed


def read_cohp_pair(car, listing):
    """Keep one array of signed, spin-summed curves. Never integrate a cropped grid."""
    car, listing = Path(car), Path(listing)
    with car.open(encoding='utf-8-sig') as stream:
        lines = _lines(stream)
        if 'cohp' not in next(lines, '').lower():
            raise ValueError('Choose a COHPCAR.lobster file with atomic COHP data.')
        fields = next(lines, '').split()
        if len(fields) != 6:
            raise ValueError('Invalid COHPCAR parameters.')
        count, spins, points = map(int, fields[:3])
        _, _, fermi = map(_float, fields[3:])
        if count < 2 or spins not in (1, 2) or points < 2:
            raise ValueError('COHPCAR needs bonds, one or two spins and at least two energy points.')
        width = 1 + 2 * count * spins
        if (points * (1 + 2 * (count - 1)) + 192 * count > scalar_limit()
                or width * points > car.stat().st_size):
            raise ValueError('COHPCAR dimensions exceed the memory budget or the available file data.')
        if next(lines, '').lower() != 'average':
            raise ValueError('Expected the Average channel before the individual bonds.')
        report = load_progress('Matching LOBSTER bond and orbital records', 2)
        rows = _read_list(listing, spins, count - 1)
        report(1)
        bonds, printed = _join(lines, rows, spins, count - 1)
        report(2)
        energy = np.empty(points)
        values = np.empty((points, count - 1, 2))
        report = load_progress('Reading COHP and ICOHP', points)
        difference = None
        for i in range(points):
            line = next(lines, '')
            # Strict token checking also on NumPy versions that accept a partial row.
            data = np.asarray(line.replace('D', 'e').replace('d', 'e').split(), dtype=float)
            if len(data) != width or not np.isfinite(data).all():
                raise ValueError(f'Invalid COHPCAR row at energy point {i+1}.')
            energy[i] = data[0]
            # The first pair of columns *within each spin* is LOBSTER's Average.
            block = data[1:].reshape(spins, count, 2)[:, 1:, :]
            with np.errstate(over='raise'):
                values[i] = -block.sum(axis=0)
            if energy[i] == 0:
                difference = float(np.max(np.abs(block[:, :, 1] - printed)))
            report(i + 1)
        if next(lines, '') or not np.all(np.diff(energy) > 0):
            raise ValueError('Extra COHPCAR rows or a non-increasing energy grid.')
    return CohpData(car, listing, energy, fermi, spins, bonds, values.swapaxes(0, 1), difference)
