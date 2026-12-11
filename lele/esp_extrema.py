"""Read ESP surface extrema supplied in X Y Z value order."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from .annotations import EspExtremum
from .output_text import check_load_cancelled


@dataclass(frozen=True)
class ExtremaInfo:
    decimals: int = 1
    value_unit: str = ''
    kinds: tuple = ()
    display_unit: str = ''


def read_extrema_points(path):
    return read_extrema_file(path)[0]


def read_extrema_file(path):
    pdb = Path(path).suffix.lower() == '.pdb'
    points, symbols = [], []
    value_unit, kinds = '', {}
    with Path(path).open(encoding='utf-8-sig') as stream:
        for line_number, line in enumerate(stream, 1):
            check_load_cancelled()
            if pdb:
                record = line[:6].strip().upper()
                if record == 'REMARK':
                    unit = re.search(r'\bunit of (?:the )?B-factor\b.*?\b(?:is|in)\s+([^\s,;]+)', line, re.I)
                    if unit:
                        value_unit = unit[1].rstrip('.')[:32]
                    for symbol, kind in re.findall(r'\b(carbon|oxygen|C|O)\s*:\s*(?:surface\s+)?(maximum|minimum)\b', line, re.I):
                        kinds[symbol[0].upper()] = kind.lower()
                if record not in ('ATOM', 'HETATM'):
                    continue
                try:
                    xyz_value = [float(line[a:b]) for a, b in ((30,38),(38,46),(46,54),(60,66))]
                    if not np.isfinite(xyz_value).all():
                        raise ValueError
                except ValueError:
                    raise ValueError(f'PDB line {line_number} needs XYZ and a finite B-factor.') from None
                points.append(xyz_value)
                symbols.append((line[76:78].strip() or line[12:16].strip()).upper())
                continue
            columns = line.partition('#')[0].replace(',', ' ').split()
            if not columns:
                continue
            if not points and len(columns) == 4 and [c.lower() for c in columns[:3]] == ['x', 'y', 'z']:
                continue
            try:
                if len(columns) != 4:
                    raise ValueError
                row = [float(c.replace('D', 'E').replace('d', 'e')) for c in columns]
                if not np.isfinite(row).all():
                    raise ValueError
            except ValueError:
                raise ValueError(f'Line {line_number}: expected four finite numbers (X Y Z value).') from None
            points.append(row)
    if pdb and not points:
        raise ValueError('No ATOM or HETATM extrema found in the PDB file.')
    if not points:
        raise ValueError('The file contains no ESP extrema. Each row needs X Y Z value.')
    info = ExtremaInfo(2, value_unit, tuple(kinds.get(s, '') for s in symbols)) if pdb else ExtremaInfo()
    return np.asarray(points), info


def make_extremum_labels(rows, unit, height, color, camera_rotation, display_rotation, info=None):
    """Lay out labels in the current camera plane, storing original-file coordinates."""
    from ase.units import Bohr
    scale = {'Å': 1., 'Bohr': Bohr}[unit]
    rotation = display_rotation @ camera_rotation
    # Clear the marker and its surface by placing the label above and right.
    offset = rotation @ [1.5 * height, 1.1 * height, .12]
    labels = []
    info = info or ExtremaInfo()
    for i, (x, y, z, value) in enumerate(rows):
        point = np.asarray([x, y, z]) * scale
        labels.append(EspExtremum('', point + offset, height=height, color=color,
                                  point=point, value=value, decimals=info.decimals,
                                  value_unit=info.value_unit, display_unit=info.display_unit, kind=info.kinds[i] if info.kinds else ''))
    return labels
