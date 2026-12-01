"""Preserve VASP type identity across import, editing, project save and POSCAR export."""
import numpy as np
import pytest

from lele.atom_clipboard import paste_atoms
from lele.atom_indices import reorder_atoms
from lele.core import Frame
from lele.formats import export_frame, load_document
from lele.project_file import load_project, save_project
from lele.render_options import RenderOptions
from lele.selection_geometry import delete_selected_atoms

CELL = '1\n10 0 0\n0 10 0\n0 0 10\n'
TYPES = 'Fe Fe O\n2 1 1\n'
COORDS = '0 0 0\n.2 0 0\n.4 0 0\n.6 0 0\n'
GROUPS = [('Fe', 2), ('Fe', 1), ('O', 1)]


def write_source(path):
    if path.name == 'OUTCAR':
        header = ('vasp.6.4.0\n TITEL = PAW Fe\n TITEL = PAW Fe_pv\n TITEL = PAW O\n'
                  ' ions per type = 2 1 1\n NIONS = 4\n IBRION = 0\n'
                  ' direct lattice vectors\n 10 0 0\n 0 10 0\n 0 0 10\n')
        coords = (' POSITION TOTAL-FORCE (eV/Angst)\n --------\n' +
                  ''.join(f' {i * 2} 0 0 0 0 0\n' for i in range(4)) + ' --------\n')
        text = header + coords * 2
    elif path.name == 'XDATCAR':
        text = 'Grouped\n' + CELL + TYPES + ''.join(
            f'Direct configuration= {i}\n' + COORDS for i in (1, 2))
    elif path.name == 'vasprun.xml':
        rows = ''.join(f'<rc><c>{s}</c><c>{i}</c></rc>' for s, i in
                       [('Fe', 1), ('Fe', 1), ('Fe', 2), ('O', 3)])
        types = ''.join(f'<rc><c>{n}</c><c>{s}</c></rc>' for s, n in GROUPS)
        basis = '<crystal><varray name="basis"><v>10 0 0</v><v>0 10 0</v><v>0 0 10</v></varray></crystal>'
        pos = '<varray name="positions">' + ''.join(f'<v>{v}</v>' for v in COORDS.splitlines()) + '</varray>'
        energy = '<energy><i name="e_fr_energy">-2</i><i name="e_0_energy">-2</i></energy>'
        step = f'<calculation><scstep>{energy}</scstep><structure>{basis}{pos}</structure>{energy}</calculation>'
        kpts = '<kpoints><varray name="kpointlist"><v>0 0 0</v></varray><varray name="weights"><v>1</v></varray></kpoints>'
        text = (f'<modeling>{kpts}<atominfo><array name="atoms"><set>{rows}</set></array>'
                f'<array name="atomtypes"><set>{types}</set></array></atominfo>'
                f'<structure name="initialpos">{basis}{pos}</structure>{step}{step}</modeling>')
    elif path.name == 'CHGCAR':
        text = 'Grouped\n' + CELL + TYPES + 'Direct\n' + COORDS + '\n2 2 2\n0 1 2 3 4 5 6 7\n'
    else:
        text = 'Fe Fe O\n' + CELL + (TYPES if path.name != 'POSCAR4' else '2 1 1 ! groups\n') + 'Direct\n' + COORDS
    path.write_text(text)
    return path


@pytest.mark.parametrize('name', ['POSCAR', 'POSCAR4', 'CONTCAR', 'CENTCAR', 'OUTCAR', 'XDATCAR', 'CHGCAR', 'vasprun.xml'])
def test_read_declared_types_and_write_direct_and_cartesian(tmp_path, name):
    document = load_document(write_source(tmp_path / name))
    assert document.frames
    if name in ('OUTCAR', 'XDATCAR', 'vasprun.xml'):
        assert len(document.frames) == 2
    for frame in document.frames:
        assert frame.info['poscar_groups'] == GROUPS
        for target in ('poscar-direct', 'poscar-cartesian'):
            output = tmp_path / 'POSCAR_export'
            export_frame(frame, output, target, grouping='input')
            new = load_document(output).frames[0]
            assert new.info['poscar_groups'] == GROUPS
            np.testing.assert_allclose(new.positions, frame.positions, atol=1e-12)


def test_match_input_after_paste_reorder_delete_and_project_reload(tmp_path):
    doc = load_document(write_source(tmp_path / 'CONTCAR'))
    frame = doc.frames[0]
    frame.info['vasp_fixed_axes'] = [[False] * 3, [True] * 3, [True, False, True], [False] * 3]
    paste_atoms(frame, Frame(['O', 'H'], [[0, 0, 0], [1, 0, 0]]), [7, 2, 0], .88)
    reorder_atoms(frame, [4, 2, 3, 1, 5, 0])
    delete_selected_atoms(frame, [5])
    state = {'documents': [{'document': doc, 'options': RenderOptions()}]}
    saved = save_project(tmp_path / 'edit.lele', state)
    restored = load_project(saved)['documents'][0]['document'].frames[0]
    output = tmp_path / 'POSCAR_grouped'
    export_frame(restored, output, 'poscar-cartesian', grouping='input')
    result = load_document(output).frames[0]
    assert result.info['poscar_groups'] == [('Fe', 1), ('Fe', 1), ('O', 1), ('O', 1), ('H', 1)]
    order = [3, 1, 2, 0, 4]
    np.testing.assert_allclose(result.positions, frame.positions[order], atol=1e-12)
    assert result.info['vasp_fixed_axes'] == [frame.info['vasp_fixed_axes'][i] for i in order]
