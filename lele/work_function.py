"""Planar potentials in Å and eV. No GUI, plotting, or VTK dependencies."""
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path
import os
import re
from tempfile import NamedTemporaryFile

import numpy as np

from .field_profiles import grid_average, grid_families
from .output_text import check_load_cancelled, load_progress, open_output_text


@dataclass(frozen=True)
class PotentialSource:
    path: Path
    grids: tuple = ()
    frame: object = None
    table: tuple | None = None

    @property
    def channels(self):
        if len(self.grids) == 2:
            return ['Spin up', 'Spin down', 'Mean of both spins']
        return ['Scalar potential'] if self.grids else []

    @property
    def planes(self):
        return grid_families(self.grids[0], self.frame) if self.grids else []

    def profile(self, axis=2, channel=0):
        if self.table is not None:
            return self.table
        if channel not in range(len(self.channels)):
            raise ValueError('Select a scalar potential or spin channel.')
        # Averaging two 1D profiles avoids constructing a second 3D array.
        p = grid_average(self.grids[0 if channel == 2 else channel], axis)
        if channel == 2:
            q = grid_average(self.grids[1], axis)
            return p.distance, (p.values + q.values) * 0.5
        return p.distance, p.values

    @classmethod
    def from_document(cls, doc):
        from .core import Frame
        if doc.format_name != 'VASP LOCPOT' or doc.volume is None or not doc.volumes:
            raise ValueError('A complete LOCPOT potential is required. ' + doc.note)
        # A noncollinear LOCPOT has one scalar and three magnetic components.
        # Ignore the magnetic components and any fields attached later.
        count = 2 if doc.volumes[0].label == 'Local potential (spin up)' else 1
        fields = doc.volumes[:count]
        if len(fields) != count or any(v.unit != 'eV' for v in fields):
            raise ValueError('Expected LOCPOT channels in eV.')
        first = fields[0]
        if any(v.data.shape != first.data.shape or
               not np.allclose(v.reference_voxel_vectors, first.reference_voxel_vectors)
               for v in fields[1:]):
            raise ValueError('The spin channels have different meshes.')
        # Freeze the geometry but share large arrays. Use the original grid
        # even after the main canvas has been rotated or a different file opens.
        fields = tuple(replace(v, origin=v.reference_origin.copy(),
                               voxel_vectors=v.reference_voxel_vectors.copy()) for v in fields)
        frame = doc.frames[0]
        basis = fields[0].voxel_vectors
        cell = basis * np.asarray(first.data.shape)[:, None]
        v = doc.volume
        xyz = (frame.positions - v.origin) @ np.linalg.solve(v.voxel_vectors, v.reference_voxel_vectors)
        ref = Frame(list(frame.symbols), xyz + v.reference_origin, cell, frame.pbc)
        return cls(Path(doc.path), fields, ref)


def read_locpot(path):
    from .vasp_volume_detection import named_vasp_volume_kind
    from .volumetric_input import read_vasp_volume_document
    if named_vasp_volume_kind(path) not in (None, 'LOCPOT'):
        raise ValueError('Choose a LOCPOT file with potential values in eV.')
    return PotentialSource.from_document(read_vasp_volume_document(path, kind='LOCPOT'))


def _real(token):
    return float(token.replace('D', 'E').replace('d', 'e'))


