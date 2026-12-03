"""Physical POSCAR title records and the direct common-case reader."""
import numpy as np
import pytest
from ase.io import read

from lele.formats import load_document
from lele.legacy_converter import detect_format, looks_like_vasp_structure
from lele.poscar_input import simple_poscar

CELL = '3 0 0\n1 4 0\n0 1 5\n'
ATOMS = ('H H O\n1 1 1\nSelective dynamics\nDirect\n'
         '-0.1 .2 .3 F T F\n.45 0 .2 T T T\n.5 .5 .5 F F F\n')
POS = '\n1.0\n'+CELL+ATOMS


@pytest.mark.parametrize('name',['POSCAR','CONTCAR','POSCAR_slab','CONTCAR(3)','edited.txt','film.vasp'])
@pytest.mark.parametrize('title',['','  \t'])
def test_blank_header_keeps_flags_groups_and_coordinates(tmp_path, name, title):
    path = tmp_path/name
    path.write_bytes((title+POS).replace('\n','\r\n').encode())
    assert detect_format(path).kind == 'vasp_in'
    frame, = load_document(path).frames
    assert frame.symbols == ['H','H','O']
    np.testing.assert_allclose(frame.positions[0], [-.1, 1.1, 1.5])
    assert frame.info['poscar_groups'] == [('H',1),('H',1),('O',1)]
    assert frame.info['fixed_axes'] == [[True,False,True],[False]*3,[True]*3]
    assert frame.info['fixed_axes_basis'] == 'direct'


@pytest.mark.parametrize('scale,mode', [('1.9','D'), ('2.2','Cartesian'), ('1.3','K'),
                                        ('-120','Direct'), ('2 3 1','Cartesian')])
def test_fast_and_general_paths_agree_with_ase(tmp_path, scale, mode):
    path = tmp_path/'structure'
    path.write_text(('\n'+scale+'\n'+CELL+ATOMS).replace('Direct',mode))
    assert (simple_poscar(path) is None) == (scale in ('-120','2 3 1'))
    f = load_document(path).frames[0]
    reference = read(path, format='vasp')
    np.testing.assert_allclose(f.cell, reference.cell)
    np.testing.assert_allclose(f.positions, reference.positions)
    assert f.symbols == reference.get_chemical_symbols()
    assert f.info['vasp_fixed_axes'][0] == [True,False,True]


def test_vasp4_and_extra_records_fall_back(tmp_path):
    path = tmp_path/'saved_contcar'
    path.write_text('H O\n1\n'+CELL+'2 1\nC\n0 0 0\n1 0 0\n0 1 0\n')
    assert simple_poscar(path) is None
    assert load_document(path).frames[0].symbols == ['H', 'H', 'O']
    path.write_text(POS+'\n0 0 1\n0 1 0\n0 0 0\n')
    assert simple_poscar(path) is None
    assert load_document(path).frames[0].info['fixed_axes'][-1] == [True]*3
    assert not looks_like_vasp_structure('\nrandom\n'+CELL+ATOMS)


def test_structure_detection_runs_once(tmp_path, monkeypatch):
    from lele import legacy_converter
    path = tmp_path/'slab'
    path.write_text(POS)
    calls = []
    previous = legacy_converter.detect_format

    def count(*args, **kwargs):
        calls.append(1)
        return previous(*args, **kwargs)

    monkeypatch.setattr(legacy_converter, 'detect_format', count)
    assert load_document(path).frames[0].info['source_kind'] == 'vasp_in'
    assert len(calls)==1
