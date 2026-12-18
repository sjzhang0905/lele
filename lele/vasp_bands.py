"""Streaming VASP PROCAR reader. No ASE or plotting imports at app startup."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from .band_path import BandPath, equivalent, read_path
from .grid_memory import scalar_limit
from .output_text import check_load_cancelled, load_progress
from .poscar_input import paired_poscar

_COUNT = re.compile(r'#\s*of k-points:\s*(\d+)\s*#\s*of bands:\s*(\d+)\s*#\s*of ions:\s*(\d+)', re.I)
_K = re.compile(r'k-point\s+(\d+)\s*:\s*(.*?)\s+weight\s*=\s*(\S+)', re.I)
_BAND = re.compile(r'band\s+(\d+)\s*#\s*energy\s+(\S+)\s*#\s*occ\.?\s+(\S+)', re.I)
_NUM = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[EeDd][-+]?\d+)?')


@dataclass(eq=False)
class Bands:
    poscar: Path
    kpoints: Path
    procar: Path
    frame: object
    path: BandPath
    orbitals: tuple
    energies: np.ndarray     # [spin, k, band] raw values in eV
    occupations: np.ndarray
    weights: tuple           # per spin [k, band, atom, (orbitals..., tot)]
    spinor: bool
    fermi: float | None
    outcar: Path | None

    @property
    def spins(self):
        if len(self.weights) == 2:
            return ('↑', '↓')
        return ('Spinor',) if self.spinor else ('Scalar',)


def get_fermi(frame, value, outcar):
    if outcar is not None:
        if value is not None:
            raise ValueError('Choose either a mesh OUTCAR or a manual Fermi energy.')
        from .work_function import read_fermi
        return read_fermi(outcar, frame, reference='POSCAR')
    if value is None:
        return None
    value = float(value)
    if not np.isfinite(value):
        raise ValueError('The Fermi energy must be a finite number in eV.')
    return value


def _numbers(tokens):
    v = np.array([float(t.replace('D', 'e').replace('d','e')) for t in tokens])
    if not np.isfinite(v).all():
        raise ValueError('Non-finite PROCAR data.')
    return v


class _Reader:
    """One-line lookahead for optional spin, total and magnetization records."""
    def __init__(self, stream):
        self.rows = (s.strip() for s in stream if s.strip())
        self.current = next(self.rows, '')

    def take(self):
        previous = self.current
        self.current = next(self.rows, '')
        return previous

    def table(self, ions, width):
        # Build only one table at a time. The printed 'tot' may have different
        # rounding from the sum of the individually printed lm columns.
        matrix = np.empty((ions, width), dtype=np.float32)
        for i in range(ions):
            if i % 512 == 0:
                check_load_cancelled()
            fields = self.take().replace('D', 'E').split()
            if len(fields) != width+1 or fields[0] != str(i+1):
                raise ValueError(f'Missing or malformed PROCAR projection row for ion {i+1}.')
            matrix[i] = fields[1:]
        if self.current.startswith('tot'):
            values = _numbers(self.take().split()[1:])
            if len(values) != width:
                raise ValueError('Invalid PROCAR total row.')
        elif ions > 1:
            raise ValueError('Missing PROCAR total row.')
        if not np.isfinite(matrix).all():
            raise ValueError('Non-finite PROCAR projections.')
        return matrix

    def components(self, ions, header):
        count = 0
        while self.current.startswith('ion') or self.current[:1].isdigit():
            if self.current.startswith('ion') and self.take().split() != header:
                raise ValueError('Unsupported PROCAR phase or projection layout.')
            self.table(ions, len(header)-1)
            count += 1
            if count > 3:
                raise ValueError('Unexpected additional projection blocks.')
        if count not in (0, 3):
            raise ValueError('Expected zero or three magnetization tables after the orbital weights.')
        return count == 3


def _names(header):
    if len(header) < 3 or header[0] != 'ion' or header[-1] != 'tot':
        raise ValueError('Expected a PROCAR orbital table with a tot column. Use LORBIT = 11.')
    alias = {'x2-y2':'dx2-y2', 'dx2':'dx2-y2', 'x2y2':'dx2-y2', 'z2':'dz2'}
    names = tuple(alias.get(key, key) for key in header[1:-1])
    if len(set(names)) != len(names) or any(k[0] not in 'spdf' for k in names):
        raise ValueError('Unrecognized or duplicate PROCAR orbital columns.')
    return names


def _read_spins(reader, dims, path, budget):
    nk, nb, ions = dims
    tables = []
    energy, occupations = [], []
    header = names = spinor = None
    for s in range(2):
        if s:
            if not reader.current:
                break
            if spinor:
                raise ValueError('Unexpected records after a spinor PROCAR.')
            if reader.current.lower().startswith('spin component'):
                if reader.take().split()[-1] != '2':
                    raise ValueError('Unexpected spin component.')
            if reader.current.startswith('#'):
                match = _COUNT.fullmatch(reader.take())
                if not match or tuple(map(int, match.groups())) != dims:
                    raise ValueError('PROCAR spin dimensions disagree.')
        if reader.current.lower().startswith('spin component'):
            if reader.take().split()[-1] != str(s+1):
                raise ValueError('Unexpected PROCAR spin number.')
        en, occ = np.empty((nk,nb)), np.empty((nk,nb))
        weights = None
        report = load_progress(f'Reading PROCAR channel {s+1}', nk*nb)
        for k in range(nk):
            line = _K.fullmatch(reader.take())
            if line is None or int(line[1]) != k+1:
                raise ValueError(f'Missing or misnumbered PROCAR k point {k+1}.')
            xyz = _numbers(_NUM.findall(line[2]))
            if len(xyz) != 3 or _NUM.sub('', line[2]).strip() or not equivalent(path.points[k], xyz):
                raise ValueError(f'PROCAR k point {k+1} differs from the specified KPOINTS path.')
            for b in range(nb):
                match = _BAND.fullmatch(reader.take())
                if not match or int(match[1]) != b+1:
                    raise ValueError(f'Missing band {b+1} at k point {k+1}.')
                en[k,b], occ[k,b] = _numbers((match[2],match[3]))
                current = reader.take().split()
                if header is None:
                    names, header = _names(current), current
                elif current != header:
                    raise ValueError(f'Orbital columns changed at k point {k+1}, band {b+1}.')
                width = len(header)-1
                if weights is None:
                    if (s+1)*nk*nb*(ions*width+24) + 20*nk + 16*ions > budget:
                        raise MemoryError('PROCAR projections exceed the memory budget.')
                    weights = np.empty((nk, nb, ions, width), dtype=np.float32)
                matrix = reader.table(ions, width)
                if np.any(matrix < -1.e-5):
                    raise ValueError('Negative charge projections in PROCAR.')
                weights[k,b] = matrix
                noncollinear = reader.components(ions, header)
                if spinor is not None and noncollinear != spinor:
                    raise ValueError('Inconsistent magnetization blocks in PROCAR.')
                spinor = noncollinear
                report(k*nb+b+1)
        energy.append(en)
        occupations.append(occ)
        tables.append(weights)
    if reader.current:
        raise ValueError('Extra data after the last PROCAR spin channel.')
    return names, np.stack(energy), np.stack(occupations), tuple(tables), spinor


def loaded_structure(frame):
    """Keep a detached reference in PROCAR order, without volumes or UI state."""
    from .atom_indices import source_order
    from .core import Frame
    order = source_order(frame)
    n = len(frame.symbols)
    if (len(order) != n or any(not isinstance(i, (int, np.integer)) for i in order)
            or sorted(order) != list(range(n))):
        raise ValueError('The original PROCAR atom order is no longer available.')
    if (not all(frame.pbc) or not np.isfinite(frame.cell).all()
            or not np.isfinite(frame.positions).all() or abs(np.linalg.det(frame.cell)) < 1.e-10):
        raise ValueError('A finite three-dimensional VASP structure is required.')
    indices = np.argsort(order)
    return Frame([frame.symbols[i] for i in indices], frame.positions[indices],
                 frame.cell.copy(), tuple(frame.pbc),
                 info={'poscar_scale': frame.info.get('poscar_scale', 1.)})


def read_bands(poscar, kpoints, procar, *, fermi=None, outcar=None, max_values=None, structure=None):
    """Require the actual line-mode run rather than a grid with guessed connections."""
    poscar, kpoints, procar = map(Path, (poscar, kpoints, procar))
    budget = scalar_limit() if max_values is None else max_values
    outcar = Path(outcar) if outcar is not None else None
    with procar.open(encoding='utf-8-sig') as f:
        reader = _Reader(f)
        if not reader.take().upper().startswith('PROCAR'):
            raise ValueError('Choose a VASP PROCAR file.')
        if reader.current.lower().startswith('spin component'):
            if reader.take().split()[-1] != '1':
                raise ValueError('Missing first spin component.')
        match = _COUNT.fullmatch(reader.take())
        if not match:
            raise ValueError('Missing PROCAR point, band or ion counts.')
        nk, nb, ni = dims = tuple(map(int, match.groups()))
        if nk < 2 or min(nb,ni) < 1 or nk*nb*(ni+1) > procar.stat().st_size:
            raise ValueError('Invalid dimensions or truncated PROCAR.')
        if nk*nb*(24+ni) + 20*nk + 16*ni > budget:
            raise MemoryError('PROCAR dimensions exceed the memory budget.')
        frame = paired_poscar(poscar, ni, 'PROCAR') if structure is None else structure
        if len(frame.symbols) != ni:
            raise ValueError(f'PROCAR has {ni} ions, loaded structure has {len(frame.symbols)}.')
        path = read_path(kpoints, frame.cell, nk, poscar if structure is None else None,
                         loaded_scale=frame.info.get('poscar_scale', 1.))
        ef = get_fermi(frame, fermi, outcar)
        blocks = _read_spins(reader, dims, path, budget)
    return Bands(poscar, kpoints, procar, frame, path, *blocks, ef, outcar)
