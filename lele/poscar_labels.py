#!/usr/bin/env python3
"""Parse VASP POSCAR species-block boundaries without requiring ASE.

Block boundaries matter when the header intentionally repeats a symbol:
Li Li Fe / 10 5 14 -> Li1..Li10, Li1..Li5, Fe1..Fe14.
"""
from pathlib import Path


def block_ids(info,symbols):
    """Per-atom original block membership, independent of element identity."""
    stored=info.get('poscar_block_ids')
    if stored is not None:
        if len(stored)!=len(symbols):raise ValueError('POSCAR block identities do not match the atoms.')
        return list(stored)
    groups=info.get('poscar_groups',[])
    identities = []
    for i, (symbol, count) in enumerate(groups):
        count = int(count)
        stop = len(identities) + count
        if count < 0 or stop > len(symbols) or any(s != symbol for s in symbols[len(identities):stop]):
            raise ValueError('POSCAR species blocks do not match the atoms.')
        identities.extend([i] * count)
    if len(identities) != len(symbols):
        raise ValueError('POSCAR species blocks do not match the atoms.')
    return identities


def groups_from_ids(symbols,identities):
    from itertools import groupby
    return [(symbol, sum(1 for _ in rows)) for (symbol, _), rows in groupby(zip(symbols, identities))]


def read_poscar_groups(path: str | Path, symbols: list[str]):
    """Preserve POSCAR's *declared* species blocks, including duplicate labels.

    ASE returns only the expanded element list and loses boundaries such as
    ``Li Li Fe / 10 5 14``; these boundaries are needed for VESTA numbering.
    VASP 4 supplies only counts; use the elements resolved by the reader.
    """
    try:
        from .output_text import open_output_text
        with open_output_text(Path(path)) as stream:
            lines = [next(stream).split('!', 1)[0].split('#', 1)[0].split() for _ in range(7)]
        if not lines[5]:
            return None
        if lines[5][0].isdigit():
            names, raw = [], lines[5]
        else:
            names, raw = lines[5], lines[6]
        counts = [int(token) for token in raw]
        if (names and len(counts) != len(names)) or min(counts, default=-1) < 0 or sum(counts) != len(symbols):
            return None
        groups = []
        offset = 0
        for i, count in enumerate(counts):
            if count:
                element = symbols[offset]
                if any(s != element for s in symbols[offset:offset + count]):
                    return None
            elif names:
                element = names[i].split('_')[0].split('/')[0]
            else:
                # A count-only header declares no symbol for an empty block.
                continue
            groups.append((element, count))
            offset += count
        return groups
    except (OSError, ValueError, StopIteration):
        return None


def vasprun_groups(path):
    """Read VASP XML atom types once, before the trajectory data."""
    from itertools import groupby
    from xml.etree.ElementTree import iterparse, ParseError
    try:
        with Path(path).open('rb') as stream:
            for _, node in iterparse(stream, events=('end',)):
                if node.tag == 'atominfo':
                    entries = node.findall("./array[@name='atomtypes']/set/rc")
                    if entries:
                        return [(row[1].text.strip(), int(row[0].text)) for row in entries]
                    sites = node.findall("./array[@name='atoms']/set/rc")
                    return [(symbol, sum(1 for _ in rows)) for (symbol, _), rows in
                            groupby((r[0].text.strip(), int(r[1].text)) for r in sites)]
                if node.tag in ('structure', 'calculation'):
                    break
    except (OSError, ParseError, IndexError, TypeError, ValueError, AttributeError):
        pass
    return []
