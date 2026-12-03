"""Replica- and step-matched CP2K NEB with synthetic, distributable data."""
import csv
import zipfile

import numpy as np
import pytest
from ase.units import Hartree

from lele.cp2k_band_files import is_band_candidate
from lele.cp2k_neb import read_cp2k_neb
from lele.formats import load_document
from lele.neb_path import export_path_csv
from lele.output_text import LoadCancelled
from test_periodic_fragment_ui_v171 import gui

INPUT = """&GLOBAL
  PROJECT demo
  RUN_TYPE BAND
&END
&FORCE_EVAL
 &DFT
  CHARGE -1
  MULTIPLICITY 1
 &END
 &SUBSYS
  &CELL
   ABC 10 10 12
   PERIODIC XY
  &END
  &COORD
   O 1 0 0
   H 0 0 0
  &END
 &END
&END
&MOTION
 &BAND
  BAND_TYPE CI-NEB
  NUMBER_OF_REPLICA 3
  &OPTIMIZE_BAND
   OPTIMIZE_END_POINTS F
  &END
 &END
&END
"""


def write_run(folder, *, count=3, xyz_energy=False, constraints=False):
    text = INPUT.replace('NUMBER_OF_REPLICA 3', f'NUMBER_OF_REPLICA {count}')
    if constraints:
        text = text.replace('&MOTION', '&MOTION\n &CONSTRAINT\n &FIXED_ATOMS\n LIST 1\n'
                            ' COMPONENTS_TO_FIX Z\n &END\n &END')
    inp = folder / 'input'
    inp.write_text(text)
    for i in range(count, 0, -1):
        blocks, energies = [], []
        for step in (0, 4, 9):
            e = -20 + (step * .001 if i == 2 else -.01*i)
            extra = f', E = {e:.14f}' if xyz_energy else ''
            x = (9.75 + .5 * (i-1)) % 10
            blocks.append(f'2\ni = {step}{extra}\nO 1 2 0\nH {x} {step*.01} 0\n')
            energies.append(f' ** Replica Env Nr. : 0    Replica Band Nr. : {i} **\n'
                            f' ** Band  Step  Nr. : {step} **\n Total energy: -99.000\n'
                            f' ENERGY| Total FORCE_EVAL ( QS ) energy [a.u.]: {e:.14f}\n')
        (folder / f'demo-pos-Replica_nr_{i}-1.xyz').write_text(''.join(blocks))
        if not xyz_energy:
            (folder / f'demo-BAND{i}.out').write_text(''.join(energies))
    return inp


def pack(folder, extra=()):
    dest = folder / 'neb.zip'
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for p in sorted(folder.iterdir()):
            if p.is_file() and p != dest:
                archive.write(p, f'nested/{p.name}')
        for name in extra:
            archive.writestr(name, '')
    return dest


@pytest.mark.parametrize('kind', ['input', 'xyz', 'out', 'zip'])
def test_join_by_step_and_replica(kind, tmp_path):
    inp = write_run(tmp_path, constraints=True)
    out = tmp_path / 'demo-BAND2.out'
    xyz = tmp_path / 'demo-pos-Replica_nr_3-1.xyz'
    assert is_band_candidate(load_document(inp)) and is_band_candidate(load_document(xyz))
    assert load_document(xyz).frames[-1].info['trajectory_step'] == 9
    src = dict(input=inp, xyz=xyz, out=out, zip=pack(tmp_path))[kind]
    band = read_cp2k_neb(src)
    assert band.steps == (0, 4, 9)
    assert 'Endpoint optimization disabled' in band.note
    path = band.path()
    assert path.band_step == 9 and path.image_base == 1
    assert path.program == 'CP2K' and path.energy_label == 'CP2K FORCE_EVAL'
    np.testing.assert_allclose(path.relative_energies, np.array([0, .019, -.02])*Hartree)
    np.testing.assert_allclose(path.distances, [0., .5, 1.])
    np.testing.assert_allclose(path.positions[:, 1, 0], [9.75, 10.25, 10.75])
    assert path.forward_barrier == pytest.approx(.019*Hartree)
    assert path.reverse_barrier == pytest.approx(.039*Hartree)
    assert band.path(0).relative_energies[1] == pytest.approx(.01*Hartree)
    assert all(f.info['fixed_axes'] == [[False,False,True], [False]*3] for f in path.frames)
    assert all(f.pbc == (True,True,False) for f in path.frames)
    assert all(f.info['converter_charge'] == -1 and f.info['converter_mult'] == 1 for f in path.frames)
    export = tmp_path / 'path.csv'
    export_path_csv(path, export)
    with export.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    assert [r['replica'] for r in rows] == ['1', '2', '3']
    row = rows[1]
    assert row['band_step'] == '9' and row['source_frame_1based'] == '3'
    assert row['source_line'] == '9' and row['energy_line'] == '12'
    assert row['energy_Ha'] == out.read_text().split()[-1]
    assert row['energy_source'].endswith(out.name)
    if kind == 'zip':
        assert 'neb.zip!/nested/' in row['source']
        doc = load_document(src)
        assert doc.format_name == 'CP2K NEB path' and len(doc.frames) == 3
        assert 'neb.zip!/nested/input' in doc.cell_reference['input_constraints']['path']
        with pytest.raises(ValueError, match='exceeds 2 frames'):
            load_document(src, max_frames=2)
    path.frames[0].positions[1] = 42
    assert band.path().frames[0].positions[1,0] == pytest.approx(9.75)


