"""Read a VASP DOSCAR/POSCAR pair without importing Qt, VTK or Matplotlib.

Keep the printed grid and spin signs. The total block and projected blocks
are independent quantities. Each projected column has exactly one owner.
"""
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

import numpy as np

from .core import Frame
from .grid_memory import scalar_limit
from .poscar_input import paired_poscar
from .output_text import load_progress, check_load_cancelled


# VASP real harmonics in *file* order. Display order is independent.
LM = ('s', 'py', 'pz', 'px', 'dxy', 'dyz', 'dz2', 'dxz', 'dx2-y2',
      'f-3', 'f-2', 'f-1', 'f0', 'f+1', 'f+2', 'f+3')
CHANNELS = {1: ('density',), 2: ('up', 'down'), 4: ('density', 'mx', 'my', 'mz')}


@dataclass(frozen=True)
class Layout:
    orbitals: tuple
    channels: tuple
    resolved: bool

    @property
    def description(self):
        kind = {1: 'Scalar', 2: 'Collinear ↑, ↓', 4: 'Noncollinear ρ, mx, my, mz'}[len(self.channels)]
        shells = ', '.join(dict.fromkeys(o[0] for o in self.orbitals))
        return f'{kind} · {shells} · ' + ('orbital components' if self.resolved else 'shell totals')


class AmbiguousLayout(ValueError):
    def __init__(self, choices):
        super().__init__('Several VASP projections fit this column count. Choose the layout used in the calculation.')
        self.choices = choices


def projection_layout(total_channels, columns, choice=None):
    # Four angular columns can mean s,p,d,f OR s,py,pz,px.
    # Scalar spdf (16 lm) and noncollinear 4×4 can also look identical.
    choices = []
    for n in ((2,) if total_channels == 2 else (1, 4)):
        if columns % n:
            continue
        width = columns // n
        if width in (4, 9, 16):
            choices.append(Layout(LM[:width], CHANNELS[n], True))
        if 1 <= width <= 4:
            choices.append(Layout(tuple('spdf'[:width]), CHANNELS[n], False))
    if choice is not None:
        if choice not in choices:
            raise ValueError('The projection layout does not match this DOSCAR.')
        return choice
    if not choices:
        raise ValueError(f'Unsupported DOSCAR projection with {columns} values per energy.')
    if len(choices) > 1:
        raise AmbiguousLayout(choices)
    return choices[0]


@dataclass(eq=False)
class DOSData:
    path: Path
    poscar: Path
    frame: Frame
    energy: np.ndarray
    fermi: float
    total: np.ndarray        # (spin channel, energy)
    layout: Layout | None
    projected: np.ndarray | None   # (atom, orbital, channel, energy)

    @property
    def channels(self):
        return self.layout.channels if self.layout else CHANNELS[len(self.total)]

    @property
    def note(self):
        if not self.layout:
            return 'Total DOS only. This file contains no per-atom projections.'
        message = self.layout.description
        if not self.layout.resolved:
            message += '. Individual px, py, pz or d components require lm output (e.g. LORBIT = 11).'
        return message


def _nonempty(stream):
    for line in stream:
        if line.strip():
            return line
    return b''


def _header(line, context):
    parts = line.replace(b'D', b'E').split()
    try:
        high, low = map(float, parts[:2])
        n, ef = int(parts[2]), float(parts[3])
        if n < 2 or not np.isfinite((low, high, ef)).all() or high <= low:
            raise ValueError
    except (ValueError, IndexError):
        raise ValueError(f'Invalid or missing DOSCAR header for {context}.') from None
    return low, high, n, ef


def _rows(stream, n, columns, context, first):
    for begin in range(0, n, 1024):
        check_load_cancelled()
        size = min(n - begin, 1024)
        lines = [first] if begin == 0 else []
        lines.extend(islice(stream, size - len(lines)))
        if len(lines) != size:
            raise ValueError(f'Truncated DOSCAR block for {context}.')
        try:
            a = np.loadtxt((v.replace(b'D', b'E') for v in lines), comments=None, ndmin=2)
        except ValueError as exc:
            raise ValueError(f'Invalid numerical data for {context}, near row {begin + 1}.') from exc
        if a.shape != (size, columns) or not np.isfinite(a).all():
            raise ValueError(f'Invalid number of columns or non-finite data for {context}.')
        yield slice(begin, begin+size), a


