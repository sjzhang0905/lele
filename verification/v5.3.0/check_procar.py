"""Independent scalar PROCAR cross-check. Run with a local input folder and EF."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from pymatgen.io.vasp.outputs import Procar
from lele.vasp_bands import read_bands


def check(root, fermi):
    d = read_bands(root/'POSCAR',root/'KPOINTS',root/'PROCAR',fermi=fermi)
    assert not d.spinor and len(d.spins)==1
    text = d.procar.read_text()
    en = np.array(re.findall(r'# energy\s+(\S+)\s+# occ.\s+(\S+)',text),float)
    rows = [line.split()[1:] for line in text.splitlines()
            if re.match(r'^\s*\d+\s+',line)]
    raw = np.array(rows,float).reshape(d.weights[0].shape)
    np.testing.assert_array_equal(d.energies.ravel(), en[:,0])
    np.testing.assert_array_equal(d.occupations.ravel(),en[:,1])
    np.testing.assert_array_equal(d.weights[0], raw.astype(np.float32))
    points = np.array([s.split(':')[1].split('weight')[0].split()
                       for s in text.splitlines() if s.lstrip().startswith('k-point')],float)
    np.testing.assert_allclose(d.path.points,points,atol=1.e-8,rtol=0)
    other = Procar(d.procar)
    spin = next(iter(other.data))
    by_point = {}
    for k,x in enumerate(points):
        by_point.setdefault(tuple(np.round(x,5)),k)
    if len(other.kpoints)==len(points):
        ids = np.arange(len(points))
    else:
        ids = [by_point[tuple(np.round(x,5))] for x in other.kpoints]
    np.testing.assert_array_equal(d.energies[0,ids],other.eigenvalues[spin])
    np.testing.assert_array_equal(d.occupations[0,ids],other.occupancies[spin])
    a,b = d.weights[0][ids,:,:,:-1],other.data[spin]
    np.testing.assert_array_equal(a,b.astype(np.float32))
    return {'raw_points':len(points),'states':len(en),'rows_per_state':len(d.frame.symbols),
            'raw_weights_including_totals':raw.size,'max_energy_error_eV':0.,'max_occupation_error':0.,
            'max_weight_error':float(abs(raw-d.weights[0]).max()),
            'pymatgen_points':len(ids),'pymatgen_orbital_weights':int(a.size),
            'max_orbital_error_vs_pymatgen':float(abs(a-b).max())}


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder',type=Path)
    parser.add_argument('fermi',type=float)
    args = parser.parse_args()
    print(json.dumps(check(args.folder,args.fermi),indent=2))
