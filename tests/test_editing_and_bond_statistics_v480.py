"""Exercise the user-visible document, shortcut, label and bond table workflows."""
import csv
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lele.atom_appearance import AtomAppearance, appearance
from lele.boundary_selection import image_measurement, selected_images
from lele.core import Frame
from lele.render_options import RenderOptions
from test_periodic_fragment_ui_v171 import gui


def test_open_new_file_defaults_and_restore_old_view(gui, tmp_path):
    w = gui.window
    w.label_combo.setCurrentText('Index (1..N)')
    w.preset_combo.setCurrentIndex(w.preset_combo.findData('Soft pastel'))
    w.scene.GetActiveCamera().Azimuth(31)
    camera = w.scene.GetActiveCamera().GetPosition()
    assert w.renderer._label_actors
    original = w.doc
    path = tmp_path / 'next.xyz'
    path.write_text('2\nNext\nO 0 0 0\nH 0 0 1\n')
    w._open_path_now(path)
    assert w.doc is not original
    assert w.label_combo.currentText() == w.render_options.labels == 'None'
    assert w.render_options.atom_palette == RenderOptions().atom_palette
    assert not w.renderer._label_actors
    w.change_frame(0, switch_doc=0)
    assert w.render_options.labels == 'Index (1..N)' and w.renderer._label_actors
    assert w.preset_combo.currentData() == 'Soft pastel'
    np.testing.assert_allclose(w.scene.GetActiveCamera().GetPosition(), camera)


def test_keyboard_redo_and_branching_across_files(gui, tmp_path):
    gui.attach(Frame(['O', 'H', 'H'], [[0, 0, 0], [1, 1, 0], [1, 1, 0]]))
    w = gui.window
    w.show()
    gui.app.processEvents()
    w.vtk.setFocus()
    before = w.frame.positions.copy()
    w.atom_table.item(0, 1).setText('2.125')
    after = w.frame.positions.copy()
    assert not np.array_equal(before, after)
    control = Qt.KeyboardModifier.ControlModifier
    redo = control | Qt.KeyboardModifier.ShiftModifier
    QTest.keyClick(w.vtk, Qt.Key.Key_Z, control)
    np.testing.assert_allclose(w.frame.positions, before)
    QTest.keyClick(w.vtk, Qt.Key.Key_Z, redo)
    np.testing.assert_allclose(w.frame.positions, after)
    w.undo_edit()
    gui.select([1, 2])
    with patch('lele.app.QMessageBox.warning') as warning:
        w.align_selected_pair()
        warning.assert_called_once()
    assert len(w.redo_stack) == 1
    # Editing a different file starts a new branch. Reopening and changing
    # views alone preserves the original redo item.
    other = tmp_path / 'other.xyz'
    other.write_text('1\nOther\nHe 4 0 0\n')
    w._open_path_now(other)
    w.redo_edit()
    assert w.current_doc == 0
    np.testing.assert_allclose(w.frame.positions, after)
    w.undo_edit()
    w.change_frame(0, switch_doc=1)
    w.atom_table.item(0, 1).setText('7')
    assert not w.redo_stack
    w.redo_edit()
    assert w.current_doc == 1 and w.frame.positions[0, 0] == 7


def test_redo_selection_and_remove_other_document(gui, tmp_path):
    w = gui.window
    first = w.doc
    path = tmp_path / 'second.xyz'
    path.write_text('3\nSecond\nO 0 0 0\nH 0 0 1\nH 1 0 0\n')
    w._open_path_now(path)
    gui.select([1])
    w.select_all_atoms()
    assert w.selection == [0, 1, 2]
    w.undo_edit()
    assert w.selection == [1]
    assert w._unload_document(first)
    w.redo_edit()
    assert w.current_doc == 0 and w.selection == [0, 1, 2]
    w.undo_edit()
    assert w._unload_document(w.doc)
    assert not w.undo_stack and not w.redo_stack


def test_mixed_labels_popup_and_text_apply_to_collapsed_selection(gui):
    w = gui.window
    initial = Frame(['C', 'C', 'C'], [[0, 0, 0], [2, 0, 0], [4, 0, 0]],
                    atom_appearance={0: AtomAppearance(label_mode='Index (1..N)')})
    gui.attach(initial, second_frame=initial.clone())
    w.show()
    panel = w.atom_panel
    w.sidebar_tabs.setCurrentWidget(panel)
    gui.select([0, 1])
    gui.app.processEvents()
    assert not panel._groups['C'].isExpanded()
    assert panel.selected_indices() == [0, 1]
    combo = panel.label_combo
    assert combo.isEnabled() and combo.currentIndex() >= 0 and combo.currentData() is None
    combo.showPopup()
    gui.app.processEvents()
    view = combo.view()
    entry = combo.model().index(combo.findData('None'), 0)
    view.scrollTo(entry)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=view.visualRect(entry).center())
    gui.app.processEvents()
    for frame in w.doc.frames:
        assert [appearance(frame, i).label_mode for i in range(3)] == ['None', 'None', 'Global']
    w.undo_edit()
    assert combo.currentData() is None and panel.label_text.isEnabled()
    panel.label_text.setFocus()
    QTest.keyClicks(panel.label_text, 'Cu site')
    QTest.keyClick(panel.label_text, Qt.Key.Key_Return)
    for frame in w.doc.frames:
        assert [appearance(frame, i).label_text for i in range(3)] == ['Cu site', 'Cu site', '']
    w.undo_edit()
    assert [appearance(w.frame, i).label_mode for i in range(2)] == ['Index (1..N)', 'Global']
    w.redo_edit()
    assert combo.currentData() == 'Custom' and panel.label_text.text() == 'Cu site'


