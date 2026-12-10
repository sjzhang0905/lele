"""Independent comparison of standard s/p/d DOSCAR pairs against ASE.

Run from a source checkout with python verification/v5.1.0/check_doscar.py
DOSCAR POSCAR. Inputs are read locally. No network access is needed.
"""
import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np
from ase.calculators.vasp import VaspDos

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lele.dos_curves import Source, projection_curves
from lele.vasp_dos import read_dos_pair


def check(doscar, poscar):
    data = read_dos_pair(doscar, poscar)
    src = Source(data, 'test')
    other = VaspDos(str(doscar))
    other.resort = []  # Compare original POSCAR numbering.
    np.testing.assert_array_equal(data.energy, other.energy)
    np.testing.assert_array_equal(data.total, np.atleast_2d(other.dos))
    count = 0
    if data.layout:
        for i in range(len(data.frame.symbols)):
            for orb in data.layout.orbitals:
                curve, = projection_curves(src, [i], [orb])
                for k, channel in enumerate(data.channels):
                    suffix = {'density':'', 'up':'-up', 'down':'-down',
                              'mx':'-x', 'my':'-y', 'mz':'-z'}[channel]
                    key = ('dx2' if orb == 'dx2-y2' else orb) + suffix
                    # Named lookup rather than a comparison of raw columns.
                    np.testing.assert_array_equal(curve.raw[k], other.site_dos(i, key))
                    count += 1
    return dict(elements=data.frame.symbols, layout=data.note, points=len(data.energy),
                fermi_eV=data.fermi, orbital_spin_traces=count,
                max_abs_error=0., doscar_sha256=sha256(Path(doscar).read_bytes()).hexdigest(),
                poscar_sha256=sha256(Path(poscar).read_bytes()).hexdigest())


if __name__ == '__main__':
    print(json.dumps(check(*sys.argv[1:]), ensure_ascii=False, indent=2))
