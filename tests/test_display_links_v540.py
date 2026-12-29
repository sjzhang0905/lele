"""Regression checks for per-structure defaults, geometry edits and plot associations."""
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from lele.core import Document, Frame, Volume
from lele.formats import load_document
from test_periodic_fragment_ui_v171 import gui
from test_dos_v510 import pair
from test_binary_wavefunctions_v320 import write_wavecar


def test_persist_display_defaults_with_independent_cutoffs(gui,tmp_path):
    from lele.document_display import new_document_view
    from lele.overall_settings import save, read_defaults, location
    w = gui.window
    periodic = Document(tmp_path/'slab','test',[Frame(['O'],[[0,0,0]],np.eye(3),(True,True,False))])
    molecule = Document(tmp_path/'mol','test',[Frame(['O'],[[0,0,0]])])
    with patch.object(w, '_style_storage_path', return_value=tmp_path/'style.json'):
        assert new_document_view(periodic).options.bond_cutoff==.83
        assert new_document_view(molecule).options.bond_cutoff==.93
        density = Volume(np.arange(8.).reshape(2,2,2), np.zeros(3), np.eye(3), 'Density', 'e/Bohr³')
        potential = Volume(density.data, density.origin, density.voxel_vectors, 'ESP', 'V')
        periodic.volume, periodic.volumes = density, [density, potential]
        gui.attach(periodic.frames[0], volume=density)
        w.doc.volumes = [density, potential]
        o = w.render_options
        o.atom_scale, o.element_colors = .66, {'O':'#123456'}
        o.light_enabled = (False, True, True, False)
        o.volume_iso, o.volume_opacity = .0357,.61
        o.volume_surfaces = [dict(dataset=0, map_dataset=1, opacity=.27, value=.0041)]
        o.bond_cutoff = .78
        assert save(w)
        fresh = w._new_document_view(periodic, [dict(dataset=0,map_dataset=1,opacity=.5,value=.005)])
        assert fresh.options.bond_cutoff==.78 and fresh.options.element_colors=={'O':'#123456'}
        o = w._new_document_view(molecule).options
        assert o.light_enabled == (False, True, True, False)
        assert (o.atom_scale,o.bond_cutoff,o.volume_iso,o.volume_opacity)==(.66,.93,.0357,.61)
        assert fresh.options.volume_surfaces==[dict(dataset=0,map_dataset=1,opacity=.27,value=.005)]
        gui.attach(molecule.frames[0])
        w.render_options.bond_cutoff=.96
        assert save(w)
        settings=read_defaults(location(w))
        assert (settings['periodic']['cutoff'],settings['isolated']['cutoff'],settings['esp']['value'])==(.78,.96,.0041)
        from lele.overall_settings import saved_esp
        from ase.units import Bohr
        assert saved_esp(settings, 'value', 'e/Å³') == pytest.approx(.0041/Bohr**3)
        assert saved_esp(settings, 'value', 'source units') is None
        assert save(w,reset=True)
        assert w._new_document_view(periodic).options.bond_cutoff==.83


def test_dos_context_lifetime_and_plot_centers(gui,tmp_path):
    from lele.dos_workflow import associate
    from PySide6.QtTest import QTest
    w=gui.window
    w._add_document_tree(0,w.doc)
    old=w.doc
    dos,pos=pair(tmp_path)
    doc=load_document(pos)
    w._attach_loaded_document(doc)
    w.change_frame(0,switch_doc=0)
    texts=lambda menu: {a.text():a for a in menu.actions()}
    assert 'Associate DOS…' not in texts(w._loaded_file_menu(old))
    assert 'Density of states…' not in texts(w.analysis_menu)
    with patch('lele.dialog_policy.QFileDialog.getOpenFileName',return_value=(str(dos),'')):
        texts(w._loaded_file_menu(doc))['Associate DOS…'].trigger()
    d=w._analysis_windows[-1]
    assert w.doc is doc and d.dos_document is doc and len(d.curves)==1
    d.sites.setText('1');d.picker.shells['p'].click();d.add.click()
    assert 'p ' in d.centers.text() and d.plot.sigma.value()==1
    assert d.plot.width.value() == .8 and not d.plot.flags['fill'].isChecked()
    centers = d.centers.text()
    assert 'eV for this source' in d.plot.sigma_equivalent.text()
    d.plot.near_fermi();d.render()
    assert d.figure.axes[0].get_xlim()==(-6,4)
    legend=d.figure.axes[0].get_legend()
    assert not legend.get_in_layout() and legend._loc==1
    assert all('↑' not in t.get_text() and '↓' not in t.get_text() for t in legend.get_texts())
    d.plot.sigma.setValue(0);d.render()
    assert d.centers.text() == centers
    before=d.centers.text()
    d.figure.axes[-1].set_xlim(-1,0)
    assert before == d.centers.text()
    assert 'Full range' in before and 'Below Ef' in before
    assert 'p ' in d.centers.text()
    w.change_frame(0,switch_doc=0)
    d.locate_current()
    assert w.doc is doc and w.selection==[0]
    with patch('lele.dialog_policy.QMessageBox.warning') as warn:
        assert associate(w,doc,tmp_path/'bad-DOS',pos) is None
        warn.assert_called_once()
    assert d in w._analysis_windows
    d.close();QTest.qWait(10)
    texts(w._loaded_file_menu(doc))['Density of states…'].trigger()
    assert w._analysis_windows[-1].link.data.path==dos
    texts(w._loaded_file_menu(doc))['Detach DOS'].trigger()
    assert not w._analysis_windows and 'DOS' not in w._document_heading(doc)