def click_row(dialog, row, app):
    index = dialog.model.index(row, 2)
    dialog.table.scrollTo(index)
    app.processEvents()
    QTest.mouseClick(dialog.table.viewport(), Qt.MouseButton.LeftButton,
                     pos=dialog.table.visualRect(index).center())
    app.processEvents()


def test_statistics_csv_and_click_go_to_source_frame(gui, tmp_path):
    frame = Frame(['C', 'O', 'O'], [[0, 0, 0], [1.234567891234, 0, 0], [2.34, 0, 0]])
    gui.attach(frame.clone(), second_frame=frame)
    w = gui.window
    w.change_frame(1)
    w.show()
    dialog = w.show_bond_statistics()
    gui.addCleanup(dialog.close)
    first, second = dialog.model.rows
    other = tmp_path / 'other.xyz'
    other.write_text('1\nOther\nHe 0 0 0\n')
    w._open_path_now(other)
    click_row(dialog, 1, gui.app)
    assert (w.current_doc, w.frame_index) == (0, 1)
    assert w.selection == [second[0], second[1]]
    assert len(w.renderer.atom_highlights) == 2
    # Export eagerly after changing the range, before its debounce timer runs.
    out = tmp_path / 'bond_lengths.csv'
    dialog.high.setValue(1.7)
    with patch('lele.bond_statistics_dialog.QFileDialog.getSaveFileName', return_value=(str(out), '')):
        dialog.export_button.click()
    with out.open(encoding='utf-8-sig', newline='') as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == 1
    row = records[0]
    assert (row['atom_1'], row['element_1'], row['atom_2'], row['element_2']) == ('1', 'C', '2', 'O')
    assert [int(row['image_' + axis]) for axis in 'abc'] == [0, 0, 0]
    assert float(row['length_angstrom']) == first[3]
    click_row(dialog, 0, gui.app)
    assert w.selection == [0, 1]
    dialog.high.setValue(.2)
    dialog.refresh()
    assert not dialog.export_button.isEnabled() and not dialog.model.rows


@pytest.mark.parametrize('boundary', [True, False])
@pytest.mark.parametrize('self_image', [False, True])
def test_periodic_statistic_selects_exact_pair_and_exports_shift(gui, tmp_path, boundary, self_image):
    cell = np.diag([2., 5., 7.])
    if self_image:
        frame = Frame(['Cu'], [[0, 0, 0]], cell, (True, False, False))
    else:
        frame = Frame(['Cu', 'O'], [[.12, 1., 0], [1.9, 1., 0]], cell, (True, False, False))
    gui.attach(frame)
    w = gui.window
    w._set_option('boundary_enabled', boundary)
    if boundary:
        w._apply_boundary(((-1, 2), (0, 1), (0, 1)))
    w.show()
    dialog = w.show_bond_statistics()
    gui.addCleanup(dialog.close)
    i, j, shift, length = dialog.model.rows[0]
    assert any(shift)
    click_row(dialog, 0, gui.app)
    selected = selected_images(w)
    assert w.selection == list(dict.fromkeys([i, j]))
    assert len(w.renderer.atom_highlights) == len(selected) == 2
    assert tuple(np.subtract(selected[1].shift, selected[0].shift)) == shift
    assert image_measurement(w.frame, selected)[1] == pytest.approx(length)
    positions = [np.array(actor.GetPosition()) for actor in w.renderer.atom_highlights]
    assert np.linalg.norm(positions[1] - positions[0]) == pytest.approx(length)
    if boundary:
        for point in positions:
            assert any(np.allclose(point, xyz) for _, xyz in w.renderer.displayed_atoms())
    out = tmp_path / 'periodic.csv'
    with patch('lele.bond_statistics_dialog.QFileDialog.getSaveFileName', return_value=(str(out), '')):
        dialog.export_button.click()
    with out.open(encoding='utf-8-sig') as stream:
        row = next(csv.DictReader(stream))
    assert tuple(int(row['image_' + axis]) for axis in 'abc') == shift
    assert float(row['length_angstrom']) == length


