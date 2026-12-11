"""Standalone ORCA property, CASSCF input and orca_lft input readers."""
from pathlib import Path
import re

import numpy as np
from ase.units import Bohr

from .core import Document, Frame
from .orca_multireference import LigandField, Multireference, Root, read_setup, real
from .output_text import read_output_lines, scan_lines


def _array(body, field):
    """ORCA paginates wide matrices horizontally and repeats the row numbers."""
    pat = re.compile(r'\s*&'+field+r'\s+\[.*?&Dim\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)', re.I)
    active = False
    width = rows = 0
    result = {}
    columns = []
    for line in body:
        if not active:
            if match := pat.match(line):
                rows, width = map(int, match.groups())
                active = True
            continue
        words = line.split()
        if not words:
            continue
        if words[0].startswith('&'):
            break
        if len(words) == len(columns)+1 and columns and words[0].isdigit():
            index = int(words[0])
            if index < rows and all((index, col) not in result for col in columns):
                result.update(((index, col), real(value)) for col, value in zip(columns, words[1:]))
                continue
        if all(v.isdigit() for v in words):
            columns = list(map(int, words))
            if columns != list(range(columns[0], columns[-1]+1)) or columns[-1] >= width:
                raise ValueError(f'Invalid column header in ORCA property field {field}')
        else:
            raise ValueError(f'Invalid row in ORCA property field {field}')
    if len(result) != width*rows:
        raise ValueError(f'Incomplete array in ORCA property field {field}')
    return [[result[i, col] for col in range(width)] for i in range(rows)]


def _scalar(body, field):
    match = next((m for line in body if (m := re.match(
        r'\s*&'+field+r'\s+\[[^]]+\]\s+(?:"([^"]*)"|(\S+))', line, re.I))), None)
    return (match[1] if match[1] is not None else match[2]) if match else None


def read_property(path):
    lines = read_output_lines(path)
    if not any(line.strip() in ('$CAS_SCF_Energies', '$CAS_PT2_Energies') for line in lines):
        return None
    blocks = []
    start = None
    for i, line in scan_lines(lines, 'ORCA: reading property blocks'):
        if line.startswith('$') and line.strip() != '$End':
            start, name = i+1, line.strip()[1:]
        elif line.strip() == '$End' and start is not None:
            blocks.append((name, lines[start:i]))
            start = None
    results, frames = {}, {}
    for name, body in blocks:
        geometry_id = next((s.split()[-1] for s in body if s.strip().startswith('&GeometryIndex')), '1')
        data = results.setdefault(geometry_id, Multireference(Path(path)))
        data.setup['Geometry index'] = geometry_id
        if name == 'Geometry':
            for i, line in enumerate(body):
                if '&CartesianCoordinates' not in line:
                    continue
                match = re.search(r'&Dim\s*\((\d+),\s*4\).*&Units\s+"([^"]+)"', line)
                if not match:
                    continue
                count, unit = int(match[1]), match[2].casefold()
                rows = [r.split() for r in body[i+1:i+1+count]]
                scale = {'bohr': Bohr, 'angstrom': 1., 'angstroem': 1.}.get(unit)
                if scale is not None and len(rows) == count and all(len(r) == 4 for r in rows):
                    frames[geometry_id] = Frame([r[0] for r in rows],
                        np.array([[real(v) for v in r[1:]] for r in rows])*scale)
                break
        elif name == 'Calculation_Status':
            data.status = _scalar(body, 'Status') or data.status
        elif name in ('CAS_SCF_Energies', 'CAS_PT2_Energies'):
            method = 'CASSCF' if name == 'CAS_SCF_Energies' else 'CAS-PT2'
            for key, label in [('numOfActiveEl','Active electrons'), ('numOfActiveOrbs','Active orbitals')]:
                if (value := _scalar(body, key)) is not None:
                    data.setup[label] = value
            columns = [_array(body, f) for f in ('Block', 'Mult', 'Root', 'totalEnergy')]
            if not columns[0] or len(set(map(len, columns))) != 1:
                raise ValueError(f'Unmatched state energies and identifiers in {name}')
            data.roots[method] = [Root(int(b[0]), int(m[0]), int(r[0]), e[0])
                                  for b,m,r,e in zip(*columns)]
            if (value := _scalar(body, 'finalEnergy')) is not None:
                data.averages[method+' final (GS or SA)'] = real(value)
        elif name.startswith('CASSCF') and name.endswith(('_Absorption_Spectrum','_ECD_Spectrum')):
            method = 'CASSCF' if '_PT_' not in name else (
                'NEVPT2' if 'NEV' in (_scalar(body,'Density_name') or '').upper() else 'CAS-PT2')
            kind = 'ECD' if '_ECD_' in name else 'absorption'
            values, states, mults = [_array(body, f) for f in ('ExcitationEnergies','States','Multiplicities')]
            if len(values) == len(states) == len(mults):
                data.spectra[method+' '+kind] = [
                    (f'{int(st[0])} (M={int(m[0])})', f'{int(st[2])} (M={int(m[1])})', *v[:4])
                    for v,st,m in zip(values,states,mults) if len(v)>=4 and len(st)>=3 and len(m)>=2]
        elif name == 'Single_Point_Data':
            value = _scalar(body,'FinalEnergy')
            if value is not None:
                data.averages['Final single point'] = real(value)
        elif name == 'Calculation_Info':
            for key in ('Charge', 'Mult'):
                if (value := _scalar(body, key)) is not None:
                    data.setup['Geometry '+key] = value
    for geometry_id, data in results.items():
        frame = frames.get(geometry_id)
        if frame is not None:
            for source,key in [('Geometry Charge','converter_charge'),('Geometry Mult','converter_mult')]:
                if source in data.setup:
                    frame.info[key] = int(data.setup[source])
            if 'Final single point' in data.averages:
                from ase.units import Hartree
                frame.energy_ev = data.averages['Final single point']*Hartree
                frame.info['energy_source'] = 'Printed ORCA final single point (GS or state average)'

        if 'CAS-PT2' in data.roots and any(k.startswith('NEVPT2 ') for k in data.spectra):
            data.roots['NEVPT2'] = data.roots.pop('CAS-PT2')
    return Document(Path(path), 'ORCA multireference properties', list(frames.values()),
                    multireference=[d for d in results.values() if d.roots])