def test_numeric_order_and_unrelated_files(tmp_path):
    inp = write_run(tmp_path, count=12)
    (tmp_path/'different-BAND2.out').write_text('ignored')
    (tmp_path/'different-pos-Replica_nr_2-1.xyz').write_text('ignored')
    (tmp_path/'other.inp').write_text(INPUT.replace('PROJECT demo', 'PROJECT another'))
    band = read_cp2k_neb(tmp_path/'demo-BAND2.out')
    assert band.steps == (0,4,9)
    assert [f.info['cp2k_neb_replica'] for f in band.path().frames] == list(range(1,13))
    assert all('fixed_axes' not in f.info for f in band.path().frames)
    assert band.reference['path'] == str(inp)


def test_sparse_and_truncated_steps_do_not_shift_other_replicas(tmp_path):
    inp = write_run(tmp_path)
    xyz = tmp_path / 'demo-pos-Replica_nr_1-1.xyz'
    xyz.write_text(''.join(xyz.read_text().splitlines(True)[4:])+'2\ni = 12\nO 1 2 0\n')
    out = tmp_path/'demo-BAND2.out'
    out.write_text(''.join(out.read_text().splitlines(True)[:-1]))
    band = read_cp2k_neb(inp)
    assert band.steps == (4,) and band.path().frame_indices == (0,1,1)
    assert 'Skipped 2 incomplete' in band.note and 'trailing' in band.note
    assert band.path().relative_energies[1] == pytest.approx(.014*Hartree)
    with pytest.raises(ValueError, match='incomplete'):
        band.path(9)


def test_all_xyz_energies_and_missing_input(tmp_path):
    inp = write_run(tmp_path, xyz_energy=True)
    inp.unlink()
    band = read_cp2k_neb(pack(tmp_path))
    path = band.path()
    assert 'No matching BAND input' in band.note and 'nonperiodic' in band.note
    assert path.energy_kind == 'CP2K XYZ E'
    assert path.frames[2].info['cp2k_neb_energy_line'] == 10
    assert path.frames[2].info['cp2k_neb_energy_source'] == path.sources[2]


@pytest.mark.parametrize('change, error', [
    ('missing-out', 'numbers differ'), ('missing-xyz', 'Missing replica'),
    ('missing-end', 'declares 3'), ('wrong-id', 'disagrees'), ('restart', 'restarts'),
    ('restart-xyz', 'restarts'), ('segment', 'suffixes'), ('count', 'declares 4'),
    ('ordinal', 'unnumbered'), ('elements', 'order differs'), ('no-steps', 'No complete'),
    ('unmatched', 'No complete'), ('double', 'multiple FORCE_EVAL'), ('units', 'Hartree'),
    ('ambiguous', 'More than one matching'), ('different-project', 'project name')])
