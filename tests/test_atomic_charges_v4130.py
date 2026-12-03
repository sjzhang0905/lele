"""Synthetic charge tables only. No calculation or licensed potential files."""
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from ase.units import Bohr

from lele.core import Frame, Document, atom_label_texts
from lele.atomic_charges import (BADER, DDEC, MULTIWFN, ROWS, META, prepare_charges, read_charge_table,
                                 charge_labels, describe_charges)
from lele.potential_valences import read_potcar
from lele.frame_information import frame_information
from test_periodic_fragment_ui_v171 import gui

ACF = (' # X Y Z CHARGE MIN DIST ATOMIC VOL\n----------------\n'
       '1 0 0 0 12.25 .91 11.\n2 2 0 0 6.75 .6 5.5\n'
       '----------------\nVACUUM CHARGE: 0.00\nNUMBER OF ELECTRONS: 19.0\n')
CHG='Nb 0 0 0 0.750D+0\nO 2 0 0 -0.75\n'
DDEC_TEXT='2\n\n'+CHG+'\nAtomic dipole moments\n1 Nb 12345\n2 O 12345\n'


def frame():
    return Frame(['Nb','O'], [[0,0,0],[2,0,0]], energy_ev=-7., info={'converter_charge':1})


def make(tmp_path, text, name='ACF.dat'):
    dest = tmp_path/name
    dest.write_text(text)
    return dest


def header(label, valence):
    element=label.partition('_')[0]
    return (f' VRHFIN = {element}:\n TITEL = PAW_PBE {label}\n'
            f' POMASS = 1; ZVAL = {valence}\n End of Dataset\n')


@pytest.mark.parametrize('method,text',[(DDEC,DDEC_TEXT),(MULTIWFN,CHG)])
def test_direct_net_charges_never_replace_document_charge(tmp_path,method,text):
    f = frame()
    f.info.update(prepare_charges(f,make(tmp_path,text),method,decimals=2))
    assert f.info['converter_charge']==1 and f.energy_ev==-7
    labels=atom_label_texts(f.symbols,'Charge',info=f.info)
    assert labels==['+0.75','-0.75']
    assert 'Σq +0.000000 e' in frame_information(Document(Path('test'),'XYZ',[f]),f).text


@pytest.mark.parametrize('kind', ['combined','separate','manual','population','all'])
def test_bader_quantity_requires_explicit_choice(tmp_path,kind):
    f = frame()
    acf = make(tmp_path,ACF)
    nb = header('Nb_sv','1.3D+1')
    oxygen = header('O','6.')
    opts = {'bader_mode': kind}
    result = ['+0.750','-0.750']
    if kind == 'combined':
        opts = {'potentials':[make(tmp_path,nb+oxygen,'POTCAR')]}
    elif kind == 'separate':
        opts = {'potentials':[make(tmp_path,oxygen,'POTCAR.O'), make(tmp_path,nb,'POTCAR.Nb')]}
    elif kind == 'manual':
        opts['manual'] = 'Nb = 13, O=6'
    elif kind == 'population':
        result = ['N=12.250','N=6.750']
    elif kind == 'all':
        result = ['+28.750','+1.250']
    data = prepare_charges(f,acf,BADER,**opts)
    assert charge_labels(f.symbols,data) == result
    assert 'POMASS' not in repr(data)
    if kind in ('separate','combined'):
        assert 'Nb_sv=13' in describe_charges(f.symbols,data)
    with pytest.raises(ValueError,match='matching POTCAR'):
        prepare_charges(f,acf,BADER)


def test_distinct_potentials_of_same_element_need_ordered_blocks(tmp_path):
    f=frame()
    f.symbols=['Nb','Nb']
    pot=make(tmp_path,header('Nb_sv','13')+header('Nb','5'),'POTCAR')
    acf=make(tmp_path,ACF)
    with pytest.raises(ValueError,match='Different ZVAL'):
        prepare_charges(f,acf,BADER,potentials=[pot])
    f.info.update(poscar_groups=[('Nb',1),('Nb',1)])
    data=prepare_charges(f,acf,BADER,potentials=[pot])
    assert charge_labels(f.symbols,data)==['+0.750','-1.750']
    with pytest.raises(ValueError,match='Missing ZVAL for O'):
        prepare_charges(frame(),acf,BADER,potentials=[pot])


def test_no_nuclear_charge_for_unknown_element(tmp_path):
    f = frame()
    f.symbols[0] = 'X'
    with pytest.raises(ValueError, match='Known elements'):
        prepare_charges(f, make(tmp_path, ACF), BADER, bader_mode='all')


