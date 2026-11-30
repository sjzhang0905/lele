"""Attach a fixed lattice or a numbered CP2K lattice history to Cartesian frames."""
from itertools import chain
from pathlib import Path
import re

import numpy as np

from .output_text import read_output_lines
from .periodic_geometry import full_cell, valid_periodic_cell


def accepts_cell_reference(document):
    from .trajectory_link import association_role
    role = association_role(document)
    return (role == 'output' and document.format_name == 'CP2K output'
            or role == 'trajectory' and document.format_name != 'xTB optimization trajectory')


def _compatible_cell(left, right):
    # CP2K outputs may round lattice vectors to six decimal places.
    return np.allclose(left, right, rtol=1.e-6, atol=1.e-5)


def _variable_cell(run, ensemble):
    if run.upper() == 'CELL_OPT':
        return True
    ensemble = ensemble.upper()
    return run.upper() == 'MD' and (ensemble.startswith(('NPT', 'NPE', 'NPH', 'MSST'))
                                    or ensemble == 'HYDROSTATICSHOCK')


def _read_cell_history(path):
    from ase.units import Bohr
    from .output_text import open_output_text, check_load_cancelled
    steps = {}
    factor = 1.
    with open_output_text(path) as stream:
        for line_no, line in enumerate(stream, 1):
            check_load_cancelled()
            line = line.strip()
            if not line:continue
            if line.startswith(('#','!')):
                unit = re.search(r'\bAx\s*\[([^]]+)\]', line, re.I)
                if unit:
                    name = unit[1].strip().lower()
                    if name not in ('angstrom','ang','å','bohr','a.u.'):
                        raise ValueError('Unrecognized cell-vector unit: ' + name)
                    factor = Bohr if name in ('bohr','a.u.') else 1.
                continue
            fields = line.split()
            try:
                if len(fields) not in (11,12):raise ValueError
                step = str(int(fields[0]))
                vals = np.array([float(x.replace('D','E').replace('d','e')) for x in fields[1:]])
                cell = vals[1:10].reshape(3,3)*factor
                if not np.isfinite(vals).all() or not full_cell(cell):raise ValueError
            except ValueError:
                raise ValueError(f'Invalid CP2K .cell record at line {line_no}.') from None
            if step in steps and not _compatible_cell(steps[step],cell):
                raise ValueError(f'Different lattice vectors for step {step}. Select a single restart segment.')
            steps[step] = cell.tolist()
    if not steps:raise ValueError('No step and lattice-vector records in the .cell file.')
    return dict(path=str(path), cells_by_step=steps, variable_cell=True)


def _history_updates(frames, reference, frame_steps=None):
    updates = []
    for frame in frames:
        info = frame.info
        step = info.get('trajectory_step')
        if step is None:step = info.get('cp2k_md_step')
        if step is None and frame_steps is not None:step = frame_steps.get(id(frame))
        key = str(step)
        if key not in reference['cells_by_step']:
            raise ValueError(f'No matching .cell record for step {key}. Use numbered XYZ frames and the same print interval.')
        cell = np.asarray(reference['cells_by_step'][key],float)
        if info.get('trajectory_cell') and not info.get('cell_from_reference') and not _compatible_cell(frame.cell,cell):
            raise ValueError(f'The trajectory lattice differs from the .cell at step {key}.')
        flags = frame.pbc if info.get('trajectory_pbc') else tuple(info.get('cp2k_periodicity',(True,True,True)))
        updates.append((frame, cell, flags))
    return updates


def apply_cell_history(frames, reference, frame_steps=None):
    for frame, cell, flags in _history_updates(frames, reference, frame_steps):
        frame.cell = cell.copy()
        frame.pbc = flags
        frame.info.update(trajectory_cell=True,cell_from_reference=True)


