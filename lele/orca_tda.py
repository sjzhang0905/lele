"""Read a restricted singlet ORCA TDA vector and evaluate its real-space fields.

Only the checked little-endian layout is accepted. No inference from a sparse
printed excitation list, and no parsing of proprietary .nto orbital files.
"""
from dataclasses import dataclass
from math import prod
from pathlib import Path
from struct import unpack

import numpy as np
from ase.units import Bohr, Hartree

from .core import Volume
from .grid_memory import scalar_limit
from .molecular_bonds import closed_shell, load_orbitals
from .output_text import check_load_cancelled, load_progress


@dataclass
class TDAState:
    frame: object
    wavefunction: object
    amplitudes: np.ndarray
    first_occ: int
    first_virt: int
    paths: tuple
    number: int
    energy: float

    def nto(self):
        """Return singular weights and real particle / hole AO coefficients."""
        u, s, vt = np.linalg.svd(self.amplitudes, full_matrices=False)
        c = next(iter(self.wavefunction.coefficients.values()))
        occ = c[self.first_occ:self.first_virt]
        virt = c[self.first_virt:self.first_virt+self.amplitudes.shape[1]]
        return s*s, vt @ virt, u.T @ occ


def read_vector(path, transition, nmo, nocc, *, expected_roots=None):
    """Read only the requested root. Bounds and block size precede allocation."""
    def take(f, n):
        b = f.read(n)
        if len(b) != n:
            raise ValueError("Truncated ORCA .cis file.")
        return b

    path = Path(path)
    with path.open("rb") as f:
        count, i0, i1, a0, a1, *beta = unpack("<9i", take(f, 36))
        if expected_roots is not None and count != expected_roots:
            raise ValueError("Expected one TDA vector per printed state. Check the root count and TDDFT mode.")
        if (beta != [-1]*4 or not (0 <= i0 <= i1 == nocc-1 and nocc == a0 <= a1 < nmo)):
            raise ValueError("The .cis active space does not match a restricted Molden file.")
        root = transition.number
        size = (i1-i0+1)*(a1-a0+1)
        if not 1 <= root <= count or 36 + count*(40+8*size) != path.stat().st_size:
            raise ValueError("Unsupported .cis layout, root number or file size.")
        if size*8 > scalar_limit():
            raise ValueError("Insufficient memory for this excitation vector.")
        f.seek(36 + (root-1)*(40+8*size))
        n, _, mult, _, index, _, energy = unpack("<6id", take(f,32))
        take(f,8)  # reserved bytes are not always initialized
        if (n != size or mult != 1 or root != index+1
                or not transition.state.lower().startswith("singlet")):
            raise ValueError("Expected one restricted singlet TDA vector per root.")
        if not np.isfinite(energy) or not abs(energy*Hartree-transition.energy_ev) < .00055:
            raise ValueError("The selected excitation energy differs from the .cis root.")
        x = np.frombuffer(take(f,size*8), dtype="<f8").reshape(i1-i0+1, a1-a0+1)
    if not np.isfinite(x).all() or abs(np.linalg.norm(x)-1.) > 1.e-5:
        raise ValueError("Invalid TDA norm. Full TDDFT X/Y pairs cannot be read as TDA.")
    compared = 0
    for term in transition.contributions:
        i, a = term.from_orbital-i0, term.to_orbital-a0
        if (term.direction != "->" or not (0 <= i < x.shape[0] and 0 <= a < x.shape[1])
                or term.from_spin.upper() not in ("A","") or term.to_spin.upper() not in ("A","")):
            raise ValueError("Incompatible printed excitation space.")
        if term.coefficient is not None:
            if not abs(x[i,a]-term.coefficient) < 6.e-6:
                raise ValueError("A printed amplitude disagrees with the .cis root.")
            compared += 1
        elif term.printed_weight is not None:
            if not abs(x[i,a]**2 - term.printed_weight) < 6.e-6:
                raise ValueError("A printed weight disagrees with the .cis root.")
            compared += 1
    if not compared:
        raise ValueError("No matching printed amplitudes or weights to verify the selected .cis root.")
    return x, i0, a0


