"""ORCA multireference records. Keep energies scoped to the method and CI block."""
from dataclasses import dataclass, field
from pathlib import Path
import math
import re

import numpy as np
from ase.units import Hartree

from .calculation_results import NUMBER
from .output_text import read_output_lines, scan_lines


def real(value):
    number = float(value.replace('D', 'E').replace('d', 'e'))
    if not math.isfinite(number):
        raise ValueError('Non-finite ORCA value')
    return number


@dataclass
class Root:
    block: int
    mult: int
    root: int
    energy: float
    configurations: list = field(default_factory=list)


@dataclass
class LigandField:
    basis: list = field(default_factory=list)
    matrix: list = field(default_factory=list)
    matrix_unit: str = 'Eh'
    levels: list = field(default_factory=list)  # printed ordinal, eV, cm-1, signed coefficients
    parameters: dict = field(default_factory=dict)
    rms_ev: float | None = None
    fitted_states: list = field(default_factory=list)

    @property
    def has_d_basis(self):
        return len(self.basis) == 5 and set(self.basis) == {'dz2','dxz','dyz','dx2-y2','dxy'}

    def angular_amplitude(self, level, x, y, z):
        """ORCA real d harmonics on unit direction vectors (ORCA 6.1 manual §9.3.3.3)."""
        basis = {'dz2': (3*z*z-1)/(2*np.sqrt(3)), 'dxz': x*z, 'dyz': y*z,
                 'dx2-y2': (x*x-y*y)/2, 'dxy': x*y}
        return np.sqrt(15/(4*np.pi))*sum(c*basis[b] for b,c in zip(self.basis,self.levels[level][3]))


@dataclass
class Multireference:
    source: Path
    status: str = 'Termination not printed'
    setup: dict = field(default_factory=dict)
    roots: dict = field(default_factory=dict)
    occupations: list = field(default_factory=list)
    avas: list = field(default_factory=list)
    iterations: list = field(default_factory=list)
    ligand_fields: dict = field(default_factory=dict)
    averages: dict = field(default_factory=dict)
    spectra: dict = field(default_factory=dict)
    notices: list = field(default_factory=list)

    def state_rows(self):
        rows = []
        for method, states in self.roots.items():
            zero = min(s.energy for s in states)
            for s in sorted(states, key=lambda s: (s.energy, s.block, s.root)):
                rows.append((method, s.block, s.mult, s.root, s.energy, (s.energy-zero)*Hartree,
                             '  '.join(f'{c} ({w:.5f})' for c, w in s.configurations)))
        return rows


def read_setup(lines, result):
    """Restrict matched keywords to the actual input, excluding ORCA's credits."""
    source = '\n'.join(line.split('#')[0] for line in lines)
    match = re.search(r'(?im)^\s*%casscf\b(.*?)(?=^\s*%|^\s*\*|\Z)', source, re.S | re.M)
    if not match:
        return
    block = match[1]
    for key, name in [('nel', 'Active electrons'), ('norb', 'Active orbitals'),
                      ('mult', 'Multiplicities'), ('nroots', 'Requested roots'),
                      ('lftcase', 'LFT shell'), ('ptmethod', 'PT method'), ('trafostep', 'Transformation')]:
        value = re.search(rf'(?im)^\s*{key}[ \t=]+([^#\n]+)', block)
        if value:
            result.setup[name] = value[1].strip()
    if re.search(r'(?im)^\s*avas\b', source):
        result.setup['Initial guess'] = 'AVAS'
    if mo := re.search(r'(?im)^\s*%moinp\s+"([^"]+)"', source):
        result.setup['Reference orbitals'] = mo[1]
    if re.search(r'(?im)^\s*ailft\b', block):
        result.setup['Requested analysis'] = 'AILFT'


