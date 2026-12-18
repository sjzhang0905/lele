"""Read ordinary VASP 5/6 geometry without importing the ASE I/O registry."""
from .output_text import check_load_cancelled, open_output_text


def simple_poscar(path):
    """Return None for extended records, unusual scales or ambiguous species."""
    from ase.data import atomic_numbers
    import numpy as np
    from .core import Frame

    with open_output_text(path) as stream:
        stream.readline()  # A blank title is still a physical record.
        scale = stream.readline().split()
        if len(scale) != 1 or not float(scale[0]) > 0:
            return None
        factor = float(scale[0])
        vectors = [stream.readline().split() for _ in range(3)]
        if any(len(v) != 3 for v in vectors):
            return None
        cell = np.array(vectors, dtype=float) * factor
        names = stream.readline().split()
        if not names or not all(atomic_numbers.get(name) for name in names):
            return None
        counts = stream.readline().split()
        if len(counts) != len(names) or not all(n.isdigit() for n in counts):
            return None
        counts = list(map(int, counts))
        count = sum(counts)
        if not count or count > path.stat().st_size:
            raise ValueError('The POSCAR atom counts do not match the coordinate table.')
        mode = stream.readline().strip().lower()
        selective = mode.startswith('s')
        if selective:
            mode = stream.readline().strip().lower()
        if not mode.startswith(('d', 'c', 'k')):
            return None
        coords = []
        fixed = []
        for i in range(count):
            if i % 512 == 0:
                check_load_cancelled()
            row = stream.readline().split()
            if len(row) < 3:
                raise ValueError('Incomplete POSCAR coordinate table.')
            coords.append(row[:3])
            if selective:
                flags = [f.upper() for f in row[3:6]]
                if len(flags) != 3 or any(f not in ('T', 'F') for f in flags):
                    return None
                fixed.append([f == 'F' for f in flags])
        # Let the general reader handle optional velocities and trailing blocks.
        if stream.read(512).strip() or stream.read(1):
            return None
    positions = np.array(coords, dtype=float)
    positions = positions @ cell if mode.startswith('d') else positions * factor
    groups = list(zip(names, counts))
    info = {'poscar_groups': groups, 'poscar_scale': factor}
    if selective:
        info['vasp_fixed_axes'] = fixed
    symbols = [s for s, n in groups for _ in range(n)]
    return Frame(symbols, positions, cell, (True,) * 3, info=info)


def paired_poscar(path, count, source):
    """Use a symbol-bearing VASP 5/6 POSCAR. Never look for a POTCAR."""
    import numpy as np
    from ase.data import atomic_numbers
    with path.open(encoding='utf-8-sig', errors='replace') as stream:
        for _ in range(5):
            stream.readline()
        names = stream.readline().split()
        counts = stream.readline().split('!')[0].split()
    if (not names or len(counts) != len(names)
            or not all(atomic_numbers.get(s.split('/')[0].split('_')[0]) for s in names)
            or not all(n.isdigit() for n in counts)):
        raise ValueError('Choose a VASP 5/6 POSCAR with element names and atom counts.')
    expected = sum(map(int, counts))
    if count != expected:
        raise ValueError(f'{source} has {count} ions, POSCAR has {expected}. Select a pair from the same calculation.')
    if count > path.stat().st_size // 5:
        raise ValueError('The POSCAR coordinate block is truncated.')
    frame = simple_poscar(path)
    if frame is None:
        from ase.io.vasp import read_vasp_configuration
        from .formats import _frame_from_ase, _with_poscar_groups
        with path.open(encoding='utf-8-sig', errors='replace') as stream:
            atoms = read_vasp_configuration(stream)
        frame = _with_poscar_groups(_frame_from_ase(atoms), path)
    if (len(frame.symbols) != count or not np.isfinite(frame.cell).all()
            or not np.isfinite(frame.positions).all() or abs(np.linalg.det(frame.cell)) < 1.e-10):
        raise ValueError('Invalid POSCAR coordinates or cell.')
    return frame