def test_result_text_keeps_both_alignment_records(tmp_path):
    from types import SimpleNamespace
    f = frame()
    f.info.update(prepare_charges(f, make(tmp_path, CHG), MULTIWFN))
    f.info['plane_alignment'] = dict(rotation=np.eye(3), translation=np.zeros(3))
    info = frame_information(Document(Path('test'), 'XYZ', [f]), f,
                             alignment=SimpleNamespace(reference_index=0, indices=[0, 1]))
    assert 'Last plane alignment' in info.text and 'Display alignment' in info.text
    assert 'Σq +0.000000' in info.text


@pytest.mark.parametrize('content', [header('Nb_sv','nan'), 'VRHFIN =O:\n', 'ZVAL = 3\n',
                                     header('O','0'), header('O','6').replace('VRHFIN = O', 'VRHFIN = H')])
def test_invalid_potentials_fail_before_use(tmp_path, content):
    with pytest.raises(ValueError):
        read_potcar(make(tmp_path, content, 'POTCAR'))


@pytest.mark.parametrize('method,text', [
    (MULTIWFN,CHG.replace('Nb','Fe')), (MULTIWFN,CHG+'H 0 0 0 .1\n'),
    (DDEC,DDEC_TEXT.replace('2\n','3\n',1)), (DDEC,'2\nheader\nO 1 2 3 0.1\n'),
    (MULTIWFN,CHG.replace('-0.75','NaN')), (MULTIWFN,'O 1 2 3\n'),
    (BADER, ACF.replace('2 2 0','1 2 0')), (BADER,ACF.replace('12.25','-12.25')),
    (BADER,ACF.replace('CHARGE MIN','SPIN MIN')), (MULTIWFN,ACF)])
def test_malformed_or_mismatched_data_are_rejected_even_in_index_mode(tmp_path,method,text):
    f = frame()
    with pytest.raises(ValueError):
        prepare_charges(f,make(tmp_path,text),method,bader_mode='population',matching='index')
    assert ROWS not in f.info


def test_periodic_images_partial_periodicity_and_match_override(tmp_path):
    f=frame()
    f.cell=np.array([[5.,0,0],[2,6,0],[0,0,0]])
    f.pbc=(True,True,False)
    path=make(tmp_path,CHG.replace('O 2 0 0','O 9 6 0'))
    assert prepare_charges(f,path,MULTIWFN)[ROWS][1]==['O',-.75]
    path.write_text(CHG.replace('O 2 0 0','O 2 0 .04'))
    with pytest.raises(ValueError,match='Atom 2 differs'):
        prepare_charges(f,path,MULTIWFN)
    assert prepare_charges(f,path,MULTIWFN,matching='index')[META]['matching']=='index'
    path.write_text(CHG.replace('O 2 0 0',f'O {2/Bohr:.6f} 0 0'))
    assert prepare_charges(f,path,MULTIWFN,matching='bohr')[ROWS][1]==['O',-.75]


def test_charge_order_follows_edits_and_new_atoms_are_unlabelled(tmp_path):
    from lele.atom_clipboard import paste_atoms
    from lele.atom_indices import reorder_atoms
    from lele.selection_geometry import delete_selected_atoms
    f = frame()
    data = prepare_charges(f,make(tmp_path,CHG),MULTIWFN)
    f.info.update(data)
    original = f.clone()
    reorder_atoms(f,[1,0])
    paste_atoms(f,Frame(['H'],[[0,0,0]]),[4,0,0])
    delete_selected_atoms(f,[1])
    assert charge_labels(f.symbols, f.info) == ['-0.750','']
    assert charge_labels(original.symbols,original.info)==['+0.750','-0.750']
    f.symbols[0] = 'Fe'
    assert charge_labels(f.symbols, f.info) == ['', '']