def _ligand_section(lines, start, stop):
    data = LigandField()
    block = None
    for i in range(start, stop):
        line = lines[i].strip()
        if line.startswith('Confidence intervals'):
            break
        if m := re.fullmatch(r'Block\s+(\d+)',line):
            block = int(m[1])
        elif block is not None and (m := re.fullmatch(
            r'AI-Root\s+(\d+):\s*E\(AI\)=\s*('+NUMBER+r')\s+eV\s*->\s*LF-Root\s+(\d+):\s*('
            +NUMBER+r')\s+eV\s+S=\s*('+NUMBER+r')\s+Delta=\s*('+NUMBER+r')\s+eV',line)):
            data.fitted_states.append((block,int(m[1]),real(m[2]),int(m[3]),real(m[4]),real(m[5]),real(m[6])))
        elif m := re.fullmatch(r'C/B\s*=\s*('+NUMBER+r')',line):
            data.parameters['C/B'] = real(m[1])
        elif m := re.fullmatch(r'(kd\(.+?\)\s*\(from .+?\))\s*=\s*('+NUMBER+r')\s+a\.u\.',line):
            data.parameters[m[1]+' (a.u.)'] = real(m[2])
        elif line.startswith('Orbital ') and 'Energy' not in line:
            basis = line.split()[1:]
            rows = [row.split() for row in lines[i+1:i+1+len(basis)]]
            if rows and [r[0] for r in rows if len(r) == len(basis)+1] == basis:
                data.basis = basis
                data.matrix = [[real(v) for v in row[1:]] for row in rows]
        elif line.startswith('Orbital ') and 'Energy (eV)' in line:
            basis = line.split(')', 2)[-1].split()
            data.basis = basis
            for row in lines[i+1:i+1+len(basis)]:
                parts = row.split()
                if len(parts) != len(basis)+3 or not parts[0].isdigit():
                    break
                data.levels.append((int(parts[0]), real(parts[1]), real(parts[2]),
                                    [real(v) for v in parts[3:]]))
        elif m := re.fullmatch(r'(F\d+\w*(?:\([^=]+\))?|A(?:\([^=]+\))?|B|C)\s*=\s*'+NUMBER+r'\s+a\.u\.\s*=\s*('+NUMBER+r')\s+eV.*', line):
            data.parameters[m[1].strip()+' (eV)'] = real(m[2])
        elif m := re.match(r'Total RMS error g=\s*('+NUMBER+r')\s+eV', line):
            data.rms_ev = real(m[1])
    return data


_BLOCK = re.compile(r'^(CAS-SCF STATES FOR )?BLOCK\s+(\d+)\s+MULT=\s*(\d+)\s+NROOTS=\s*(\d+)')
_ROOT = re.compile(r'^ROOT\s+(\d+):\s*E=\s*('+NUMBER+r')\s+Eh')
_CONFIG = re.compile(r'^('+NUMBER+r')\s+\[\s*\d+\]:\s*([012]+)\s*$')
_PTROOT = re.compile(r'^MULT\s+(\d+),\s*ROOT\s+(\d+)')
_AVAS_MO = re.compile(r'^MO\s+(\d+)\s+\(\s*(Occupied|Virtual)\)\s*:\s*(\(?)('+NUMBER+r')\)?')
_TRANSITION = re.compile(r'^(\d+-\S+)\s*->\s*(\d+-\S+)\s+(.+)')


def read_multireference_log(path, jobs):
    lines = read_output_lines(path)
    starts = [job.start_line-1 for job in jobs] or [0]
    records = []
    for job_number, (start, end) in enumerate(zip(starts, starts[1:]+[len(lines)]), 1):
        job_lines = lines if start == 0 and end == len(lines) else lines[start:end]
        boundaries = [0]
        banner = None
        seen_iterations = False
        multireference = False
        for i, raw in scan_lines(job_lines, 'ORCA: locating CASSCF calculations'):
            line = raw.strip()
            if line in ('ORCA-CASSCF', 'CASSCF RESULTS') or line.startswith(('CAS-SCF STATES FOR BLOCK','Number of active electrons')):
                multireference = True
            if line == 'ORCA-CASSCF':
                banner = i
            elif line == 'CAS-SCF ITERATIONS':
                if seen_iterations:
                    boundaries.append(banner if banner is not None and banner > boundaries[-1] else i)
                seen_iterations = True
        if not multireference:
            continue
        for cycle, (a,b) in enumerate(zip(boundaries, boundaries[1:]+[len(job_lines)]), 1):
            section = job_lines if len(boundaries) == 1 else job_lines[a:b]
            record = _read_section(path, section)
            if record is not None:
                if len(starts) > 1:
                    record.setup['Job'] = str(job_number)
                if len(boundaries) > 1:
                    record.setup['CASSCF calculation'] = str(cycle)
                records.append(record)
    return records