def read_cell_reference(path):
    """Read only lattice metadata. No coordinate file or atom matching is needed."""
    path = Path(path).expanduser().resolve()
    if path.suffix.lower() == ".cell":return _read_cell_history(path)
    candidates = []
    variable = False
    if path.suffix.lower() == '.cif':
        from ase.io.cif import parse_cif
        for block in parse_cif(str(path)):
            cellpar = block.get_cellpar()
            if cellpar is None:
                continue
            try:
                parameters = np.asarray(cellpar, dtype=float)
                if (parameters.shape != (6,) or not np.isfinite(parameters).all()
                        or (parameters[:3] <= 0).any() or (parameters[3:] <= 0).any()
                        or (parameters[3:] >= 180).any()):
                    raise ValueError('Invalid CIF cell parameters')
                cell = np.asarray(block.get_cell())
            except (AssertionError, TypeError, ValueError) as error:
                raise ValueError('Invalid CIF cell lengths or angles.') from error
            if not np.isfinite(cell).all() or not full_cell(cell):
                raise ValueError('The CIF cell must contain three independent lattice vectors.')
            candidates.append((cell, (True, True, True)))
    else:
        from .cp2k_input import input_cell, input_tree
        lines = read_output_lines(path)
        if any(re.match(r'\s*@(?:IF|ELIF|ELSE)\b', line, re.I) for line in lines):
            raise ValueError('Select a resolved CP2K input, restart or CIF for a conditional input.')
        root, _ = input_tree(lines)
        run = ' '.join(root.child('GLOBAL').get('RUN_TYPE'))
        ensemble = ' '.join(root.child('MOTION').child('MD').get('ENSEMBLE'))
        variable = _variable_cell(run, ensemble)
        for force in root.all('FORCE_EVAL'):
            for node in force.child('SUBSYS').all('CELL'):
                if node.get('CELL_FILE_NAME'):
                    raise ValueError('The input refers to an external cell. Select the CIF or a restart with explicit vectors.')
                _, cell, pbc, _ = input_cell(node)
                if not cell.any():
                    continue
                if any(pbc) and not valid_periodic_cell(cell, pbc):
                    raise ValueError('The periodic cell vectors in the CP2K input are linearly dependent.')
                candidates.append((cell, pbc))
    if not candidates:
        raise ValueError('No explicit unit cell found. Select a CIF with cell lengths and angles or a CP2K input with &SUBSYS / &CELL.')
    cell, pbc = candidates[0]
    if any(flags != pbc or not _compatible_cell(cell, other) for other, flags in candidates[1:]):
        raise ValueError('The reference contains different unit cells. Select a single matching cell.')
    return dict(path=str(path), cell=cell.tolist(), pbc=list(pbc), variable_cell=variable)


def apply_cell_reference(document, reference):
    """Validate all frames, then attach missing lattice data without copying positions."""
    results = document.calculation_results
    steps = getattr(results, 'steps', ())
    geometries = (s.geometry for s in steps if s.geometry is not None)
    frames = {id(f): f for f in chain(document.frames, geometries)}.values()
    if 'cells_by_step' in reference:
        frame_steps = {}
        for step in steps:
            if step.geometry is not None:frame_steps[id(step.geometry)] = step.cycle
            if step.frame_index is not None:frame_steps[id(document.frames[step.frame_index])] = step.cycle
        apply_cell_history(frames,reference,frame_steps)
        document.cell_reference = dict(reference)
        return
    cell = np.asarray(reference['cell'], dtype=float)
    flags = tuple(reference['pbc'])
    variable = reference['variable_cell']
    settings = getattr(results, 'metadata', {}).get('jobs', {})
    if results is not None:
        for job in results.jobs:
            ensemble = settings.get(str(job.index), {}).get('MD ensemble', '')
            variable |= any(_variable_cell(task, ensemble) for task in job.tasks)

    updates = []
    native_cells = []
    for frame in frames:
        info = frame.info
        needs_cell = info.get('cell_from_reference', False) or not frame.cell.any()
        if needs_cell and variable:
            raise ValueError('This variable-cell run requires a cell for each frame. Associate the matching CP2K .cell file or link an EXTXYZ with per-frame lattice vectors.')
        if not needs_cell:
            native_cells.append(frame.cell)
        if 'trajectory_pbc' in info:
            pbc = frame.pbc
        elif 'cp2k_periodicity' in info:
            pbc = tuple(info['cp2k_periodicity'])
        elif not needs_cell and not info.get('source_kind', '').startswith('cp2k'):
            pbc = frame.pbc
        else:
            pbc = flags
        effective_cell = cell if needs_cell else frame.cell
        if any(pbc) and not valid_periodic_cell(effective_cell, pbc):
            raise ValueError('The associated cell is incompatible with the periodic directions of this trajectory.')
        updates.append((frame, needs_cell, pbc))

    # A partially recorded changing cell cannot be reconstructed from one reference.
    if native_cells and not variable and any(not _compatible_cell(c, cell) for c in native_cells):
        complete = len(native_cells) == len(updates)
        if not complete or all(_compatible_cell(native_cells[0], c) for c in native_cells):
            raise ValueError('The reference differs from the cell recorded in the trajectory or output.')
    if not updates and variable:
        raise ValueError('Link a trajectory with per-frame lattice vectors before associating this variable-cell run.')
    for frame, needs_cell, pbc in updates:
        if needs_cell:
            frame.cell = cell.copy()
            frame.info['cell_from_reference'] = True
        frame.pbc = pbc
    document.cell_reference = dict(reference)
