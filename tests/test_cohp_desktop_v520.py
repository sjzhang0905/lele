"""Right-click commands, selection modes and document isolation."""
from unittest.mock import patch

import numpy as np
import pytest

from lele.atom_indices import reorder_atoms
from lele.cohp_workflow import choose_cohp, show_analysis
from lele.formats import export_frame, load_document
from test_cohp_v520 import frame, pair, P
from test_periodic_fragment_ui_v171 import gui


def labels(window, name='lele-cohp-ef'):
    return [a for a in window.renderer.dynamic if a.GetObjectName() == name]


def prepare(gui, tmp_path):
    w = gui.window
    w._add_document_tree(0, w.doc)
    old = w.doc
    path = tmp_path / 'POSCAR'
    export_frame(frame(), path, 'poscar-cartesian')
    doc = load_document(path)
    w._attach_loaded_document(doc)
    w.change_frame(0, switch_doc=0)
    return w, old, doc


def menu_actions(menu):
    return {a.text(): a for a in menu.actions()}


def test_loaded_vasp_menu_and_annotation_lifecycle(gui, tmp_path):
    w, old, doc = prepare(gui, tmp_path)
    assert not any('COHP' in a.text() for a in w.analysis_menu.actions())
    menu = w._loaded_file_menu(old)
    assert 'Associate COHP…' not in menu_actions(menu)  # XYZ
    menu = w._loaded_file_menu(doc)
    files = [(str(p), '') for p in pair(tmp_path)]
    with patch('lele.dialog_policy.QFileDialog.getOpenFileName', side_effect=files):
        menu_actions(menu)['Associate COHP…'].trigger()
    assert w.doc is doc
    d = w._analysis_windows[-1]
    assert d._lele_document is doc and not d.isModal()
    assert 'COHP' in w.files_tree.topLevelItem(1).text(0)
    assert {a.GetInput() for a in labels(w)} == {'3.000', '-0.750'}
    assert all(not a.GetPickable() for a in labels(w))
    assert len(labels(w, 'lele-cohp-image')) == 1
    xyz = labels(w)[0].GetPositionCoordinate().GetValue()
    np.testing.assert_allclose(xyz, [10, 4, 4])
    d.precision.setValue(5)
    assert labels(w)[0].GetInput() == '3.00000'
    d.bonds.select([1])
    d.labels.setCurrentIndex(1)
    assert [a.GetInput() for a in labels(w)] == ['-0.75000']
    d.labels.setCurrentIndex(2)
    assert not labels(w)
    d.labels.setCurrentIndex(0)
    d.close()
    assert len(labels(w)) == 2
    w.change_frame(0, switch_doc=0)
    assert not labels(w)
    menu = w._loaded_file_menu(doc)
    menu_actions(menu)['COHP analysis…'].trigger()
    again = show_analysis(w, doc)
    assert again is w._analysis_windows[-1] and again.ids == (1,)
    menu_actions(menu)['Detach COHP'].trigger()
    assert not labels(w) and 'COHP' not in w._document_heading(doc)
    assert not w._analysis_windows


def test_selection_orbitals_mean_and_save(gui, tmp_path):
    w, _, doc = prepare(gui, tmp_path)
    d = choose_cohp(w, doc, *pair(tmp_path))
    d.bonds.select([0,1])
    d.render()
    assert len(d.figure.axes) == 4
    d.mode.setCurrentIndex(1)
    d.render()
    assert len(d.figure.axes) == 2 and '1.12500 eV' in d.summary.text()
    with patch('lele.dialog_policy.QFileDialog.getSaveFileName', return_value=(str(tmp_path/'avg.svg'), '')):
        d.save_plot()
    assert 'Mean of 2' in (tmp_path/'avg.svg').read_text(encoding='utf8')
    d.projection.setCurrentIndex(1)
    assert d.pairs == (P,)
    d.render()
    assert '0.67500 eV' in d.summary.text()
    assert labels(w)[0].GetInput() == '3.000'
    d.orbitals.select_shown()
    d.render()
    assert '1.12500 eV' in d.summary.text()
    d.orbitals.search.setText('dxz')
    d.render()
    assert d.pairs == (P,)
    d.projection.setCurrentIndex(0)
    d.integrated.setChecked(False)
    d.render()
    assert len(d.figure.axes) == 1
    with patch('lele.dialog_policy.QFileDialog.getSaveFileName', return_value=(str(tmp_path/'mean'), '')):
        d.save_data()
    assert (tmp_path/'mean.csv').exists()
    d.bonds.table.clearSelection()
    d.render()
    assert not d.csv.isEnabled()
    d.close()


def test_locate_image_stale_geometry_reorder_and_frame_scope(gui, tmp_path):
    f = frame()
    gui.attach(f, second_frame=f.clone())
    w = gui.window
    w.doc.format_name = 'VASP OUTCAR'
    d = choose_cohp(w, w.doc, *pair(tmp_path))
    w.change_frame(1)
    assert not labels(w)
    d.locate(0)
    assert w.frame_index == 0 and w.selection == [0,1]
    from lele.boundary_selection import selected_images
    a,b = selected_images(w)
    assert b.shift[0]-a.shift[0] == 1
    assert np.linalg.norm(b.position(w.frame)-a.position(w.frame)) == pytest.approx(2)
    d.bonds.select([1])
    d.from_canvas()
    assert d.ids == (0,)
    gui.select([0])
    d.from_canvas()
    assert d.ids == (0, 1)
    reorder_atoms(w.frame, [2,0,1])
    d.locate(0)
    assert w.selection == [1,2] and len(labels(w)) == 2
    w.frame.positions[2,0] += .1
    w.refresh_scene()
    assert not labels(w)
    d.locate(0)
    assert 'changed' in d.canvas_note.text()
    w.frame.positions[2,0] -= .1
    w.refresh_scene()
    assert len(labels(w)) == 2
    d.close()


def test_failed_replacement_retains_original_and_unload_closes_window(gui, tmp_path):
    w, _, doc = prepare(gui, tmp_path)
    files = pair(tmp_path, resolved=False)
    d = choose_cohp(w, doc, *files)
    assert not d.tabs.isTabEnabled(1)
    with patch('lele.dialog_policy.QMessageBox.warning') as warning:
        assert choose_cohp(w, doc, *reversed(files)) is None
    assert warning.called and d is show_analysis(w, doc)
    with patch('lele.dialog_policy.QFileDialog.getOpenFileName', return_value=('', '')):
        assert choose_cohp(w, doc) is None
    assert len(labels(w)) == 2
    assert w._unload_document(doc) and not w._analysis_windows
    assert not labels(w)
