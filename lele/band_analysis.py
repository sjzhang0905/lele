"""Extrema on a sampled path and site-projected PROCAR weights."""
from dataclasses import dataclass
import csv
from pathlib import Path
import tempfile

import numpy as np

from .band_path import equivalent
from .output_text import load_progress

EDGE_TOL = 1.e-6  # eV for equivalent extrema
OCC_TOL = 1.e-3   # electrons


@dataclass(frozen=True)
class Gap:
    reason: str = ''
    v: tuple | None = None  # zero-based (spin, k, band)
    c: tuple | None = None
    direct: bool = False
    vbm: float | None = None
    cbm: float | None = None

    @property
    def value(self):
        return None if self.v is None else self.cbm-self.vbm

    def label(self, path):
        if self.v is None:
            return self.reason
        kind = 'direct' if self.direct else 'indirect'
        spin = ' · opposite spins' if self.v[0] != self.c[0] else ''
        return (f'Path gap  {self.value:.4f} eV   ·   {kind}{spin}   ·   '
                f'{path.label(self.v[1])} → {path.label(self.c[1])}')


def edge_indices(points, v, c):
    """Check equivalent momenta, including all ties and repeated endpoints."""
    other = None
    checked = set()
    _, unique = np.unique(c[:,:2],axis=0,return_index=True)
    c = c[np.sort(unique)]
    for s, k, b in v:
        if (s,k) in checked:
            continue
        checked.add((s,k))
        ix = np.flatnonzero(equivalent(points[c[:,1]], points[k], tol=1.e-6))
        if len(ix):
            best = min(ix, key=lambda j: (c[j,0] != s, abs(c[j,1]-k), j))
            pair = (int(s),int(k),int(b)), tuple(c[best]), True
            if c[best,0]==s:
                return pair
            if other is None:
                other = pair
    if other is not None:
        return other
    for spin in np.intersect1d(v[:,0],c[:,0]):
        return tuple(v[v[:,0]==spin][0]), tuple(c[c[:,0]==spin][0]), False
    return tuple(v[0]), tuple(c[0]), False


def path_gap(data, spin=None):
    """Conservative filling check. Neither EF nor display limits define the edges."""
    start = 0 if spin is None else spin
    sl = slice(None) if spin is None else slice(spin, spin+1)
    e, o = data.energies[sl], data.occupations[sl]
    full = 1 if data.spinor or len(data.spins) == 2 else 2
    filled = abs(o-full) <= OCC_TOL
    vacant = abs(o) <= OCC_TOL
    if not np.all(filled | vacant):
        return Gap('Partial occupations · no unique path gap assigned')
    if not np.all(filled == filled[:, :1, :]):
        return Gap('Occupation changes along the path · no gap assigned')
    if not filled.any() or not vacant.any():
        return Gap('Both occupied and empty bands are required')
    top = float(np.max(e, where=filled, initial=-np.inf))
    bottom = float(np.min(e, where=vacant, initial=np.inf))
    if bottom-top <= EDGE_TOL:
        return Gap('Occupied and empty bands touch or overlap on this path')
    v = np.argwhere(filled & (e >= top-EDGE_TOL))
    c = np.argwhere(vacant & (e <= bottom+EDGE_TOL))
    v[:,0] += start
    c[:,0] += start
    vi, ci, direct = edge_indices(data.path.points, v, c)
    return Gap('', vi, ci, direct, top, bottom)


def reference(data, gap, mode):
    if mode == 'fermi':
        if data.fermi is None:
            raise ValueError('Supply a Fermi energy first.')
        return data.fermi, r'$E-E_{\rm F}$ (eV)'
    if mode == 'vbm':
        if gap.v is None:
            raise ValueError('No unambiguous VBM on this path.')
        return gap.vbm, r'$E-E_{\rm VBM}$ (eV)'
    if mode != 'raw':
        raise ValueError('Unknown energy reference.')
    return 0., 'Energy (eV)'


def _columns(data, orbitals):
    if orbitals is None or set(orbitals) == set(data.orbitals):
        return (-1,)  # each ion's printed total, counted exactly once
    return tuple(dict.fromkeys(data.orbitals.index(name) for name in orbitals))


def atom_shares(data, state, orbitals=None, tolerance=0.):
    """Shares within the chosen orbital subspace at a sampled eigenstate.

    Optionally combine nearly degenerate bands at the same spin and k point.
    Normalization is applied after summing their printed weights.
    """
    s, k, b = state
    energies = data.energies[s,k]
    ids = np.flatnonzero(abs(energies-energies[b]) <= tolerance) if tolerance > 0 else [b]
    cols = _columns(data, orbitals)
    weights = np.zeros(len(data.frame.symbols))
    for i in ids:
        for col in cols:
            weights += data.weights[s][k,i,:,col]
    total = weights.sum()
    return (weights/total if total else weights), tuple(ids)


def main_sites(shares, coverage=.70):
    if not 0 < coverage <= 1:
        raise ValueError('Choose a coverage between 0 and 100%.')
    order = np.argsort(-shares, kind='stable')
    order = order[shares[order] > 0]
    if not len(order):
        return ()
    end = min(np.searchsorted(shares[order].cumsum(), coverage-1.e-10), len(order)-1)
    return tuple(int(i) for i in order if shares[i] >= shares[order[end]]-1.e-9)


def band_weights(data, atoms, orbitals=None):
    """Fraction of all projected site weight. Weight zero gives no emphasis."""
    ids = tuple(sorted(set(atoms)))
    cols = _columns(data, orbitals)
    if not ids or not cols:
        return None
    output = np.zeros(data.energies.shape)
    report = load_progress('Computing selected band weights', len(data.spins)*len(data.path.x))
    for s, matrix in enumerate(data.weights):
        for k, frame in enumerate(matrix):
            total = frame[:,:,-1].sum(axis=1, dtype=float)
            acc = np.zeros(len(total))
            for col in cols:
                acc += frame[:,ids,col].sum(axis=1,dtype=float)
            np.divide(acc, total, out=output[s,k], where=total > 0)
            report(s*len(data.path.x)+k+1)
    return np.clip(output, 0., 1.)


def export_bands(path, data, zero, selected, orbitals, weights, spin=None):
    """Write full unsmoothed sampled bands atomically, including both ends of a break."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        channels = range(len(data.spins)) if spin is None else (spin,)
        ids = ' '.join(str(i+1) for i in selected)
        names = 'all' if orbitals is None else ' '.join(orbitals)
        n = len(data.path.x)
        report = load_progress('Exporting band data', len(channels)*n)
        with temp.open('w',newline='',encoding='utf-8-sig') as out:
            writer = csv.writer(out)
            writer.writerow(('spin','band','segment','k_index','kx_frac','ky_frac','kz_frac',
                'distance_inv_angstrom','energy_eV','occupation','EF_eV','zero_eV','plot_eV',
                'selected_atoms','orbitals','projected_fraction'))
            for j,s in enumerate(channels):
                for k,x in enumerate(data.path.x):
                    for b,e in enumerate(data.energies[s,k]):
                        writer.writerow((data.spins[s],b+1,k//data.path.per_segment+1,k+1,
                            *data.path.points[k],x,e,data.occupations[s,k,b],data.fermi,zero,e-zero,
                            ids,names,'' if weights is None else weights[s,k,b]))
                    report(j*n+k+1)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