def read_dos_pair(doscar, poscar, *, layout=None, max_values=None):
    """Read sequentially in bounded chunks. Check counts before allocating."""
    path, poscar = Path(doscar), Path(poscar)
    size = path.stat().st_size
    budget = scalar_limit() if max_values is None else max_values
    with path.open('rb') as f:
        try:
            spheres, ions, partial = map(int, f.readline().split()[:3])
            if ions < 1 or ions != spheres or partial not in (0, 1):
                raise ValueError
        except ValueError:
            raise ValueError('Expected a standard VASP DOSCAR without empty spheres.') from None
        geometry = f.readline().split()
        for _ in range(3):
            f.readline()  # Includes a possibly empty SYSTEM name.
        low, high, n, ef = _header(f.readline(), 'total DOS')
        first = _nonempty(f)
        width = len(first.split())
        if width not in (3, 5) or n * width > size:
            raise ValueError('Invalid or truncated DOSCAR total DOS block (expected 3 or 5 columns).')
        if n * width + 16 * ions > budget:
            raise MemoryError('DOSCAR and POSCAR exceed the available memory budget.')
        frame = paired_poscar(poscar, ions, 'DOSCAR')
        # Both volume per ion and total volume occur. Some files have zeros.
        # Compare available geometry fields, but never infer atom order here.
        if geometry:
            volume = float(geometry[0].replace(b'D', b'E'))
            cell_volume = abs(np.linalg.det(frame.cell))
            if volume > 0 and not np.isclose([volume, ions*volume], cell_volume, rtol=1.e-3, atol=.01).any():
                raise ValueError('DOSCAR and POSCAR cell volumes differ. Choose the matching static structure.')
            if len(geometry) >= 4:
                lengths = np.array([float(v.replace(b'D', b'E')) for v in geometry[1:4]])
                if (np.all((lengths > 0) & (lengths < 1.e-5)) and
                        not np.allclose(lengths * 1.e10, np.linalg.norm(frame.cell, axis=1),
                                        rtol=1.e-3, atol=.001)):
                    raise ValueError('DOSCAR and POSCAR lattice lengths differ.')
        spin = (width-1) // 2
        energy = np.empty(n)
        total = np.empty((spin, n))
        report = load_progress('Reading total DOS', n)
        for sl, a in _rows(f, n, width, 'total DOS', first):
            energy[sl], total[:, sl] = a[:, 0], a[:, 1:1+spin].T
            report(sl.stop)
        if np.any(np.diff(energy) < 0) or energy[-1] <= energy[0]:
            raise ValueError('Expected an ascending DOSCAR energy grid.')
        if energy[0] < low-.002 or energy[-1] > high+.002:
            raise ValueError('Total DOS energies are outside the stated DOSCAR range.')
        result = DOSData(path, poscar, frame, energy, ef, total, None, None)
        title = _nonempty(f)
        if not title and not partial:
            return result
        report = load_progress('Reading atom-projected DOS', ions * n)
        for atom in range(ions):
            context = f'atom {atom + 1}'
            _, _, count, _ = _header(title, context)
            if count != n:
                raise ValueError(f'NEDOS differs for {context}.')
            first = _nonempty(f)
            if not atom:
                columns = len(first.split())
                plan = projection_layout(spin, columns-1, layout)
                if n * columns * ions > size:
                    raise ValueError('Truncated DOSCAR site blocks.')
                if n * ((columns-1)*ions + width) + 16 * ions > budget:
                    raise MemoryError('Projected DOS exceeds the available memory budget.')
                result.layout = plan
                shape = (len(plan.orbitals), len(plan.channels))
                result.projected = np.empty((ions, *shape, n))
            for sl, a in _rows(f, n, columns, context, first):
                if not np.allclose(a[:, 0], energy[sl], rtol=0, atol=.00051):
                    raise ValueError(f'Energy grid mismatch for {context}.')
                result.projected[atom, :, :, sl] = a[:, 1:].T.reshape(*shape, -1)
                report(atom * n + sl.stop)
            title = _nonempty(f)
        if title:
            raise ValueError('Unexpected extra data after the last atom in DOSCAR.')
        return result
