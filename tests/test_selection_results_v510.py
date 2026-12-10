from copy import deepcopy

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lele.atomic_charges import BADER, DDEC, MULTIWFN, prepare_charges, META, ROWS, selected_charges
from lele.charge_workflow import apply_charges
from lele.core import Frame
from lele.selection_panel import selection_plain_text
from test_atomic_charges_v4130 import frame, CHG, DDEC_TEXT, ACF
from test_periodic_fragment_ui_v171 import gui


def test_summary_click_copies_fresh_complete_line(gui):
    w = gui.window
    gui.attach(Frame(['O','H','H'], [[0,0,0],[1,0,0],[0,1.2,0]]))
    box = w.show_bond_statistics()
    try:
        gui.app.processEvents()
        QTest.mouseClick(box.summary, Qt.MouseButton.LeftButton)
        text = gui.app.clipboard().text()
        assert text == box.summary.text()
        assert all(k in text for k in ('2 bonds', 'Min', 'Max', 'Mean', 'Median', 'Population SD', 'Å'))
        box.high.setValue(1.1)
        QTest.mouseClick(box.summary, Qt.MouseButton.LeftButton)
        assert '1 bond ·' in gui.app.clipboard().text()
        box.high.setValue(.1)
        QTest.keyClick(box.summary, Qt.Key.Key_Space)
        assert '0 bonds' in gui.app.clipboard().text()
    finally:
        box.close()


@pytest.mark.parametrize('kind,content', [(MULTIWFN,CHG), (DDEC,DDEC_TEXT), (BADER,ACF)])
def test_associated_selection_is_unique_and_follows_history(gui, tmp_path, kind, content):
    w = gui.window
    source = frame()
    gui.attach(source, second_frame=source.clone())
    path = tmp_path/'charges'
    path.write_text(content)
    assignment = prepare_charges(source, path, kind, bader_mode='manual', manual='Nb = 13, O=6')
    gui.select([1])
    apply_charges(w, w.doc, 0, assignment)
    panel = w.selection_panel
    assert panel.model.headers == ['Index', 'Element', 'Charge (e)']
    assert 'Sum -0.750000 e · Mean -0.750000 e' == panel.note_label.text()
    w.undo_edit()
    assert 'Cartesian X' in panel.model.headers
    w.redo_edit()
    gui.select([1, 0])
    assert panel.model.indices == [0, 1]
    assert ['2', 'O', '-0.750000'] == selection_plain_text(panel.model).splitlines()[-1].split()
    assert 'Sum 0.000000 e · Mean 0.000000 e' == panel.note_label.text()
    w.change_frame(1)
    assert 'Cartesian X' in panel.model.headers
    w.change_frame(0)
    assert 'Charge (e)' in panel.model.headers
    gui.select([0])
    w.delete_selected_atoms()
    gui.select([0])
    assert selection_plain_text(panel.model).splitlines()[-1].split() == ['1', 'O', '-0.750000']
    w.clear_selection()
    assert not panel.model.rows and not panel.note_label.text()


def test_charges_partial_precision_mixed_and_population(gui):
    f = Frame(['Fe','H','O'], [[0,0,0],[1,0,0],[0,1,0]],
              info={'site_occupancies':[{'Fe':.8,'Ni':.2},{'H':1.},{'O':1.}],
                    META:{'quantity':'charge','decimals':3},
                    ROWS:[['Fe',.0000004],['H',.0000004],['N',100]]})
    panel = gui.window.selection_panel
    panel.set_frame(f, [0,0,1,2])
    assert len(panel.model.rows) == 3 and 'Fe/Ni' in selection_plain_text(panel.model)
    assert 'Sum +0.000001 e' in panel.note_label.text() and '2/3 assigned' in panel.note_label.text()
    assert selected_charges(f,[2]).summary == 'Sum — · Mean — · 0/1 assigned'
    f.info[META]['quantity'] = 'population'
    f.info[ROWS] = [['Fe',6.1],None,['O',4.9]]
    panel.set_frame(f, [0,2])
    assert panel.model.headers[-1] == 'Population (electrons)'
    assert '11.000000 electrons · Mean 5.500000 electrons' in panel.note_label.text()


def test_delete_retains_two_layers_esp_mapping_and_project(gui, tmp_path):
    from test_field_mapping_v340 import analytic_pair, options
    from lele.project_file import load_project, save_project
    from lele.field_actions import select_field
    w = gui.window
    data = analytic_pair()
    gui.attach(Frame(['H','O','H'], [[0,0,0],[1.,0,0],[1.,1.,0]]), volume=data.volume)
    w.doc.volumes = list(data.volumes)
    layers = options().volume_surfaces
    layers.append(dict(dataset=1, value=.1, color='#3575ff', opacity=.4, style='Surface', visible=True))
    w.render_options.volume_surfaces = deepcopy(layers)
    select_field(w.doc, 1)
    gui.select([0,2])
    actors = w.renderer.field_actors
    bounds = [a.GetBounds() for a in actors]
    assert len(bounds) == 2 and len(w.renderer.field_scalar_bars) == 1
    w.delete_selected_atoms()
    assert w.frame.symbols == ['O']
    assert w.doc.volume is data.volumes[1]
    assert 'not recalculated' in w.field_note.text()
    assert len(w.renderer.field_scalar_bars) == 1
    np.testing.assert_allclose([a.GetBounds() for a in w.renderer.field_actors], bounds)
    assert w.render_options.volume_surfaces == layers
    w.undo_edit()
    assert len(w.frame.symbols) == 3 and 'not recalculated' not in w.field_note.text()
    w.redo_edit()
    assert w.frame.symbols == ['O'] and w.doc.volume is data.volumes[1]
    path = tmp_path/'after-delete.lele'
    state = dict(documents=[dict(document=w.doc, options=w.render_options, frame_index=0)],
                 current_document=0, selection=[])
    save_project(path, state)
    restored = load_project(path)['documents'][0]
    doc = restored['document']
    assert doc.volume is doc.volumes[1] and doc.frames[0].info['field_atoms_deleted']
    for old, new in zip(data.volumes, doc.volumes, strict=True):
        np.testing.assert_array_equal(old.data, new.data)
    assert len(restored['options'].volume_surfaces) == 2
    gui.select([0])
    w.delete_selected_atoms()
    assert w.frame.symbols == [] and len(w.renderer.field_actors) == 2


def test_delete_retains_periodic_chgcar_surfaces(gui):
    import os
    from lele.formats import load_document
    path = os.environ.get('LELE_CHGCAR_EXAMPLE')
    if not path:
        pytest.skip('Set LELE_CHGCAR_EXAMPLE to the private CHGCAR.')
    doc = load_document(path)
    w = gui.window
    gui.attach(doc.frames[0], volume=doc.volume)
    w.render_options.volume_iso = .25
    w.render_options.volume_signs = 'Positive'
    w.render_options.volume_surfaces = []
    w.render_options.boundary_bounds = ((0, 2), (0, 2), (0, 1))
    gui.select([1, 2])
    bounds = [a.GetBounds() for a in w.renderer.field_actors]
    assert len(bounds) == 4
    w.delete_selected_atoms()
    assert w.doc.volume is doc.volume
    np.testing.assert_array_equal(bounds, [a.GetBounds() for a in w.renderer.field_actors])