def _read_section(path, lines):
    result = Multireference(Path(path))
    read_setup([line.split('>', 1)[1] for line in lines if re.match(r'^\|\s*\d+>', line)], result)
    fields = []
    blocks = {}
    method = None
    mult = block = None
    state = pt_root = macro = None
    pt = False
    spec_method = spectrum = None
    for i, raw in scan_lines(lines, 'ORCA: multireference states and ligand fields'):
        line = raw.strip()
        if not line:
            state = None
            continue
        if 'ORCA TERMINATED NORMALLY' in line:
            result.status = 'Normal termination'
        elif 'ORCA finished by error termination' in line:
            result.status = line
        elif 'THE CAS-SCF GRADIENT HAS CONVERGED' in line:
            result.setup['CAS-SCF gradient'] = 'Converged (printed)'
        elif line.startswith('WARNING: AILFT') and line not in result.notices:
            action = lines[i+1].strip() if i+1 < len(lines) else ''
            result.notices.append(line + (' '+action.split(':',1)[-1].strip() if action.startswith('===>') else ''))
        elif line.startswith('Number of active '):
            if m := re.match(r'Number of active (electrons|orbitals)\s+\.\.\.\s*(\d+)', line):
                result.setup['Active '+m[1]] = m[2]
        elif m := re.match(r'^Active\s+(\d+)\s*-\s*(\d+)\s*\(', line):
            result.setup['Active MO range (ORCA)'] = f'{m[1]}–{m[2]}'
        elif line.startswith('Metal/Atom center is atom'):
            result.setup['AILFT center (ORCA index)'] = line.split()[-1]
        elif line.startswith('AVAS threshold'):
            result.setup['AVAS threshold'] = line.split(':')[-1].strip()
        elif m := _AVAS_MO.match(line):
            result.avas.append((int(m[1]), m[2], real(m[4]), not bool(m[3])))
        elif m := re.match(r'MACRO-ITERATION\s+(\d+):', line):
            macro = [int(m[1]), None, None]
            result.iterations.append(macro)
        elif line.startswith('E(CAS)=') and macro is not None:
            macro[1] = real(line.split('=')[1].split()[0])
        elif line.startswith('||g|| =') and macro is not None:
            macro[2] = real(line.split('=')[1].split()[0])
        elif line.startswith('N(occ)='):
            result.occupations = [real(v) for v in line.split('=', 1)[1].split()]
        elif m := _BLOCK.match(line):
            method = 'CASSCF' if m[1] else 'Initial CI'
            block, mult = int(m[2]), int(m[3])
            blocks.setdefault(mult, set()).add(block)
            state = None
        elif method and (m := _ROOT.match(line)):
            state = Root(block, mult, int(m[1]), real(m[2]))
            result.roots.setdefault(method, []).append(state)
        elif state is not None and (m := _CONFIG.match(line)):
            state.configurations.append((m[2], real(m[1])))
        elif line == 'NEVPT2 Results':
            pt = True
            method = None
        elif pt and (m := _PTROOT.match(line)):
            pt_root = (int(m[1]), int(m[2]))
        elif pt_root is not None and line.startswith('Total Energy (E0+dE)'):
            mult, n = pt_root
            possible = blocks.get(mult, ())
            if len(possible) == 1:
                result.roots.setdefault('NEVPT2', []).append(Root(next(iter(possible)), mult, n, real(line.rsplit('=',1)[1])))
            else:
                result.notices.append(f'Ambiguous CI block for NEVPT2 multiplicity {mult}, root {n}.')
            pt_root = None
        elif line.startswith('Final CASSCF energy'):
            result.averages['CASSCF final (GS or SA)'] = real(line.split(':')[1].split()[0])
        elif line.startswith('FINAL SINGLE POINT ENERGY'):
            result.averages['Final single point'] = real(line.split()[-1])
        elif m := re.fullmatch(r'AILFT MATRIX ELEMENTS \(([^)]+)\)', line):
            fields.append((i, m[1]))
        elif line.startswith('CASSCF') and 'UV, CD spectra' in line:
            spec_method = 'NEVPT2' if 'NEVPT2' in line else 'CASSCF'
            spectrum = None
        elif spec_method and 'SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS' in line:
            spectrum = spec_method + (' absorption' if line.startswith('ABSORPTION') else ' ECD')
        elif spectrum and (m := _TRANSITION.match(line)):
            values = m[3].split()
            if len(values) >= 4:
                result.spectra.setdefault(spectrum, []).append((m[1], m[2], *map(real, values[:4])))
        elif spectrum and line.startswith(('ORCA-', '---AILFT', 'FINAL ', '====')):
            spectrum = None
    for k, (start, name) in enumerate(fields):
        stop = fields[k+1][0] if k+1 < len(fields) else len(lines)
        result.ligand_fields[name] = _ligand_section(lines, start+1, stop)
    if 'Initial CI' in result.roots and 'CASSCF' not in result.roots:
        result.notices.append('The final state-resolved CASSCF table is absent. The initial CI state check is displayed separately.')
    return result