def _lft_input(path, lines):
    data = Multireference(Path(path), 'LFT model input')
    field = LigandField(matrix_unit='eV')
    entries = {}
    section = None
    for raw in lines:
        line = raw.split('#')[0].strip()
        if line.upper() in ('PARAMETERS', 'FUNCTIONS'):
            section = line.upper()
        elif line.lower() == 'end':
            section = None
        elif section == 'PARAMETERS' and '=' in line:
            name, value = line.split('=', 1)
            field.parameters[name.strip()+' (eV)'] = real(value.strip())
        elif section == 'FUNCTIONS' and line:
            match = re.fullmatch(r'(\d+)\s+(\d+)\s+"?\s*([-+.0-9EeDd]+)\s*"?', line)
            if not match:
                raise ValueError('Only numeric, constant LFT matrix elements are supported.')
            pair = tuple(sorted((int(match[1]), int(match[2]))))
            if pair in entries and not np.isclose(entries[pair], real(match[3])):
                raise ValueError('Conflicting LFT matrix elements.')
            entries[pair] = real(match[3])
        elif '=' in line:
            name,value = line.split('=',1)
            data.setup[name.strip()] = value.strip()
    if entries:
        n = max(j for i,j in entries)+1
        if len(entries) != n*(n+1)//2:
            raise ValueError('The LFT matrix is incomplete.')
        pqn = data.setup.get('Shell_PQN', '').replace(' ','').split(',')
        d_only = len(pqn)==4 and pqn[:2]==['0','0'] and pqn[2]!='0' and pqn[3]=='0'
        field.basis = ['dz2','dxz','dyz','dx2-y2','dxy'] if n == 5 and d_only else [str(i) for i in range(n)]
        matrix = np.array([[entries[tuple(sorted((i,j)))] for j in range(n)] for i in range(n)])
        field.matrix = matrix.tolist()
        energies, vectors = np.linalg.eigh(matrix)
        from ase.units import invcm
        field.levels = [(k+1, float(e), float(e/invcm), v.tolist())
                        for k,(e,v) in enumerate(zip(energies-energies[0], vectors.T))]
    data.ligand_fields['LFT input model'] = field
    return Document(Path(path), 'ORCA LFT model input', [], multireference=[data],
                    note='Eigenvalues from the supplied LFT matrix. Atom placeholders are not a geometry.')


def read_multireference_input(path):
    lines = read_output_lines(path)
    if any(re.match(r'^\s*%lft\b', l, re.I) for l in lines):
        return _lft_input(path, lines)
    if not any(re.match(r'^\s*%casscf\b', l, re.I) for l in lines):
        return None
    data = Multireference(Path(path), 'Calculation input')
    read_setup(lines, data)
    frames = []
    xyz = next((m for line in lines if (m := re.match(
        r'^\s*\*\s*xyzfile\s+([+-]?\d+)\s+(\d+)\s+(.+?)\s*$', line.split('#')[0], re.I))), None)
    if xyz:
        filename = xyz[3].strip('"\'')
        data.setup.update({'XYZ file': filename, 'Geometry charge': xyz[1], 'Geometry multiplicity': xyz[2]})
        target = Path(path).parent / filename
        if target.is_file():
            from .trajectory_io import read_plain_xyz
            xyz_frames = read_plain_xyz(target, None)
            if len(xyz_frames) != 1:
                raise ValueError('The reference XYZ must contain a single geometry.')
            frames = xyz_frames
            frames[0].info.update(converter_charge=int(xyz[1]), converter_mult=int(xyz[2]))
        else:
            data.notices.append(f'Referenced coordinates unavailable: {filename}')
    else:
        from .legacy_converter import parse_orca_input, ConversionError
        from .formats import _frame_from_ase
        try:
            frames = [_frame_from_ase(parse_orca_input(Path(path)))]
        except ConversionError as exc:
            data.notices.append(str(exc))
    return Document(Path(path), 'ORCA CASSCF input', frames, multireference=[data],
                    note=' '.join(data.notices))