def test_redo_rules_annotation_surface_and_restore_all(gui):
    from lele.annotations import TextAnnotation
    from test_rules_analysis_v230 import rule
    from test_surface_erase_v370 import region

    w = gui.window
    rules = [rule(a1='C', a2='C', maximum=3.)]
    assert w._apply_element_pair_rules(rules, only=True)
    installed = w.render_options.element_pair_rules
    w.undo_edit()
    w.redo_edit()
    assert w.render_options.element_pair_rules == w.frame.info['element_pair_rules'] == installed
    w.doc.annotations = [TextAnnotation('site A', [1, 2, 3])]
    w._selected_annotation = 0
    assert w.delete_canvas_text()
    w.undo_edit()
    assert w.doc.annotations[0].text == 'site A'
    w.redo_edit()
    assert w.doc.annotations == []
    masks = [region(.5, 1.5, .5, 1.5)]
    w.render_options.volume_hidden_regions = masks
    w._restore_surfaces()
    w.undo_edit()
    assert w.render_options.volume_hidden_regions == masks
    w.redo_edit()
    assert not w.render_options.volume_hidden_regions


def test_multiple_redos_restore_detached_volume_then_appearance(gui):
    from lele.core import Volume
    from test_periodic_fragment_ui_v171 import prepare

    volume = Volume(np.arange(64).reshape(4, 4, 4), np.zeros(3), np.eye(3))
    w = prepare(gui, volume=volume)
    start = w.frame.clone()
    w.fragment_action.trigger()
    expanded = w.frame.clone()
    atom = w.selection[-1]
    w._change_atom_appearance([atom], {'label_mode': 'Element'})
    w.undo_edit()
    w.undo_edit()
    np.testing.assert_array_equal(w.frame.positions, start.positions)
    assert w.doc.volume is volume
    w.redo_edit()
    np.testing.assert_array_equal(w.frame.positions, expanded.positions)
    assert w.doc.volume is None and appearance(w.frame, atom).label_mode == appearance(expanded, atom).label_mode
    w.redo_edit()
    assert appearance(w.frame, atom).label_mode == 'Element' and not w.redo_stack


def test_row_click_follows_atom_identity_after_reordering(gui):
    frame = Frame(['C', 'O', 'O'], [[0, 0, 0], [1.5, 0, 0], [2.5, 0, 0]])
    gui.attach(frame)
    w = gui.window
    w.show()
    dialog = w.show_bond_statistics()
    gui.addCleanup(dialog.close)
    from lele.atom_indices import reorder_atoms
    reorder_atoms(w.frame, [2, 0, 1])
    w._refresh_after_geometry_edit()
    click_row(dialog, 0, gui.app)
    assert w.selection == [1, 2]
    assert [w.frame.symbols[i] for i in w.selection] == ['C', 'O']


def test_cancelled_csv_keeps_the_existing_file(tmp_path):
    from lele.bond_statistics import export_bond_csv
    from lele.output_text import LoadCancelled, output_read_session

    target = tmp_path / 'bonds.csv'
    target.write_bytes(b'previous result')
    # Cancel once the writer has opened its sibling temporary file.
    with output_read_session(cancelled=lambda: any(tmp_path.glob('.bonds.csv.*.tmp'))), pytest.raises(LoadCancelled):
        export_bond_csv(target, ('C', 'O'), [(0, 1, (0, 0, 0), 1.234)])
    assert target.read_bytes() == b'previous result'
    assert list(tmp_path.iterdir()) == [target]


def test_single_atom_bond_filter_and_visible_periodic_length(gui, tmp_path):
    from lele.bond_statistics import bond_sample
    from lele.core import Frame
    from lele.bond_length_labels import add_length_labels
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from types import SimpleNamespace
    frame = Frame(['H', 'H', 'H'], [[.15, 0, 0], [2., 0, 0], [3.85, 0, 0]],
                  np.eye(3)*4, (True, False, False))
    rows = bond_sample(frame, 'H', 'H', 0., .6, first_atom=2, second_atom=0)
    assert len(rows) == 1
    i, j, shift, length = rows[0]
    assert (i, j, shift) == (2, 0, (1, 0, 0)) and length == pytest.approx(.3)
    draw = SimpleNamespace(renderer=vtkRenderer(), dynamic=[], options=gui.window.render_options, crystal_cuts=[])
    a, b = frame.positions[i], frame.positions[j] + np.asarray(shift) @ frame.cell
    add_length_labels(draw, [(a, b), (b, a)])
    poly = draw.dynamic[0].GetMapper().GetInput()
    assert poly.GetNumberOfPoints() == 1
    assert poly.GetPointData().GetAbstractArray('Bond lengths').GetValue(0) == '0.300 Å'
    np.testing.assert_allclose(poly.GetPoint(0), [4, 0, 0])


def test_fixed_atom_counts_both_opposite_periodic_neighbours():
    from lele.bond_statistics import bond_sample
    from lele.core import Frame
    frame = Frame(['Cu'], [[0., 0., 0.]], np.diag([2.5, 10., 10.]), (True, False, False))
    for bonded in (True, False):
        cell = bond_sample(frame, 'Cu', 'Cu', 2.49, 2.51, bonded=bonded)
        site = bond_sample(frame, 'Cu', 'Cu', 2.49, 2.51, bonded=bonded, first_atom=0)
        assert len(cell) == 1
        assert {row[2] for row in site} == {(-1, 0, 0), (1, 0, 0)}
