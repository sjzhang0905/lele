"""First-file performance safeguards and scientific equivalence."""
import builtins
from pathlib import Path
import threading
from unittest.mock import patch

import numpy as np
import pytest

from lele.formats import load_document, _frame_from_ase
from lele.simple_cif import simple_cif_frame
from lele.trajectory_io import _plain_xyz_info

P1 = """data_sample
_chemical_formula_sum 'C H O2'
_cell_length_a 6.16(2)
_cell_length_b 7.545
_cell_length_c 15.1
_cell_angle_alpha 77
_cell_angle_beta 89.3
_cell_angle_gamma 92
_symmetry_space_group_name_H-M 'P 1'
_space_group_IT_number 1
loop_
_space_group_symop_id
_space_group_symop_operation_xyz
1 'x, y, z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
C1 C .05 .12 .11 1
O1 O .2 .2 .07 1.
O2 O .165 .75 .34 1.000
H1 H .10(3) .2 .98 1
"""


def test_no_heavy_import_for_simple_cif_or_xyz(tmp_path):
    from lele.file_loading import load_for_view
    xyz = tmp_path/'title.xyz'
    path = tmp_path/'skew.cif'
    path.write_text(P1)
    original = builtins.__import__

    def guard(name, *args, **kwargs):
        if name.startswith(('ase.io', 'ase.spacegroup', 'scipy', 'ase.constraints')):
            raise AssertionError(name)
        return original(name, *args, **kwargs)

    with patch('builtins.__import__', guard):
        f = load_for_view(path).frames[0]
        assert f.symbols == ['C', 'O', 'O', 'H']
        for title in ('', 'Water molecule', 'mol.xyz (opt) / frame-01', '分子 1'):
            xyz.write_text('3\n'+title+'\nO 0 0 0\nH .96 0 0\nH -.24 .92 0\n', encoding='utf-8')
            assert load_for_view(xyz).frames[0].symbols == ['O', 'H', 'H']


@pytest.mark.parametrize('text', [P1, P1.replace('6.16(2)', '6.16').replace('77\n', '90\n'),
    P1.replace('C1 C .05 .12 .11', 'C1 C 1.25 -.1 0.0'),
    P1.replace('_atom_site_occupancy\n','').replace('.11 1\n','.11\n').replace('.07 1.\n','.07\n')
      .replace('.34 1.000\n','.34\n').replace('.98 1\n','.98\n'),
    P1.replace("_symmetry_space_group_name_H-M 'P 1'\n_space_group_IT_number 1\n",'')])
def test_cell_order_position_and_metadata_match_ase(tmp_path, text):
    from lele.cif_input import read_cif_atoms
    path = tmp_path/'crystal.cif'
    path.write_text(text)
    expected = _frame_from_ase(read_cif_atoms(path))
    fast = simple_cif_frame(path)
    assert fast and fast.symbols == expected.symbols and fast.pbc == expected.pbc
    assert fast.info == expected.info
    np.testing.assert_allclose(fast.cell, expected.cell, atol=1.e-13, rtol=0)
    np.testing.assert_allclose(fast.positions, expected.positions, atol=1.e-13, rtol=0)


@pytest.mark.parametrize('text', [
    P1.replace('P 1', 'P -1').replace('number 1','number 2'),
    P1.replace("'x, y, z'", "'x, y, z'\n2 '-x,-y,-z'"),
    P1.replace('.11 1\n','.11 0.4\n'),
    P1 + 'Fe1 Fe 1.05 .12 .11 1\n',
    P1 + P1.replace('data_sample','data_second'),
    P1.replace('_atom_site_fract_z','_atom_site_Cartn_z'),
    P1.replace('C1 C .05','C1 C ?'),
    P1.replace('_cell_length_a', '_cell_length_a 6\n_cell_length_a'),
    P1.replace('C1 C .05','C1\nC .05'),
    P1.replace("1 'x, y, z'", "1 'x, y, z'\n2 'z,x,y'"),
])
def test_ambiguous_cifs_go_to_full_reader(tmp_path, text):
    path = tmp_path/'special.cif'
    path.write_text(text)
    assert simple_cif_frame(path) is None


