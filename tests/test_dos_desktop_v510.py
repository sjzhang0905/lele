"""Exercise the real nonmodal dialog, host selections and source switching."""
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PySide6.QtCore import Qt

from lele.atom_indices import reorder_atoms
from test_dos_v510 import pair
from test_periodic_fragment_ui_v171 import gui


@pytest.fixture
def dos(gui):
    w = gui.window
    assert all(a.text() != 'Density of states…' for a in w.analysis_menu.actions())
    dlg = w.show_density_of_states()
    assert not dlg.isModal()
    try:
        yield dlg
    finally:
        dlg.close()
        gui.app.processEvents()


def test_paired_open_and_resolved_orbitals(gui, dos, tmp_path):
    file, _ = pair(tmp_path)
    dos.open_pair(file)
    assert len(dos.curves) == 1 and dos.curves[0].label == 'Total DOS'
    assert '0.250000' in dos.info.text()
    dos.sites.setText('Fe')
    dos.picker.shells['p'].click()
    assert dos.picker.keys() == ('px','py','pz')
    dos.picker.checks['dxz'].click()
    dos.picker.checks['dyz'].click()
    assert dos.picker.shells['d'].checkState() == Qt.CheckState.PartiallyChecked
    dos.add.click()
    assert [c.orbitals for c in dos.curves[1:]] == [('px',), ('py',), ('pz',), ('dxz',), ('dyz',)]
    assert len(dos.figure.axes) == 2
    assert dos.curves[-1].raw[0,0] != dos.curves[-2].raw[0,0]
    dos.plot.arrangement.setCurrentIndex(1)
    dos.render()
    assert len(dos.figure.axes) == 1
    dos.items.setCurrentRow(2)
    dos.items.item(2).setText('Custom · py')
    dos.panel.setValue(3)
    dos.render()
    assert len(dos.figure.axes) == 3 and dos.curves[2].label == 'Custom · py'
    dos.items.item(2).setCheckState(Qt.CheckState.Unchecked)
    dos.render()
    assert len(dos.figure.axes) == 2
    dos.visibility(False)
    assert not dos.csv.isEnabled()
    dos.visibility(True)
    dos.plot.limits['X'][0].setText('nan')
    dos.render()
    assert not dos.save.isEnabled() and 'both X' in dos.message.text()
    dos.plot.near_fermi()
    dos.render()
    assert dos.save.isEnabled() and dos.figure.axes[0].get_xlim() == (-6,4)
    dos.items.setCurrentRow(2)
    dos.remove_curves()
    assert len(dos.curves) == 5
    with patch('lele.dos_dialog.QFileDialog.getSaveFileName', return_value=(str(tmp_path/'data'), '')):
        dos.save_data()
    assert (tmp_path/'data.csv').is_file()


def test_canvas_roundtrip_guards_reorders_and_edits(gui, dos, tmp_path):
    w = gui.window
    dos.open_pair(*pair(tmp_path))
    dos.use_canvas()
    assert 'matching POSCAR' in dos.message.text()
    dos.show_poscar()
    assert w.frame.symbols == ['Fe','Fe','O']
    gui.select([1])
    dos.use_canvas()
    assert dos.sites.text() == '2'
    dos.picker.checks['dyz'].click()
    dos.add_projections()
    c = dos.curves[-1]
    assert c.atoms == (1,)
    reorder_atoms(w.frame, [1,0,2])
    artist = next(k for k,v in dos.artists.items() if v is c)
    dos.on_pick(SimpleNamespace(artist=artist, mouseevent=SimpleNamespace(button=1)))
    assert w.selection == [0]
    dos.use_canvas()
    assert dos.sites.text() == '2'
    old = w.doc
    w.delete_selected_atoms()
    gui.select([1])
    dos.use_canvas()
    assert 'matching POSCAR' in dos.message.text() and dos.sites.text() == '2'
    dos.locate_current()
    assert w.doc is not old and len(old.frames[0].symbols) == 2 and w.selection == [1]
    assert c.atoms == (1,)


def test_multiple_grids_and_bad_pair_keeps_existing_curves(gui, dos, tmp_path):
    dos.open_pair(*pair(tmp_path/'a'))
    dos.shift.setValue(1.5)
    dos.open_pair(*pair(tmp_path/'b',nch=1,norb=3,n=7))
    assert len(dos.sources) == 2 and dos.shift.value() == 0
    assert 'px' not in dos.picker.checks and 'LORBIT = 11' in dos.info.text()
    dos.source_box.setCurrentIndex(0)
    assert dos.shift.value() == 1.5 and 'px' in dos.picker.checks
    with patch('lele.dos_dialog.QMessageBox.warning') as warn:
        dos.open_pair(tmp_path/'missing', tmp_path/'no')
        warn.assert_called_once()
    assert [len(c.raw[0]) for c in dos.curves] == [5,7]
    dos.unload()
    assert len(dos.curves) == 1 and dos.source().name == '#2'
    dos.unload()
    assert not dos.curves and not dos.tabs.isEnabled()
    dos.open_pair(*pair(tmp_path/'c',norb=0))
    assert not dos.projection.isEnabled() and dos.picker is None
    assert dos.csv.isEnabled() and 'only' in dos.info.text()


def test_ambiguous_cancel_and_select(gui, dos, tmp_path):
    files = pair(tmp_path,2,4)
    with patch('lele.dos_dialog.QInputDialog.getItem', return_value=('',False)):
        dos.open_pair(*files)
    assert not dos.sources
    with patch('lele.dos_dialog.QInputDialog.getItem',
               side_effect=lambda parent,title,msg,choices,*args: (choices[0],True)):
        dos.open_pair(*files)
    assert dos.picker.keys() == () and set(dos.picker.checks) == {'s','px','py','pz'}