def test_context_action_controls_preview_history_and_project(gui,tmp_path):
    from lele.atom_appearance import AtomAppearance
    from lele.charge_dialog import ChargeDialog
    from lele.project_file import save_project, load_project
    w=gui.window
    f=frame()
    doc=Document(tmp_path/'original.xyz','XYZ',[f])
    w._attach_loaded_document(doc)
    w.label_combo.setCurrentText('Index (1..N)')
    f.atom_appearance[0]=AtomAppearance(label_mode='None',color='#992211')
    pot=make(tmp_path,header('Nb_sv','13')+header('O','6'),'POTCAR')
    acf=make(tmp_path,ACF)
    def select(dialog):
        dialog.filename.setText(str(acf))
        dialog.apply_button.click()
        assert 'POTCAR' in dialog.summary.text() and META not in f.info
        with patch('lele.charge_dialog.QFileDialog.getOpenFileNames',return_value=([str(pot)],'')):
            dialog._browse_potcar()
        dialog.preview_button.click()
        assert 'Σq +0.000000' in dialog.summary.text() and META not in f.info
        dialog.apply_button.click()
        return dialog.result()
    menu=w._loaded_file_menu(doc)
    with patch.object(ChargeDialog,'exec',select):
        next(a for a in menu.actions() if a.text()=='Associate atomic charges…').trigger()
    def labels():
        return [a.GetInput() for a in w.renderer._label_actors]
    assert labels()==['+0.750','-0.750'] and w.label_combo.currentText()=='Charge'
    assert w.frame.atom_appearance[0].color=='#992211'
    assert w.frame.energy_ev==-7. and w.frame.info['converter_charge']==1
    w.undo_edit()
    assert META not in w.frame.info and w.label_combo.currentText()=='Index (1..N)'
    assert w.frame.atom_appearance[0].label_mode=='None'
    w.redo_edit()
    assert labels()==['+0.750','-0.750']
    scene=tmp_path/'saved.lele'
    save_project(scene,dict(documents=[dict(document=doc,options=w.render_options,frame_index=0)],current_document=0))
    acf.unlink()
    pot.unlink()
    saved=load_project(scene)['documents'][0]
    assert saved['options'].labels=='Charge'
    f=saved['document'].frames[0]
    assert charge_labels(f.symbols, f.info)==labels()
    w.label_combo.setCurrentText('None')
    assert not labels()
    gui.select([1])
    combo=w.atom_panel.label_combo
    combo.setCurrentIndex(combo.findData('Charge'))
    assert labels()==['-0.750']


def test_static_opt_in_and_inactive_document(gui,tmp_path):
    from lele.charge_workflow import apply_charges
    w=gui.window
    first, last = frame(), frame()
    doc = Document(tmp_path/'frames.xyz', 'XYZ', [first, last])
    w._attach_loaded_document(doc)
    info = prepare_charges(first,make(tmp_path,CHG),MULTIWFN)
    w._attach_loaded_document(Document(tmp_path/'other.xyz','XYZ',[frame()]))
    apply_charges(w,doc,0,info)
    assert w.doc is doc and META in first.info and META not in last.info
    w.change_frame(1)
    assert len(w.renderer._label_actors)==0
    last.symbols[1]='F'
    with pytest.raises(ValueError,match='frame 2'):
        apply_charges(w,doc,0,info,all_frames=True)
    assert META not in last.info
    last.symbols[1]='O'
    last.positions[1,0]+=1.
    apply_charges(w,doc,0,info,all_frames=True)
    assert first.info[ROWS] is last.info[ROWS]
    w.change_frame(1)
    assert 'static' in w.info_view.toPlainText()
    assert len(w.renderer._label_actors)==2
    w.undo_edit()
    assert META in first.info and META not in last.info
    w.redo_edit()
    assert META in last.info


def test_boundary_copies_use_source_labels(gui, tmp_path):
    from lele.charge_workflow import apply_charges
    w=gui.window
    f=frame()
    f.pbc=(True,True,True)
    f.cell=np.eye(3)*6
    doc=Document(tmp_path/'POSCAR','VASP POSCAR',[f])
    w._attach_loaded_document(doc)
    data=prepare_charges(f,make(tmp_path,CHG),MULTIWFN)
    apply_charges(w,doc,0,data)
    view=w.renderer.boundary_display
    assert len(w.renderer.label_indices)>2
    for i,actor in zip(w.renderer.label_indices,w.renderer._label_actors):
        assert actor.GetInput()==['+0.750','-0.750'][view.source_indices[i]]


@pytest.mark.parametrize('change_source', [True, False])
def test_modeless_acceptance_precedes_document_switch(gui, tmp_path, change_source):
    from PySide6.QtCore import QTimer
    from lele.charge_dialog import ChargeDialog
    from lele.charge_workflow import associate_charges
    w = gui.window
    first = Document(tmp_path/'one.xyz', 'XYZ', [frame()])
    other = Document(tmp_path/'two.xyz', 'XYZ', [frame()])
    w._attach_loaded_document(first)
    w._attach_loaded_document(other)
    file = make(tmp_path, CHG, 'data.chg')
    real_exec = ChargeDialog.exec

    def enter(dlg):
        def submit():
            dlg.filename.setText(str(file))
            if change_source:
                other.frames[0].positions[0, 0] += .5
            dlg.apply_button.click()
            if dlg.isVisible():
                dlg.reject()
        QTimer.singleShot(0, submit)
        return real_exec(dlg)

    with patch.object(ChargeDialog, 'exec', enter), patch('lele.dialog_policy.QMessageBox.information'):
        accepted = associate_charges(w, first)
    assert accepted == (not change_source)
    assert (META in first.frames[0].info) == accepted
    assert META not in other.frames[0].info
    assert w.doc is (first if accepted else other)