def test_multiblock_disorder_and_ase_extended_xyz_are_preserved(tmp_path):
    path = tmp_path/'two.cif'
    path.write_text(P1 + P1.replace('data_sample','data_second').replace('.11 1\n','.11 0.6\n')
                    + 'Fe1 Fe .05 .12 .11 0.4\n')
    f = load_document(path).frames[0]
    assert f.info['site_occupancies'][0] == {'C':.6, 'Fe':.4}
    path = tmp_path/'special.xyz'
    path.write_text('2\nLattice="5 0 0 0 7 0 0 0 9" Properties=species:S:1:pos:R:3 pbc="T T F"\n'
                    'H 0 0 0\nH .75 0 0\n')
    f = load_document(path).frames[0]
    np.testing.assert_array_equal(f.cell, np.diag([5,7,9]))
    assert tuple(f.pbc) == (True, True, False)


@pytest.mark.parametrize('title', ['  ', 'frame-17.xyz (CCSD/T)', 'abc, def...', 'CH3-NH2', 'H₂ 离子',
                                  'uid', 'water" one"', r'a\ b', '[a b]'])
def test_title_metadata_matches_reference(title):
    from ase.io.extxyz import key_val_str_to_dict
    expected = {str(k):str(v)[:180] for k,v in key_val_str_to_dict(title).items()
                if isinstance(v, (str, int, float, bool))}
    assert _plain_xyz_info(title) == expected


def test_no_stale_read_or_second_use(tmp_path):
    from lele.file_loading import FirstStructureRead
    path = tmp_path/'one.xyz'
    path.write_text('1\n\nH 0 0 0\n')
    first = FirstStructureRead(path)
    first.run()
    assert first.document is not None
    path.write_text('1\nedited\nH 0 0 1\n')
    assert first.take(path, lambda: False) is None
    first.run()
    assert first.take(path, lambda: False).frames[0].positions[0,2] == 1.
    assert first.take(path, lambda: False) is None


def test_startup_read_while_graphics_blocked_in_fifo_order(tmp_path):
    from PySide6.QtWidgets import QApplication
    from lele.app import LELEWindow
    from lele.file_loading import load_for_view
    from test_welcome_v092 import ControlledLoader, HeadlessCanvas
    from test_drop_loading_v357 import wait_for

    app = QApplication.instance() or QApplication(['LELE'])
    loader = ControlledLoader(auto_finish=False)
    first, second = (tmp_path/'z.xyz', tmp_path/'a.cif')
    first.write_text('1\n\nC 0 0 0\n')
    second.write_text(P1)
    reads = []
    def tracked(source, **kw):
        reads.append((Path(source).name, threading.get_ident()))
        return load_for_view(source, **kw)
    with patch('lele.app.get_backend_loader', return_value=loader), \
            patch('lele.interaction.InteractiveVTKView', HeadlessCanvas), \
            patch('lele.file_loading.load_for_view', side_effect=tracked):
        w = LELEWindow.desktop([str(first)])
        w._sync_corner_axes = lambda: None
        w.show()
        try:
            wait_for(lambda: w._first_structure_read is not None and w._first_structure_read.isFinished())
            assert w.doc is None and w.vtk is None
            assert [name for name, _ in reads] == [first.name]
            w.open_paths([second])
            loader.complete()
            wait_for(lambda:len(w.documents) == 2 and getattr(w, '_file_load_active', None) is None)
            assert [d.path for d in w.documents] == [first,second]
            assert [name for name, _ in reads] == [first.name, second.name]
            assert all(ident != threading.get_ident() for _, ident in reads)
            assert w._first_structure_read is None
            wait_for(lambda: not app._lele_file_loaders)
        finally:
            w.close()
            w.deleteLater()
