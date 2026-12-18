"""Screen picking and atomic selection with the real LELE window."""
from unittest.mock import patch

import numpy as np
import pytest

from lele.band_workflow import choose_bands, show_bands
from lele.formats import load_document
from lele.atom_indices import reorder_atoms
from test_band_structure_v530 import FILES, INPUTS, spins
from test_periodic_fragment_ui_v171 import gui


def prepare(gui):
    w = gui.window
    w._add_document_tree(0,w.doc)
    old = w.doc
    doc = load_document(FILES/'POSCAR')
    w._attach_loaded_document(doc)
    return w,old,doc


def actions(menu):
    return {a.text():a for a in menu.actions()}


def click(gui, dialog, state):
    from matplotlib.backend_bases import MouseEvent
    gui.app.processEvents()
    dialog.render()
    dialog.canvas.draw()
    xy = (dialog.data.path.x[state[1]],dialog.data.energies[state]-dialog.offset)
    x,y = dialog.ax.transData.transform(xy)
    event = MouseEvent('button_press_event',dialog.canvas,x,y,button=1)
    dialog.canvas.callbacks.process('button_press_event',event)


def test_vasp_only_menu_and_modeless_association(gui):
    w,old,doc = prepare(gui)
    w.change_frame(0,switch_doc=0)
    from lele.band_source_dialog import BandSources
    title = 'Associate band structure…'
    assert title not in actions(w.analysis_menu)
    assert title not in actions(w._loaded_file_menu(old))
    menu = w._loaded_file_menu(doc)
    def enter(form):
        assert not form.value.text() and not form.paths['outcar'].isEnabled()
        form.value.setText('5.0')
        form.collect()
        assert set(form.paths) == {'kpoints', 'procar', 'outcar'}
        assert form.inputs == {k:v for k,v in INPUTS.items() if k != 'poscar'} | {'fermi':5.}
        return 1
    with patch.object(BandSources,'exec',enter):
        actions(menu)[title].trigger()
    d = w._analysis_windows[-1]
    assert w.doc is doc and d._lele_document is doc and not d.isModal()
    assert 'Bands' in w._document_heading(doc)
    assert show_bands(w,doc) is d
    d.close()
    assert show_bands(w,doc).data.fermi==5
    menu = w._loaded_file_menu(doc)
    actions(menu)['Detach band structure'].trigger()
    assert not w._analysis_windows and 'Bands' not in w._document_heading(doc)


def test_source_rejects_nonfinite_and_requires_explicit_mesh(gui):
    w,_,doc = prepare(gui)
    from lele.band_source_dialog import BandSources
    form = BandSources(w,doc,0)
    with patch('lele.dialog_policy.QMessageBox.warning') as warn:
        form.value.setText('nan')
        form.collect()
        form.method.setCurrentIndex(1)
        form.collect()
        assert warn.call_count==2 and form.inputs is None
    form.paths['outcar'].setText(str(FILES/'OUTCAR.example'))
    form.collect()
    assert 'fermi' not in form.inputs and 'outcar' in form.inputs


def test_crossing_sites_zoom_and_combined_mode(gui):
    from PySide6.QtTest import QTest
    w,_,doc = prepare(gui)
    d = choose_bands(w,doc,INPUTS | {'fermi':5.})
    d.ax.set_ylim((-2,3))
    click(gui,d,d.gap.c)
    assert set(h[2] for h in d.hits)=={1,2}
    for band,atom in ((1,1),(2,0)):
        index = next(i for i,h in enumerate(d.hits) if h[2]==band)
        d.nearby.setCurrentIndex(index)
        d.nearby.activated.emit(index)
        assert w.selection==[atom]
    d.group.setChecked(True)
    assert w.selection==[0,1]
    d.render()
    assert d.weights is None and d.state is not None
    d.ef_line.setChecked(False)
    d.render()
    assert d.weights is None and w.selection==[0,1]
    np.testing.assert_allclose(d.ax.get_ylim(),(-2,3))
    d.group.setChecked(False)
    d.clear_pick()
    w.select_named_fragment([1])
    QTest.qWait(120)
    assert d.selected==(1,) and d.weights[0,2,1]==pytest.approx(.90)
    w.select_named_fragment([])
    QTest.qWait(120)
    assert d.weights is None
    d.orb._set(d.orb.checks.values(),False)
    d.orb.checks['pz'].setChecked(True)
    QTest.qWait(120)
    assert d.weights[0,2,1]==pytest.approx(.90)


def test_failed_replacement_edits_switching_and_unload(gui,tmp_path):
    w,old,doc = prepare(gui)
    d = choose_bands(w,doc,INPUTS)
    assert d.style.zero=='vbm' and not d.ef_line.isChecked()
    d.cbutton.click()
    d.render()
    assert w.selection==[1]
    w.change_frame(0,switch_doc=0)
    saved = w.selection[:]
    d.render()
    d.apply_state()
    assert w.selection==saved and d.selected==(1,) and 'paused' in d.context.text()
    with patch('lele.dialog_policy.QMessageBox.warning') as warn:
        assert choose_bands(w,doc,INPUTS | {'procar':tmp_path/'missing'}) is None
        warn.assert_called_once()
    assert d in w._analysis_windows and w.doc is old
    d.show_structure()
    reorder_atoms(w.frame,[1,0])
    w.frame.positions[0] += w.frame.cell[0]
    d.apply_state()
    assert w.selection==[0]
    w.frame.positions[0,0] += .04
    d.vbutton.click()
    d.render()
    assert w.selection==[0] and 'Geometry changed' in d.context.text()
    w.frame.positions[0,0] -= .04
    d.apply_state()
    assert w.selection==[0,1]
    w._unload_document(doc)
    assert not w._analysis_windows


def test_channels_csv_and_empty_occupation_reference(gui,tmp_path):
    w,_,doc = prepare(gui)
    d = choose_bands(w,doc,INPUTS | {'procar':spins(tmp_path), 'outcar':FILES/'OUTCAR.example'})
    assert d.gap.value==1
    d.spin.setCurrentIndex(1)
    d.cbutton.click()
    assert d.gap.value==2 and d.state[0]==0
    d.spin.setCurrentIndex(2)
    assert d.state is None and d.gap.value==1
    d.cbutton.click()
    dst = tmp_path/'samples.csv'
    with patch('lele.dialog_policy.QFileDialog.getSaveFileName',return_value=(str(dst),'CSV')):
        d.csv()
    rows = dst.read_text(encoding='utf-8-sig').splitlines()
    assert len(rows)==19 and rows[1].startswith('↓,')
    d.zero.setCurrentIndex(1)
    assert d.offset==4
    d.data.occupations[:,0,0]=.3
    d.channel_changed()
    d.render()
    assert d.style.zero=='raw' and d.gap.v is None and not d.vbutton.isEnabled()