def test_rejects_ambiguous_or_incompatible_inputs(tmp_path, change, error):
    inp = write_run(tmp_path)
    out = tmp_path / 'demo-BAND2.out'
    xyz = tmp_path / 'demo-pos-Replica_nr_2-1.xyz'
    if change == 'missing-out': out.unlink()
    elif change == 'missing-xyz': xyz.unlink()
    elif change == 'missing-end':
        (tmp_path/'demo-BAND3.out').unlink()
        (tmp_path/'demo-pos-Replica_nr_3-1.xyz').unlink()
    elif change == 'wrong-id': out.write_text(out.read_text().replace('Band Nr. : 2', 'Band Nr. : 3'))
    elif change == 'restart': out.write_text(out.read_text()*2)
    elif change == 'restart-xyz': xyz.write_text(xyz.read_text()*2)
    elif change == 'segment': xyz.rename(tmp_path/'demo-pos-Replica_nr_2-2.xyz')
    elif change == 'count': inp.write_text(INPUT.replace('REPLICA 3', 'REPLICA 4'))
    elif change == 'ordinal': xyz.write_text(xyz.read_text().replace('i =', 'ordinal'))
    elif change == 'elements': xyz.write_text(xyz.read_text().replace('O 1', 'Fe 1'))
    elif change == 'no-steps': out.write_text(out.read_text().replace('Band  Step', 'Other'))
    elif change == 'unmatched': xyz.write_text(xyz.read_text().replace('i = ', 'i = 1'))
    elif change == 'double': out.write_text(out.read_text()+out.read_text().splitlines(True)[-1])
    elif change == 'units': out.write_text(out.read_text().replace('[a.u.]', '[eV]'))
    elif change == 'ambiguous':
        (tmp_path/'duplicate.inp').write_text(INPUT)
        inp = xyz
    elif change == 'different-project': inp.write_text(INPUT.replace('PROJECT demo', 'PROJECT absent'))
    with pytest.raises(ValueError, match=error):
        read_cp2k_neb(inp)


@pytest.mark.parametrize('member, message', [
    ('../demo-BAND2.out', 'Unsafe'),
    ('another/demo-pos-Replica_nr_2-1.xyz', 'one CP2K'),
    ('nested/INPUT', 'Duplicate')])
def test_zip_member_scope(tmp_path, member, message):
    write_run(tmp_path)
    with pytest.raises(ValueError, match=message):
        load_document(pack(tmp_path, [member]))


def test_zip_budget_and_cancellation(tmp_path, monkeypatch):
    write_run(tmp_path)
    arc = pack(tmp_path)
    with pytest.raises(LoadCancelled):
        load_document(arc, cancelled=lambda: True)
    monkeypatch.setattr('lele.project_limits.available_bytes', lambda: 512)
    with pytest.raises(ValueError, match='budget'):
        load_document(arc)


def test_ui_curve_step_and_replicas_share_geometry(gui, tmp_path):
    w = gui.window
    w._add_document_tree(0, w.doc)
    write_run(tmp_path, constraints=True)
    arc = pack(tmp_path)
    w._open_path_now(arc)
    doc = w.doc
    assert w.frame_slider.maximum() == 3
    gui.select([1])
    menu = w._loaded_file_menu(doc)
    assert 'CP2K NEB path…' in [a.text() for a in menu.actions()]
    w.cp2k_neb_action.trigger()
    dialog = w._analysis_windows[-1]
    try:
        assert dialog.steps.currentText() == '9'
        assert dialog.atoms.text() == '2'
        assert dialog.table.item(2,0).text() == '3'
        assert dialog.open_replicas(index=2) is doc and w.frame_index == 2
        dialog.slider.setValue(1)
        assert dialog.path.band_step == 4
        dialog.coordinate.setCurrentIndex(1)
        np.testing.assert_array_equal(dialog.figure.axes[0].lines[0].get_xdata(), [1,2,3])
        dialog.figure.savefig(tmp_path/'path.svg')
        assert '<svg' in (tmp_path/'path.svg').read_text(encoding='utf-8')
        assert dialog._export_name('path.csv') == tmp_path/'cp2k_neb_step_4_path.csv'
        dialog.table.cellDoubleClicked.emit(1,0)
        assert w.doc is not doc and w.frame.info['cp2k_neb_replica'] == 2
        assert w.frame.info['cp2k_neb_step'] == 4 and w.frame.info['fixed_axes'][0][2]
        dialog.image_labels.setChecked(True)
        dialog.rebuild_caterpillar()
        assert dialog.caterpillar_frame.atom_appearance[3].label_text == '2:3'
        packet = dialog.send_to_main()
        assert packet.frames[0].info['neb_display_only'] and 'step-4' in packet.path.name
    finally:
        dialog.close()