def test_dos_gaussian_moments_and_raw_csv(tmp_path):
    import csv
    from lele.dos_moments import broaden, center, shell_densities
    from lele.dos_curves import Source, projection_curves, export_csv
    from lele.vasp_dos import read_dos_pair
    x=np.linspace(-3,3,601)
    v=np.zeros_like(x);v[300]=100.
    y=broaden(x,v,.15,'eV')
    assert y.max()<v.max() and np.sum(y)==pytest.approx(np.sum(v))
    np.testing.assert_allclose(y,broaden(x,v,15,'grid'),atol=1e-11)
    assert center(x,y,(-1.2,1.2))==pytest.approx(0,abs=1e-10)
    assert center(np.array([0,1]),np.array([0,1]),(0,.5))==pytest.approx(1/3)
    assert center(x,v,(1.5,2)) is None
    data=read_dos_pair(*pair(tmp_path))
    src=Source(data,'a')
    curves=projection_curves(src,[0,1],['px','dxz'])
    density=shell_densities(curves+curves,0,'grid')[src]
    c=curves[0];col=data.layout.orbitals.index('px')
    np.testing.assert_allclose(density['p'],data.projected[:2,col].sum(axis=(0,1)))
    src.mode='down'
    assert shell_densities(curves,0,'grid')[src]['p'][0]==pytest.approx(data.projected[:2,col,1,0].sum())
    src.mode='difference';assert shell_densities(curves,0,'grid')[src]=={}
    src.mode='mirror'
    f=tmp_path/'plot.csv'
    export_csv(f,curves,True,1,'grid')
    with f.open(encoding='utf-8-sig') as stream:
        line=next(csv.DictReader(stream))
    assert float(line[c.label+' up'])==c.raw[0,0] and float(line[c.label+' down'])==-c.raw[1,0]


def test_pdb_fixed_columns_and_angstrom(gui,tmp_path):
    from lele.esp_extrema import read_extrema_points
    from lele.esp_extrema_dialog import EspExtremaDialog
    file=tmp_path/'extrema.pdb'
    def line(record,num,xyz,value):
        return (f'{record:6s}{num:5d}  X   EXT A   1    '
                + ''.join(f'{c:8.3f}' for c in xyz)+f'{1.:6.2f}{value:6.2f}           X')
    file.write_text('REMARK extrema\n'+line('ATOM',1,[-100.12,-20.36,4.5],-32.56)+'\n'
                    +line('HETATM',2,[.34,.56,-.12],18.21)+'\nCONECT    1    2\nEND\n')
    a=read_extrema_points(file)
    np.testing.assert_allclose(a,[[-100.12,-20.36,4.5,-32.56],[.34,.56,-.12,18.21]])
    w=gui.window
    d=EspExtremaDialog(w.doc,'ESP','#112233',w)
    d.unit.setCurrentIndex(1);d.load_file(file)
    assert not d.unit.isEnabled() and d.unit.currentData()=='Å' and d.add_button.isEnabled()
    file.write_text('ATOM      3  X\n')
    d.load_file(file)
    assert d.rows is None and not d.add_button.isEnabled()


def test_pdb_remark_defines_extrema_with_repeated_serials(tmp_path):
    from lele.esp_extrema import read_extrema_file, make_extremum_labels
    path = tmp_path/'surf.PDB'
    header = 'REMARK   Unit of B-factor field (i.e. ESP) is eV\n'
    header += 'REMARK   Carbon: Surface maximum    Oxygen: surface minimum\n'
    records = ['HETATM    1  C   MOL A   1       0.000   0.100   0.200  1.00 -5.40           C',
               'HETATM    1  O   MOL A   1       0.200   0.100   0.000  1.00 -6.10           O']
    path.write_text(header + '\n'.join(records))
    rows, metadata = read_extrema_file(path)
    labels = make_extremum_labels(rows, 'Å', .4, '#123456', np.eye(3), np.eye(3), metadata)
    assert [(v.kind, v.text) for v in labels] == [('maximum', '-5.40 eV'), ('minimum', '-6.10 eV')]
    path.write_text('\n'.join(records))
    _, metadata = read_extrema_file(path)
    assert metadata.kinds == ('', '') and metadata.value_unit == ''


