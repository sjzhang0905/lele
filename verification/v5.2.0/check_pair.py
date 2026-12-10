"""Optional independent comparison. Run with an installed LELE and pymatgen."""
import argparse
from pymatgen.core import __version__
import json

import numpy as np
from pymatgen.io.lobster import Cohpcar, Icohplist

from lele.cohp_curves import make_curve
from lele.lobster_cohp import read_cohp_pair


def key(orbitals):
    return '-'.join(name.replace('_', '').replace('^', '').replace('x2-y2', 'x2_y2')
                    for name in orbitals)


def check(car, listing):
    ours = read_cohp_pair(car, listing)
    other = Cohpcar(filename=car)
    listed = Icohplist(filename=listing).icohplist
    np.testing.assert_array_equal(ours.energy, other.energies)
    assert ours.fermi == other.efermi
    assert len(ours.bonds) == len(listed)
    maximum, channels = 0., 0
    totals = []
    for i, bond in enumerate(ours.bonds):
        number = str(bond.number)
        assert bond.shift == tuple(listed[number]['translation'])
        assert tuple(a.index for a in bond.atoms) == tuple(other.cohp_data[number]['sites'])
        for pair in (None, *bond.orbitals):
            if pair is None:
                ref = other.cohp_data[number]
                entry = listed[number]
            else:
                ref = other.orb_res_cohp[number][key(pair)]
                entry = listed[number]['orbitals'][key(pair)]
            expected = np.array([-np.sum(list(ref[k].values()), axis=0)
                                 for k in ['COHP', 'ICOHP']]).T
            curve = make_curve(ours, (i,), None if pair is None else (pair,))
            np.testing.assert_allclose(curve.values, expected, rtol=0, atol=1.e-12)
            np.testing.assert_allclose(curve.ef, -sum(entry['icohp'].values()), rtol=0, atol=1.e-12)
            maximum = max(maximum, float(np.abs(curve.values - expected).max()))
            channels += 1
            if pair is None:
                totals.append(expected)
    mean = make_curve(ours, range(len(totals)), mean=True)
    np.testing.assert_allclose(mean.values, np.mean(totals, axis=0), rtol=0, atol=1.e-12)
    return dict(reference='pymatgen ' + __version__, bonds=len(totals),
                orbital_pairs=channels-len(totals), points=len(ours.energy), spins=ours.spins,
                signed_traces=channels*2, samples=2*channels*len(ours.energy),
                max_abs_difference=maximum, per_spin_EF_check_eV=ours.ef_difference)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cohpcar')
    parser.add_argument('icohplist')
    args = parser.parse_args()
    print(json.dumps(check(args.cohpcar, args.icohplist), indent=2))
