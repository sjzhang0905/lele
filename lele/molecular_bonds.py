"""Molecular atom-pair populations. Absent printed entries stay absent."""
from dataclasses import dataclass
from pathlib import Path
import csv
import re

import numpy as np
from ase.units import Bohr

from .gaussian_properties import N
from .grid_memory import scalar_limit
from .output_text import check_load_cancelled, read_output_lines, progress_items

MAYER = "Mayer"
LOWDIN = "Wiberg (Löwdin)"
NAO = "Wiberg (NAO)"
MULLIKEN = "Mulliken overlap"
_PAIR = re.compile(rf"B\(\s*(\d+)\s*-\s*([a-z]+)\s*,\s*(\d+)\s*-\s*([a-z]+)\s*\)\s*:\s*({N})", re.I)
_ROW = re.compile(r"^\s*(\d+)\.?\s+([A-Za-z]{1,3})\s+(.+)$")
_HEADERS = (
    (MAYER, re.compile(r"^\s*Mayer bond orders(?: larger than|\s*\(thresh)", re.I)),
    (LOWDIN, re.compile(r"^\s*L(?:OE|Ö)WDIN BOND ORDERS\b", re.I)),
    (MULLIKEN, re.compile(r"^\s*MULLIKEN OVERLAP CHARGES\b", re.I)),
)


@dataclass
class BondOrders:
    method: str
    source: Path
    values: dict  # canonical zero-based (i,j) for i<j
    line: int = 0
    threshold: float | None = None
    index_origin: int = 1

    @property
    def label(self):
        where = f"printed · line {self.line}" if self.line else "from occupied MOs"
        return f"{self.method}  ·  {self.source.name}  ·  {where}"


def _real(text):
    x = float(text.replace("D","E").replace("d","e"))
    if not np.isfinite(x):
        raise ValueError("Non-finite atom-pair value.")
    return x


def _check_atom(symbols, i, element):
    if not 0 <= i < len(symbols) or symbols[i].casefold() != element.casefold():
        raise ValueError("Atom order in the bond-order table differs from the structure.")


def _store(entries, i, j, value):
    if i == j:
        return
    key = (min(i,j), max(i,j))
    if key in entries and abs(entries[key]-value) > 1.1e-4:
        raise ValueError("Inconsistent symmetric entries in the bond-order table.")
    entries[key] = value


def _wiberg(lines, start, symbols):
    # BNDIDX wraps a full square matrix into multiple column groups.
    cols = []
    entries = {}
    cells = 0
    for k in range(start, len(lines)):
        check_load_cancelled()
        text = lines[k].strip()
        if not text or not text.strip(" -"):
            continue
        tokens = text.split()
        if tokens[0].lower() == "atom" and all(v.isdigit() for v in tokens[1:]):
            cols = [int(v)-1 for v in tokens[1:]]
            if not cols or not (0 <= min(cols) <= max(cols) < len(symbols)):
                raise ValueError("Wiberg column outside the atom list.")
            continue
        match = _ROW.match(text)
        if not match or not cols:
            break
        i = int(match[1])-1
        _check_atom(symbols, i, match[2])
        row = match[3].split()
        if len(row) != len(cols):
            raise ValueError("Incomplete Wiberg row.")
        for j, value in zip(cols, row):
            _store(entries, i, j, _real(value))
            cells += 1
        if cells == len(symbols)**2:
            break
    if cells != len(symbols)**2 or len(entries) != len(symbols)*(len(symbols)-1)//2:
        raise ValueError("Incomplete Wiberg matrix.")
    return entries


def printed_orders(path, symbols, *, first=1, stop=None):
    """Read the selected source-line interval without merging repeated tables."""
    path = Path(path)
    lines = read_output_lines(path)
    records = []
    end = min(len(lines), stop-1) if stop else len(lines)
    lines = lines[:end] if end < len(lines) else lines
    warnings = []
    for i in range(max(first-1, 0), end):
        check_load_cancelled()
        line = lines[i]
        if not line.strip() or line.lstrip()[0].upper() not in "WML":
            continue
        try:
            if re.match(r"^\s*Wiberg bond index matrix in the NAO basis\b", line, re.I):
                values = _wiberg(lines, i+1, symbols)
                records.append(BondOrders(NAO, path, values, i+1))
                continue
            method = next((name for name, pat in _HEADERS if pat.match(line)), None)
            if method is None:
                continue
            numbers = re.findall(N, line)
            threshold = _real(numbers[-1]) if numbers else None
            values = {}
            for k in range(i+1, end):
                text = lines[k].strip()
                if not values and k <= i+3 and not text.strip(" -"):
                    continue
                if not text.startswith("B("):
                    break
                if _PAIR.sub("", text).strip():
                    raise ValueError("Incomplete atom-pair record.")
                for entry in _PAIR.finditer(text):
                    a, b = int(entry[1]), int(entry[3])
                    _check_atom(symbols, a, entry[2])
                    _check_atom(symbols, b, entry[4])
                    _store(values, a, b, _real(entry[5]))
            if values:
                records.append(BondOrders(method, path, values, i+1, threshold, 0))
        except ValueError as exc:
            warnings.append(f"Line {i+1} · {exc}")
    return records, warnings