def test_centers_include_only_visible_shells_with_f(tmp_path):
    from lele.vasp_dos import read_dos_pair
    from lele.dos_curves import Source, projection_curves, total_curve
    from lele.dos_moments import shell_densities, describe_centers
    data = read_dos_pair(*pair(tmp_path, 2, 16))
    src = Source(data, 'test')
    curves = projection_curves(src, [0, 2], data.layout.orbitals, by_orbital='shell')
    for curve in curves:
        if curve.orbitals[0].startswith('d'):
            curve.visible = False
    shells = shell_densities([total_curve(src), *curves], 1, 'grid')
    assert set(shells[src]) == {'s','p','f'}
    assert 'f  ' in describe_centers(shells, True, (-1,1))


def test_swap_positions_and_random_direct_constraints_undo(gui):
    from lele.position_edits import apply, displaced_positions
    from lele.structure_edit_dialogs import AtomIndexDialog
    w=gui.window
    cell=np.array([[3.,0,0],[.8,3,0],[.2,.4,4.]])
    frame=Frame(['O','C','H'],[[0,0,0],[1,.1,0],[.3,1,.4]],cell,(True,)*3,
                info={'vasp_fixed_axes':[[True,False,True],[False]*3,[True]*3]})
    gui.attach(frame)
    gui.select([0,1])
    d=AtomIndexDialog(frame,0,[0,1],parent=w)
    d.swap_positions_button.click()
    assert d.operation=='swap_positions'
    initial=frame.positions.copy()
    assert apply(w,swap=(0,1))
    np.testing.assert_allclose(w.frame.positions,initial[[1,0,2]])
    assert w.frame.symbols==['O','C','H']
    w.undo_edit()
    np.testing.assert_allclose(w.frame.positions,initial)
    gui.select([0,1,2])
    assert w.random_displace_action.isEnabled()
    w.random_displace_action.trigger()
    delta=w.frame.positions-initial
    np.testing.assert_allclose(np.linalg.norm(delta,axis=1),[.05,.05,0])
    direct=delta@np.linalg.inv(cell)
    np.testing.assert_allclose(direct[0,[0,2]],0.,atol=1e-12)
    w.undo_edit()
    np.testing.assert_allclose(w.frame.positions,initial)
    subset=displaced_positions(w.frame,[1],np.random.default_rng(41))
    np.testing.assert_array_equal(subset[[0,2]],initial[[0,2]])


@pytest.mark.parametrize('name',['POSCAR','CONTCAR','cell.cif','input.inp'])
def test_standalone_wavecar_associate_geometry(gui,tmp_path,name):
    from lele.wavecar_structure import associate
    wave=tmp_path/'wave';wave.mkdir()
    doc=load_document(write_wavecar(wave/'WAVECAR'))
    assert not doc.frames
    path=tmp_path/name
    if name.endswith('.inp'):
        path.write_text('&GLOBAL\nPROJECT H\n&END GLOBAL\n&FORCE_EVAL\n&SUBSYS\n&CELL\nABC 1 1 1\nPERIODIC XYZ\n&END CELL\n&COORD\nH 0.25 0 0\n&END COORD\n&END SUBSYS\n&END FORCE_EVAL\n')
    elif name.endswith('.cif'):
        from ase import Atoms
        from ase.io import write
        write(path,Atoms('H',scaled_positions=[[.25,0,0]],cell=np.eye(3),pbc=True))
    else:
        path.write_text('H\n1\n1 0 0\n0 1 0\n0 0 1\nH\n1\nDirect\n.25 0 0\n')
    w=gui.window;w._add_document_tree(0,w.doc);w._attach_loaded_document(doc)
    with patch('lele.dialog_policy.QFileDialog.getOpenFileName',return_value=(str(path),'')):
        next(a for a in w._loaded_file_menu(doc).actions() if a.text()=='Associate periodic structure…').trigger()
    assert w.doc.wavecar is doc.wavecar and w.frame.symbols==['H']
    np.testing.assert_allclose(w.frame.positions,[[.25,0,0]])
    assert w.wavecar_generate.isEnabled()
    w.wavecar_generate.click()
    assert w.doc.volume is not None


def test_wavecar_rotated_cell_and_inconsistent_lattice(tmp_path):
    from lele.wavecar_structure import matching_frame
    from lele.binary_wavefunctions import inspect_wavecar
    wave=inspect_wavecar(write_wavecar(tmp_path/'WAVECAR'))
    cell=np.array([[0.,1,0],[-1,0,0],[0,0,1]])
    frame=Frame(['He'],[[0,.3,0]],cell,(True,)*3)
    doc=Document(tmp_path/'a.cif','CIF',[frame])
    np.testing.assert_allclose(matching_frame(wave,doc).positions,[[.3,0,0]],atol=1e-8)
    frame.cell[0]*=2
    with pytest.raises(ValueError,match='lattice'):
        matching_frame(wave,doc)

