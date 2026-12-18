"""VASP line-mode paths. Distances follow the specified, unwrapped lines."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from .output_text import check_load_cancelled

K_TOL = 2.e-5  # reciprocal fractional coordinates


def point_label(text):
    text = text.strip().lstrip('!# ').split('!')[0].strip().strip('$').lstrip('\\')
    return {'GAMMA': 'Γ', 'G': 'Γ', 'SIGMA': 'Σ', 'LAMBDA': 'Λ', 'DELTA': 'Δ'}.get(text.upper(), text)


def equivalent(a, b, tol=K_TOL):
    diff = np.asarray(a) - b
    return np.max(np.abs(diff - np.rint(diff)), axis=-1) <= tol


@dataclass(eq=False)
class BandPath:
    points: np.ndarray
    x: np.ndarray
    per_segment: int
    names: tuple
    ticks: tuple
    labels: tuple
    breaks: tuple

    @property
    def starts(self):
        """Indices of permitted edges k -> k+1. Never join separate runs."""
        k = np.arange(len(self.points))
        return k[(k+1) % self.per_segment != 0]

    def label(self, k):
        j, i = divmod(k, self.per_segment)
        a, b = self.names[j]
        if i == 0:
            return a
        if i == self.per_segment-1:
            return b
        return f'k{k+1} ({a}–{b})'


def read_path(path, cell, count, poscar, *, loaded_scale=1.):
    """Generate every sample, retaining both ends and repeated k points."""
    with Path(path).open(encoding='utf-8-sig') as f:
        f.readline()
        fields = f.readline().split()
        n = int(fields[0]) if fields else 0
        if not f.readline().strip().lower().startswith('l') or not 2 <= n <= count or count % n:
            raise ValueError('Choose the matching line-mode KPOINTS with at least two samples per segment.')
        mode = f.readline().strip().lower()[:1]
        if mode not in ('r','c','k'):
            raise ValueError('Expected Reciprocal or Cartesian line-mode coordinates.')
        sites, names = [], []
        for line in f:
            check_load_cancelled()
            tokens = re.split(r'\s+', line.strip().replace('!', ' !').replace('#', ' #'), maxsplit=3)
            if not tokens[0] or tokens[0].startswith(('!', '#')):
                continue
            if len(tokens) < 3 or len(sites) >= 2*(count//n):
                raise ValueError('KPOINTS segment endpoints do not match the PROCAR point count.')
            sites.append([float(x.replace('D','e')) for x in tokens[:3]])
            names.append(point_label(tokens[3]) if len(tokens) > 3 else '')
    if len(sites)*n != 2*count:
        raise ValueError('KPOINTS segment count × samples per segment differs from PROCAR.')
    sites = np.array(sites)
    if not np.isfinite(sites).all():
        raise ValueError('Invalid KPOINTS coordinates.')
    if mode != 'r':
        scale = loaded_scale
        if poscar is not None:
            with Path(poscar).open(encoding='utf-8-sig') as f:
                f.readline()
                factors = f.readline().split('!')[0].split()
            scale = float(factors[0]) if len(factors) == 1 else None
        if scale is None or not np.isfinite(scale) or scale <= 0:
            raise ValueError('Cartesian KPOINTS requires a single positive POSCAR scale factor.')
        sites = sites @ np.asarray(cell).T / scale
    reciprocal = (2*np.pi) * np.linalg.inv(cell).T
    x, points = np.empty(count), np.empty((count,3))
    ticks, labels, breaks, pairs = [0.], [], [], []
    for j in range(count//n):
        check_load_cancelled()
        start, stop = sites[2*j:2*j+2]
        p, q = names[2*j:2*j+2]
        adjacent = j > 0 and equivalent(sites[2*j-1], start)
        if adjacent and not p:
            p = pairs[-1][-1]
        if not q and 2*j+2 < len(names) and equivalent(stop,sites[2*j+2]):
            q = names[2*j+2]
        p = p or ('Γ' if equivalent(start,0) else f'k{j*n+1}')
        q = q or ('Γ' if equivalent(stop,0) else f'k{(j+1)*n}')
        if not j:
            labels.append(p)
        else:
            if not adjacent:
                breaks.append(j*n)
            if not adjacent or labels[-1] != p:
                labels[-1] += '|' + p
        pairs.append((p, q))
        length = np.linalg.norm((stop-start) @ reciprocal)
        if not np.isfinite(length) or length < 1.e-12:
            raise ValueError(f'Invalid length for KPOINTS segment {j+1}.')
        ix = slice(j*n,(j+1)*n)
        points[ix] = np.linspace(start, stop, n)
        ticks.append(ticks[-1]+float(length))
        x[ix] = np.linspace(ticks[-2],ticks[-1],n)
        labels.append(q)
    return BandPath(points, x, n, tuple(pairs), tuple(ticks), tuple(labels), tuple(breaks))