def _samples(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.ndim != 1 or x.shape != y.shape or len(x) < 2:
        raise ValueError('At least two distance and potential pairs are required.')
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError('Distances and potentials must be finite.')
    if np.any(np.diff(x) <= 0):
        raise ValueError('Distances in Å must increase strictly. Check for duplicate rows.')
    return x, y


def read_planar_table(path):
    """Read the first two VASPKIT columns. Ignore extra columns and headers."""
    x, y = [], []
    with open_output_text(path) as stream:
        for i, line in enumerate(stream, 1):
            if i % 1024 == 0:
                check_load_cancelled()
            row = line.split(maxsplit=2)
            if not row or row[0].startswith(('#', '!')):
                continue
            try:
                distance = _real(row[0])
            except ValueError:
                continue
            try:
                potential = _real(row[1])
            except (ValueError, IndexError):
                raise ValueError(f'Invalid potential on line {i}. Expected Å and eV.') from None
            if len(x) >= 1_000_000:
                raise ValueError('Too many samples for a planar potential.')
            x.append(distance)
            y.append(potential)
    return PotentialSource(Path(path), table=_samples(x, y))


_FERMI = re.compile(r'\bE-fermi\s*:\s*(\S+)', re.I)


def read_fermi(path, frame=None, *, reference="LOCPOT"):
    """Use the last OUTCAR Fermi energy and reject conflicting slab geometry.

    A matching geometry alone cannot confirm identical run settings. Tables
    and short excerpts can lack geometry entirely.
    """
    path = Path(path)
    size = path.stat().st_size
    report = load_progress('Reading E-fermi from ' + path.name, size)
    last = counts = cell = positions = None
    species = []
    with open_output_text(path) as stream:
        def rows(n):
            xyz = np.empty((n, 3))
            for j in range(n):
                if j % 1024 == 0:
                    check_load_cancelled()
                parts = stream.readline().split()
                if len(parts) < 3:
                    raise ValueError('Incomplete geometry in OUTCAR.')
                xyz[j] = [_real(p) for p in parts[:3]]
            return xyz

        for i, line in enumerate(stream):
            if i % 4096 == 0:
                check_load_cancelled()
                report(min(size, stream.buffer.tell()))
            if 'fermi' in line.lower() and (m := _FERMI.search(line)):
                last = m[1]
            if frame is None:
                continue
            if 'ions per type' in line and '=' in line:
                counts = [int(n) for n in line.split('=')[-1].split()]
                if any(n < 0 for n in counts) or sum(counts) != len(frame.symbols):
                    raise ValueError(f'OUTCAR and {reference} have different atom counts.')
            elif 'NIONS' in line and (m := re.search(r'NIONS\s*=\s*(\d+)', line)):
                if int(m[1]) != len(frame.symbols):
                    raise ValueError(f'OUTCAR and {reference} have different atom counts.')
            elif 'VRHFIN' in line and (m := re.search(r'VRHFIN\s*=\s*([A-Z][a-z]?)', line)):
                species.append(m[1])
            elif 'direct lattice vectors' in line:
                cell = rows(3)
            elif 'POSITION' in line and 'TOTAL-FORCE' in line:
                stream.readline()  # dashed separator
                positions = rows(len(frame.symbols))
    report(size)
    if counts:
        if len(species) >= len(counts):
            symbols = [s for s, n in zip(species[-len(counts):], counts) for _ in range(n)]
            if symbols != list(frame.symbols):
                raise ValueError(f'OUTCAR and {reference} have different elements or atom order.')
        elif len(counts) == len(groups := [len(list(g)) for _, g in groupby(frame.symbols)]):
            if counts != groups:
                raise ValueError(f'OUTCAR and {reference} have different atom groups.')
    if cell is not None and not np.allclose(frame.cell, cell, rtol=1.e-6, atol=1.e-4):
        raise ValueError(f'The last OUTCAR cell does not match {reference}.')
    if positions is not None:
        delta = (positions - frame.positions) @ np.linalg.inv(frame.cell)
        delta = (delta - np.rint(delta)) @ frame.cell
        if not np.isfinite(delta).all() or np.any(np.linalg.norm(delta, axis=1) > 0.01):
            raise ValueError(f'The last OUTCAR positions do not match {reference} within 0.01 Å.')
    if last is None:
        raise ValueError('No E-fermi record in this OUTCAR.')
    try:
        value = _real(last)
    except ValueError:
        raise ValueError('Invalid final E-fermi record in OUTCAR.') from None
    if not np.isfinite(value):
        raise ValueError('The final E-fermi value is not finite.')
    return value


def _smooth(values, window):
    """Centered boxcar with edge extension and the script's odd window rule."""
    if not isinstance(window, (int, np.integer)) or window < 1:
        raise ValueError('Choose a positive integer window. Use 1 for no smoothing.')
    if window == 1 or len(values) < 3:
        return values.copy(), 1
    window += 1 - window % 2
    if window >= len(values):
        window = max(3, len(values) // 2 * 2 - 1)
    padded = np.pad(values, window // 2, mode='edge')
    if window * len(values) > 50_000_000:
        cs = np.cumsum(np.r_[0., padded])
        return (cs[window:] - cs[:-window]) / window, window
    return np.convolve(padded, np.full(window, 1. / window), 'valid'), window


def _regions(mask):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return edges.reshape(-1, 2)  # exclusive stops


@dataclass(frozen=True)
class WorkFunction:
    distance: np.ndarray
    raw: np.ndarray
    smooth: np.ndarray
    selected: np.ndarray
    method: str
    window: int
    vacuum: float
    fermi: float | None
    slope: float | None
    spread: float
    warnings: tuple[str, ...]

    @property
    def phi(self):
        return None if self.fermi is None else self.vacuum - self.fermi

    @property
    def region(self):
        if self.method == 'Top 5%':
            return 'Highest 5% of samples'
        idx = np.flatnonzero(self.selected)
        return f'{self.distance[idx[0]]:.3f}–{self.distance[idx[-1]]:.3f} Å'


def analyze(x, y, *, window=21, bounds=None, fermi=None):
    """Match plot_wf.py selection and report diagnostics on the *raw* samples."""
    x, y = _samples(x, y)
    if fermi is not None and not np.isfinite(fermi):
        raise ValueError('Enter a finite Fermi energy in eV.')
    smoothed, window = _smooth(y, window)
    warnings = []
    if bounds is not None:
        lo, hi = bounds
        if not np.isfinite(bounds).all() or hi <= lo:
            raise ValueError('The vacuum range must have increasing, finite bounds in Å.')
        mask = (x >= lo) & (x <= hi)
        if not mask.any():
            raise ValueError('No sample inside the vacuum range.')
        method = 'Manual'
    else:
        gradient = np.abs(np.gradient(smoothed, x))
        regions = _regions((smoothed >= np.percentile(smoothed, 85)) &
                           (gradient <= np.percentile(gradient, 35)))
        if len(regions):
            # Longest run, with the rightmost winning ties.
            start, stop = regions[::-1][np.argmax(np.diff(regions[::-1], axis=1))]
            mask = np.zeros(len(x), dtype=bool)
            mask[start:stop] = True
            method = 'Automatic'
        else:
            mask = smoothed >= np.percentile(smoothed, 95)
            method = 'Top 5%'
            warnings.append('No plateau found')
    vacuum = float(smoothed[mask].mean())
    xx, yy = x[mask], y[mask]
    spread = float(np.ptp(yy))
    slope = None
    if len(xx) > 1:
        dx = xx - xx.mean()
        slope = float(dx @ (yy - yy.mean()) / (dx @ dx))
    if len(xx) < 3 or xx[-1] - xx[0] < 1.:
        warnings.append('Narrow reference region')
    if spread > 0.05 or (slope is not None and abs(slope) > 0.01):
        warnings.append('Potential is not flat')
    if abs(vacuum - yy.mean()) > 0.05:
        warnings.append('Smoothing shifts the mean')
    if fermi is not None and fermi >= vacuum:
        warnings.append('Nonpositive work function')
    return WorkFunction(x, y, smoothed, mask, method, window, vacuum, fermi,
                        slope, spread, tuple(warnings))


def export_data(path, result):
    """Save a two-column table for plot_wf.py or CSV with the exact point mask."""
    path = Path(path)
    temp = None
    csv = path.suffix.lower() == '.csv'
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write('distance_A,potential_eV,smoothed_eV,vacuum_sample\n' if csv else
                    '# LELE planar average | distance (angstrom)  potential (eV)\n')
            report = load_progress('Exporting planar potential', len(result.distance))
            for i, (x, y) in enumerate(zip(result.distance, result.raw)):
                if i % 1024 == 0:
                    check_load_cancelled()
                    report(i)
                if csv:
                    f.write(f'{x:.17g},{y:.17g},{result.smooth[i]:.17g},{int(result.selected[i])}\n')
                else:
                    f.write(f'{x:.17g}   {y:.17g}\n')
        check_load_cancelled()
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
