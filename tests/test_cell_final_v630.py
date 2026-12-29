import numpy as np
import pytest

from lele.cell_reference import apply_cell_reference, read_cell_reference
from lele.formats import load_document
from lele.trajectory_link import link_trajectory
from test_trajectory_link_v3170 import cp2k, energy, opt, xyz


def inputs(path, *, run='CELL_OPT', last=1.04):
    out = cp2k(path, run, opt(1,-10,.2)+opt(2,-11,.01)
               +' CELL OPTIMIZATION COMPLETED\n Reevaluating energy at the minimum\n'+energy(-11.003))
    tr = xyz(path/'calc-pos-1.xyz', [('i = 1, E = -10',1.2), ('i = 2, E = -11',1.04),
                                     ('i = 3, E = -11.003',last)])
    cell = path/'calc-1.cell'
    cell.write_text('1 0 8 0 0 0 9 0 0 0 10\n2 0 7 0 0 1 9 0 0 0 10\n')
    return out, tr, read_cell_reference(cell)


@pytest.mark.parametrize('order',['cell-first','cell-last','xyz-only'])
def test_final_evaluation_reuses_last_cell(tmp_path, order):
    out, tr, ref = inputs(tmp_path, last=1.04 if order=='xyz-only' else 1.041)
    if order=='cell-first':
        doc = link_trajectory(out,tr,cell_reference=ref)
    else:
        doc = load_document(tr) if order=='xyz-only' else link_trajectory(out,tr)
        apply_cell_reference(doc,ref)
    assert len(doc.frames)==3
    a,b,c=doc.frames
    assert a.cell[0,0]==8 and b.cell[0,0]==7 and c.info['trajectory_step']==3
    assert c.info['cp2k_cell_step']==2 and c.energy_ev!=b.energy_ev
    assert set(ref['cells_by_step'])=={'1','2'}
    for f in (c,doc.calculation_results.steps[-1].geometry):
        np.testing.assert_array_equal(f.cell,b.cell)
        assert f.info['cp2k_cell_step']==2


def test_real_cell_gaps_remain_errors(tmp_path):
    out,tr,ref=inputs(tmp_path,last=1.05)
    doc=load_document(tr)
    with pytest.raises(ValueError,match='step 3'):
        apply_cell_reference(doc,ref)
    assert not any(f.cell.any() for f in doc.frames)
    ref['cells_by_step'].pop('2')
    with pytest.raises(ValueError,match='step 2'):
        link_trajectory(out,tr,cell_reference=ref)
    out,tr,ref=inputs(tmp_path)
    tr.write_text(tr.read_text().replace('E =','time = 0.5, E ='))
    with pytest.raises(ValueError,match='step 3'):
        apply_cell_reference(load_document(tr),ref)
