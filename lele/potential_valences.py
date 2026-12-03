"""Read only species and electron counts from user-selected VASP potentials."""
from dataclasses import dataclass
from pathlib import Path
import math
import re

from .output_text import check_load_cancelled, open_output_text

_ZVAL = re.compile(r'\bZVAL\s*=\s*([^\s;]+)', re.I)
_TITLE = re.compile(r'^\s*TITEL\s*=\s*\S+\s+(\S+)', re.I)
_SPECIES = re.compile(r'^\s*VRHFIN\s*=\s*([A-Z][a-z]?)\s*:')
_HEADER = re.compile(r'^\s*(?:PAW|US|NC)[\w.-]*\s+(\S+)')


def _symbol(label):
    from ase.data import atomic_numbers
    match = re.match(r'^([A-Z][a-z]?)(?:$|[_./0-9])', label)
    if match and atomic_numbers.get(match[1]):
        return match[1]
    raise ValueError(f'Cannot identify potential species {label!r}.')


def _valence(value):
    number = float(value.replace('D', 'E').replace('d', 'e'))
    if not math.isfinite(number) or not 0 < number <= 118:
        raise ValueError('ZVAL must be a positive finite electron count.')
    return number


@dataclass(frozen=True)
class Potential:
    element: str
    label: str
    zval: float


def read_potcar(path):
    """Support one dataset or a concatenated POTCAR, with or without a hash."""
    path = Path(path)
    results = []
    label = species = zval = None

    def finish():
        nonlocal label, species, zval
        if not (label or species) or zval is None:
            raise ValueError(f'Incomplete potential in {path.name}. Need the species and ZVAL.')
        element = _symbol(label or species)
        if species and element != species:
            raise ValueError(f'Inconsistent TITEL and VRHFIN in {path.name}.')
        results.append(Potential(element, label or species, zval))
        label = species = zval = None

    with open_output_text(path) as stream:
        for line_no, line in enumerate(stream, 1):
            if line_no % 256 == 0:
                check_load_cancelled()
            if line.strip().lower() == 'end of dataset':
                finish()
            elif match := _TITLE.match(line):
                if zval is not None:
                    finish()
                label = match[1]
            elif match := _SPECIES.match(line):
                if zval is not None:
                    finish()
                species = match[1]
            elif match := _ZVAL.search(line):
                if zval is not None:
                    raise ValueError(f'Duplicate ZVAL in {path.name}, line {line_no}.')
                zval = _valence(match[1])
            elif label is None and (match := _HEADER.match(line)):
                label = match[1]
    if label or species or zval is not None:
        finish()
    if not results:
        raise ValueError(f'No potential and ZVAL found in {path.name}.')
    return results


def manual_valences(text):
    """Require explicit element=value pairs. No valences are inferred."""
    entries = re.sub(r'\s*=\s*', '=', text.strip())
    potentials = []
    for item in re.split(r'[\s,;]+', entries):
        if '=' not in item:
            raise ValueError('Enter a ZVAL for each element, for example Nb=13 O=6.')
        label, value = item.split('=', 1)
        potentials.append(Potential(_symbol(label), label, _valence(value)))
    return potentials


def assign_valences(frame, potentials, *, ordered):
    """Use ordered POSCAR blocks for distinct potentials of the same element."""
    by_symbol = {}
    for potential in potentials:
        by_symbol.setdefault(potential.element, set()).add(potential.zval)
    missing = set(frame.symbols) - by_symbol.keys()
    if missing:
        raise ValueError('Missing ZVAL for ' + ', '.join(sorted(missing)) +
                         '. Choose the POTCAR used for this calculation.')
    if all(len(by_symbol[s]) == 1 for s in set(frame.symbols)):
        values = {s: next(iter(v)) for s, v in by_symbol.items()}
        return [values[s] for s in frame.symbols]
    if ordered and ('poscar_groups' in frame.info or 'poscar_block_ids' in frame.info):
        from .poscar_labels import block_ids
        ids = block_ids(frame.info, frame.symbols)
        if (set(ids) == set(range(len(potentials))) and
                all(potentials[i].element == s for i, s in zip(ids, frame.symbols))):
            return [potentials[i].zval for i in ids]
    raise ValueError('Different ZVAL values for the same element. Use one ordered POTCAR '
                     'with the original POSCAR species blocks.')
