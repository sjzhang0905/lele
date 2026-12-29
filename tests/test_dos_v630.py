"""Three visible collinear curves must produce exactly seven raw columns."""
import csv
import numpy as np
from lele.dos_curves import Source, projection_curves, export_csv
from lele.dos_moments import describe_centers
from lele.vasp_dos import read_dos_pair
from test_dos_v510 import pair


def test_three_curves_column_order_and_sign(tmp_path):
    src = Source(read_dos_pair(*pair(tmp_path)), 'Iron', shift=1.25)
    curves = [projection_curves(src, [i], ['s'])[0] for i in range(3)]
    hidden = projection_curves(src, [0], ['px'])[0]
    hidden.visible = False
    path = tmp_path / 'raw.csv'
    for src.mode in ('mirror', 'difference', 'sum'):
        export_csv(path, curves + [hidden], relative=False, sigma=1.5)
        with path.open(encoding='utf-8-sig') as stream:
            header, *data = csv.reader(stream)
        assert header == ['E-Ef (eV)'] + [c.label+' '+s for c in curves for s in ('up','down')]
        table = np.array(data, float)
        np.testing.assert_allclose(table[:, 0], src.data.energy - src.data.fermi)
        for i, curve in enumerate(curves):
            np.testing.assert_array_equal(table[:, 2*i + 1], curve.raw[0])
            np.testing.assert_array_equal(table[:, 2*i + 2], -curve.raw[1])


def test_fixed_centers_interpolate_at_ef(tmp_path):
    source = Source(read_dos_pair(*pair(tmp_path)), 'A', shift=2)
    density = {source: {'d': np.ones(5)}}
    output = describe_centers(density, False, (1., 1.3))
    assert 'Full range (eV)    d  -0.250' in output
    assert 'Below Ef (eV)    d  -1.125' in output
    assert output == describe_centers(density, True, (-2., .8))