def closed_shell(wf):
    """Validate complete, real closed-shell MO rows in the source AO order."""
    if wf is None or not wf.shells or len(wf.coefficients) != 1:
        raise ValueError("A restricted wavefunction with one complete MO block is required.")
    channel, c = next(iter(wf.coefficients.items()))
    n = sum(shell.size for shell in wf.shells)
    if (channel not in ("alpha", "restricted") or c.shape != (n,n)
            or np.iscomplexobj(c) or not np.isfinite(c).all()):
        raise ValueError("Need a complete, square real MO coefficient matrix including all virtuals.")
    occ = np.array([row[2] for row in wf.orbitals if row[0] == channel])
    if (len(wf.orbitals) != n or len(occ) != n or not np.any(occ > 1.99)
            or not np.all(np.isclose(occ, 0.) | np.isclose(occ, 2.))):
        raise ValueError("Only doubly occupied and empty orbitals are supported for reconstruction.")
    if 36*n*n > scalar_limit():
        raise ValueError("Insufficient memory to verify this many basis functions.")
    # MO rows obey C S C^T = I. Only a square nonsingular C determines S.
    # Do not guess the missing overlap subspace with a pseudo-inverse.
    try:
        inv = np.linalg.inv(c)
    except np.linalg.LinAlgError as exc:
        raise ValueError("Singular MO coefficients.") from exc
    s = inv @ inv.T
    if (not np.isfinite(s).all() or np.max(abs(s.diagonal()-1)) > 2.e-4
            or np.max(abs(c @ s @ c.T - np.eye(n))) > 2.e-5):
        raise ValueError("The supplied MOs are inconsistent with a complete normalized AO basis.")
    return c, occ, s


def reconstructed_orders(document):
    wf = document.wavefunction
    c, occ, s = closed_shell(wf)
    check_load_cancelled()
    centers = []
    for shell in wf.shells:
        indices = np.flatnonzero(np.linalg.norm(wf.positions - shell.center*Bohr, axis=1) < 2.e-5)
        if len(indices) != 1:
            raise ValueError("An AO center has no unique atom in the wavefunction.")
        centers.extend([int(indices[0])]*shell.size)
    atoms = len(wf.positions)
    if set(centers) != set(range(atoms)):
        raise ValueError("At least one atom has no corresponding basis functions.")
    if atoms*(atoms-1)//2 * 96 > scalar_limit():
        raise ValueError("Insufficient memory for all atom pairs.")
    z = np.asarray(centers)
    # Group by center without requiring adjacent shells on the same atom.
    order = np.argsort(z, kind="stable")
    starts = np.r_[0, np.cumsum(np.bincount(z))[:-1]]

    def collect(method, matrix):
        check_load_cancelled()
        blocks = np.add.reduceat(matrix[order], starts, axis=0)
        totals = np.add.reduceat(blocks[:,order], starts, axis=1)
        values = {(i,j): float(totals[i,j]) for i in range(atoms) for j in range(i+1,atoms)}
        return BondOrders(method, Path(document.path), values)

    p = (c.T * occ) @ c
    ps = p @ s
    ev, v = np.linalg.eigh(s)
    if ev[0] <= ev[-1]*1.e-10 or abs(np.trace(ps)-occ.sum()) > 1.e-4:
        raise ValueError("Ill-conditioned basis or inconsistent electron count.")
    root = (v * np.sqrt(ev)) @ v.T
    return [collect(MAYER, ps*ps.T), collect(LOWDIN, (root @ p @ root)**2),
            collect(MULLIKEN, 2*p*s)]


def companion(path, suffixes):
    path = Path(path)
    return next((path.with_suffix(s) for s in suffixes if path.with_suffix(s).is_file()), None)


def load_orbitals(path, reference):
    from .molden_input import read_molden
    from .fchk_input import read_fchk
    path = Path(path)
    doc = (read_fchk(path) if path.suffix.lower() in (".fchk", ".fch")
           else read_molden(path))
    if (reference is None or list(doc.frames[0].symbols) != list(reference.symbols)
            or not np.allclose(doc.frames[0].positions, reference.positions, atol=2.e-4, rtol=0)):
        raise ValueError("Wavefunction geometry, orientation or atom order does not match the source.")
    return doc


def export_orders(path, data, pairs, frame):
    with Path(path).open('w', encoding='utf-8-sig', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(["atom_1","element_1","atom_2","element_2","distance_A","method","value",
                         "source","source_line","source_index_1","source_index_2","printed_threshold"])
        for i,j in progress_items(pairs, "Exporting atom pairs"):
            delta = np.linalg.norm(frame.positions[i]-frame.positions[j])
            writer.writerow([i+1,frame.symbols[i],j+1,frame.symbols[j],f"{delta:.8f}",data.method,
                             f"{data.values[i,j]:.10g}",data.source.name,data.line or "reconstructed",
                             i+data.index_origin,j+data.index_origin,
                             "" if data.threshold is None else data.threshold])
