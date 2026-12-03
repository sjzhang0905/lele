"""Explicit input freezes follow Cartesian trajectories in either association order."""
import numpy as np
import pytest

from lele.atom_constraints import edited_constraints
from lele.cell_reference import apply_cell_reference, read_cell_reference
from lele.formats import load_document
from lele.project_file import load_project, save_project
from test_cell_reference_v452 import write_xyz
from test_periodic_fragment_ui_v171 import gui
from test_trajectory_link_v3170 import cp2k, opt

GEOMETRY = '&COORD\nFe 0 0 0\nO 1 0 0\n&END\n'
CELL = '&CELL\nABC 10 12 15\nPERIODIC XY\n&END\n'
SELECT = ('&FIXED_ATOMS\nLIST 1..2\nCOMPONENTS_TO_FIX XZ\n&END\n'
          '&FIXED_ATOMS\nLIST 2\nCOMPONENTS_TO_FIX Y\n&END\n')
FLAGS = [[True, False, True], [True, True, True]]


def input_file(folder, *, coordinates=GEOMETRY, cell=CELL, selectors=SELECT, run='GEO_OPT'):
    path = folder / 'test.inp'
    path.write_text(f'&GLOBAL\nRUN_TYPE {run}\n&END\n'
                    f'&FORCE_EVAL\n&SUBSYS\n{cell}{coordinates}&END\n&END\n'
                    f'&MOTION\n&CONSTRAINT\n{selectors}&END\n&END\n')
    return path


def check_frames(document):
    frames = document.frames + [s.geometry for s in document.calculation_results.steps if s.geometry]
    assert len(frames) >= 2
    assert all(f.info['fixed_axes'] == FLAGS and f.info['fixed_axes_basis'] == 'direct' for f in frames)


@pytest.mark.parametrize('order', ['xyz,inp,out', 'out,inp,xyz', 'xyz,out,inp'])
def test_association_slider_and_project(gui, tmp_path, order):
    w = gui.window
    w._add_document_tree(0, w.doc)
    files = dict(xyz=write_xyz(tmp_path/'positions.xyz'), inp=input_file(tmp_path),
                 out=cp2k(tmp_path, body=opt(1, -10, .02)+opt(2, -11, .01)))
    a, b, c = order.split(',')
    w._open_path_now(files[a])
    assert w._associate_loaded_file(w.doc, files[b])
    assert w._associate_loaded_file(w.doc, files[c])
    check_frames(w.doc)
    for n in (1, 0):
        w.change_frame(n)
        gui.select([0, 1])
        m = w.selection_panel.model
        assert [''.join(m.data(m.index(i,j)) for j in range(m.columnCount()-3,m.columnCount()))
                for i in range(2)] == ['FTF', 'FFF']
    project = tmp_path/'fixed.lele'
    save_project(project, dict(documents=[dict(document=w.doc, options=w.render_options, frame_index=1)],
                               current_document=0))
    files['inp'].unlink()
    saved = load_project(project)['documents'][0]['document']
    assert saved.cell_reference == w.doc.cell_reference
    check_frames(saved)


@pytest.mark.parametrize('bad', [dict(coordinates=GEOMETRY.replace('O 1','C 1')),
                                dict(selectors=SELECT.replace('1..2','1..3'))])
def test_bad_mapping_changes_nothing(tmp_path, bad):
    d = load_document(write_xyz(tmp_path/'traj.xyz'))
    ref = read_cell_reference(input_file(tmp_path, **bad))
    with pytest.raises(ValueError, match='order differs|outside'):
        apply_cell_reference(d, ref)
    assert not d.cell_reference
    assert all(not f.cell.any() and 'fixed_axes' not in f.info for f in d.frames)


def test_external_coordinates_no_cell_and_edit_preservation(tmp_path):
    xyz = write_xyz(tmp_path/'traj.xyz')
    d = load_document(xyz)
    inp = input_file(tmp_path, cell='', coordinates='&TOPOLOGY\n COORD_FILE_NAME absent.xyz\n&END\n')
    ref = read_cell_reference(inp)
    apply_cell_reference(d, ref)
    check_frames(d)
    assert not d.frames[0].cell.any()
    assert 'trajectory order' in ' '.join(d.frames[0].info['constraint_notes'])
    d.frames[0].info.update(edited_constraints(d.frames[0], [1], False))
    apply_cell_reference(d, ref)
    assert d.frames[0].info['fixed_axes'][1] == [False]*3
    assert d.frames[1].info['fixed_axes'] == FLAGS
    assert d.calculation_results.steps[0].geometry.info['fixed_axes'] == FLAGS


@pytest.mark.parametrize('first', ['cell', 'input'])
def test_variable_cell_survives_input_link(tmp_path, first):
    d = load_document(write_xyz(tmp_path/'traj.xyz'))
    history = tmp_path/'md.cell'
    history.write_text('1 0 10 0 0 0 12 0 0 0 15\n2 1 11 0 0 0 12 0 0 0 15\n')
    inp = input_file(tmp_path, run='CELL_OPT')
    a, b = (history, inp) if first == 'cell' else (inp, history)
    apply_cell_reference(d, read_cell_reference(a))
    if first == 'input':
        assert not d.frames[0].cell.any() and d.cell_reference['missing_history']
        check_frames(d)
    apply_cell_reference(d, read_cell_reference(b))
    check_frames(d)
    assert d.cell_reference['path'] == str(history)
    assert d.cell_reference['input_constraints']['path'] == str(inp)
    for n, frame in enumerate(d.frames):
        np.testing.assert_array_equal(frame.cell, np.diag([10+n,12,15]))
        assert frame.pbc == (True,True,False)


def test_soft_restraint_does_not_inherit_previous_hard_mask(tmp_path):
    d = load_document(write_xyz(tmp_path/'traj.xyz'))
    apply_cell_reference(d, read_cell_reference(input_file(tmp_path)))
    check_frames(d)
    soft = '&FIXED_ATOMS\nLIST 1\n&RESTRAINT\nK 1\n&END\n&END\n'
    apply_cell_reference(d, read_cell_reference(input_file(tmp_path, selectors=soft)))
    assert all('fixed_axes' not in f.info for f in d.frames)
    assert 'soft restraint' in ' '.join(d.frames[0].info['constraint_notes'])