def load_state(document, calculation, row, molden, cis):
    spectrum = document.electronic_spectra[calculation]
    transition = spectrum.transitions[row]
    if not spectrum.label.startswith("ORCA") or spectrum.reference is None:
        raise ValueError("Choose an ORCA singlet calculation with a reference structure.")
    if document.path.is_file():
        from .output_text import read_output_lines
        lines = read_output_lines(document.path)
        # Look backwards only within the job for the selected spin manifold.
        for line in reversed(lines[:spectrum.source_line]):
            text = line.strip().lower()
            if text.startswith("tamm-dancoff approximation"):
                if text.split("...")[-1].strip() not in ("operative", "on", "true"):
                    raise ValueError("This job is not a TDA calculation. Use external density CUBEs.")
                break
            if "orca terminated normally" in text:
                break
    source = load_orbitals(molden, spectrum.reference)
    wf = source.wavefunction
    if wf.metadata.get("producer") != "orca_2mkl" or not wf.can_evaluate:
        raise ValueError("Use the unmodified orca_2mkl Molden export from this ORCA job.")
    if any(s.angular_momentum > 2 for s in wf.shells):
        raise ValueError("Automatic ORCA TDA grids currently support s, p and d shells. Link external CUBEs for higher angular momenta.")
    c, occ, _ = closed_shell(wf)
    nocc = int(np.sum(occ > 1.99))
    if not np.allclose(occ, (np.arange(len(occ)) < nocc)*2):
        raise ValueError("Molden orbitals are not in canonical occupied-then-virtual order.")
    # A different SCF solution on the same geometry must not silently pass.
    candidates = [o for o in getattr(document.calculation_results, "orbitals", ())
                  if o.source_line <= spectrum.source_line and "Restricted" in o.channels]
    if candidates:
        orbitals = candidates[-1].channels["Restricted"]
        for orbital in orbitals:
            k = orbital.number
            if (not 0 <= k < len(c) or abs(orbital.energy_ev-wf.orbitals[k][3]) > .003
                    or abs(orbital.occupation-occ[k]) > .001):
                raise ValueError("ORCA orbital energies or occupations disagree with this Molden file.")
    x, i0, a0 = read_vector(cis, transition, len(c), nocc, expected_roots=len(spectrum.transitions))
    return TDAState(source.frames[0], wf, x, i0, a0, (Path(molden), Path(cis)),
                    transition.number, transition.energy_ev)


def evaluate(state, spacing=.16, padding=3.5, pair=None):
    """All NTO weights for densities, or a selected signed NTO pair."""
    if not .04 <= spacing <= .5 or not 1 <= padding <= 15:
        raise ValueError("Choose a spacing of 0.04–0.50 Å and padding of 1–15 Å.")
    weights, electron, hole = state.nto()
    if pair is not None:
        if not 0 <= pair < len(weights) or weights[pair] < 1.e-12:
            raise ValueError("No nonzero NTO pair at this rank.")
        projection = np.stack([electron[pair], hole[pair]], axis=1)
    else:
        # For X = U s V^T, rho_e = diag(Phi_v V s² V^T Phi_v^T);
        # likewise for holes with U. Keep every pair including the weak tail.
        projection = np.hstack((electron.T*np.sqrt(weights), hole.T*np.sqrt(weights)))
    pos = state.frame.positions
    extent = np.ptp(pos, axis=0)+2*padding
    shape = tuple(int(np.ceil(v/spacing))+1 for v in extent)
    count = prod(shape)
    if count*3 > scalar_limit() or count > 12_000_000:
        raise ValueError(f"Grid of {count:,} points is too large. Increase spacing or reduce padding.")
    origin = (np.max(pos, axis=0)+np.min(pos, axis=0)-(np.array(shape)-1)*spacing)*.5
    data = np.empty((2,count),np.float32)
    block = max(64, min(12288, 3_000_000//len(projection)))
    progress = load_progress("Evaluating natural transition orbitals",count)
    for start in range(0,count,block):
        check_load_cancelled()
        stop = min(count,start+block)
        ind = np.stack(np.unravel_index(np.arange(start,stop),shape),axis=1)
        points = (origin+ind*spacing)/Bohr
        ao = np.empty((len(points),len(projection)))
        offset = 0
        for shell in state.wavefunction.shells:
            ao[:,offset:offset+shell.size] = shell.evaluate(points)
            offset += shell.size
        projected = ao @ projection
        if pair is None:
            for k, part in enumerate(np.hsplit(projected,2)):
                data[k,start:stop] = np.einsum("ij,ij->i",part,part)
        else:
            data[:,start:stop] = projected.T
        progress(stop)
    if not np.isfinite(data).all():
        raise ValueError("Non-finite orbital values.")
    unit = "e/Bohr³" if pair is None else "Bohr⁻³ᐟ²"
    meta = dict(method="ORCA restricted singlet TDA", excitation_ev=float(state.energy),
                state_number=int(state.number), nto_pair=None if pair is None else pair+1,
                weight=None if pair is None else float(weights[pair]),
                source_files=[p.name for p in state.paths])
    fields = [Volume(values.reshape(shape),origin,np.eye(3)*spacing,role,unit,
                     provenance=dict(meta, pair_role=role)) for role,values in zip(("Electron","Hole"),data)]
    return fields, weights
