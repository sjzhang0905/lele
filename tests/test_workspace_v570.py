"""5.7 interactions through Qt headers, keyboard, controls and the VTK scene."""
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGridLayout, QLabel, QToolButton

from lele import APP_TITLE
from lele.core import Frame
from test_periodic_fragment_ui_v171 import gui


def click_header(table, column):
    header = table.horizontalHeader()
    position = QPoint(header.sectionViewportPosition(column) + header.sectionSize(column) // 2,
                      header.height() // 2)
    QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=position)


def page(tabs, title):
    return next(tabs.widget(i) for i in range(tabs.count()) if tabs.tabText(i) == title)


def test_coordinate_sort_uses_atom_ids_for_edit_select_reveal_and_undo(gui):
    w = gui.window
    x = [10, -2, 0, .00000024, .00000021, -12, 9, 8, 7, 6, 5]
    xyz = np.array([x, x[::-1], -np.array(x)]).T
    gui.attach(Frame(['C'] * len(x), xyz.copy()))
    w.show()
    gui.app.processEvents()
    gui.select([5, 3])
    table = w.atom_table
    for column in (1, 2, 3):
        for sign in (1, -1):
            click_header(table, column)
            order = np.argsort(sign * xyz[:, column - 1], kind='stable')
            assert [table.atom_at(i) for i in range(len(x))] == list(order)
            assert {table.atom_at(i.row()) for i in table.selectionModel().selectedRows()} == {3, 5}
            np.testing.assert_array_equal(w.frame.positions, xyz)
    for reverse in (False, True):
        click_header(table, 0)
        assert [table.item(i, 0).text() for i in range(len(x))] == [
            f'{k+1} C' for k in sorted(range(len(x)), reverse=reverse)]
    click_header(table, 1)
    table.selectRow(0)
    assert w.selection == [5]
    table.item(0, 1).setText('20')
    assert w.frame.positions[5, 0] == 20 and table.row_for(5) == len(x) - 1
    w.undo_edit()
    np.testing.assert_array_equal(w.frame.positions, xyz)
    w._coordinate_atom_activated(table.item(0, 0))
    assert w.selection == [5] and w.sidebar_tabs.currentWidget() is w.atom_panel


def test_paged_coordinate_sort_covers_offscreen_rows(gui):
    w = gui.window
    positions = np.zeros((310, 3))
    positions[:, 0] = np.arange(310) * -2.0
    gui.attach(Frame(['He'] * 310, positions))
    w.show()
    gui.app.processEvents()
    click_header(w.atom_table, 1)
    assert w.atom_table.item(0, 0).text() == '310 He'
    assert w.atom_table.row_for(0) == 309
    bar = w.atom_table.verticalScrollBar()
    bar.setValue(bar.maximum())
    gui.app.processEvents()
    assert w.atom_table.item(309, 0).text() == '1 He'
    w.atom_table.selectRow(309)
    assert w.selection == [0]


def test_selected_bond_labels_and_displacement_controls(gui):
    w = gui.window
    gui.attach(Frame(['H', 'O', 'H', 'Ne'], [[-.96, 0, 0], [0, 0, 0], [.30, .90, 0], [9, 2, 0]]))
    w.bond_length_check.setChecked(True)
    for atoms, count in (([], 0), ([1], 0), ([0, 3], 0), ([0, 1], 1), ([0, 1, 2], 2)):
        gui.select(atoms)
        assert len(w.renderer._length_segments) == count
    gui.select([0, 2])
    before = w.frame.positions.copy()
    assert w.displacement_spin.value() == .05
    w.displacement_spin.setValue(.24)
    w.random_displace_action.trigger()
    np.testing.assert_allclose(np.linalg.norm(w.frame.positions - before, axis=1), [.24, 0, .24, 0])
    w.undo_edit()
    np.testing.assert_array_equal(w.frame.positions, before)


def test_periodic_images_only_label_the_selected_copy(gui):
    from lele.boundary_selection import select_bond_images
    w = gui.window
    gui.attach(Frame(['H'], [[0, 0, 0]], np.diag([.74, 7, 7]), (True, True, True)))
    w.render_options.boundary_enabled = True
    w.render_options.boundary_bounds = ((0, 3), (0, 1), (0, 1))
    w.bond_length_check.setChecked(True)
    gui.select([0])
    assert not w.renderer._length_segments
    select_bond_images(w, 0, 0, (1, 0, 0))
    assert len(w.renderer._length_segments) == 1
    p, q = w.renderer._length_segments[0]
    assert np.isclose(np.linalg.norm(p-q), .74)


def test_rank_two_periodic_cell_still_opens_along_a(gui):
    w = gui.window
    cell = np.array([[3., 1., 0], [0, 4, 1], [0, 0, 0]])
    gui.attach(Frame(['C'], [[.3, .4, .5]], cell, (True, True, False)))
    direction = -np.array(w.scene.GetActiveCamera().GetDirectionOfProjection())
    np.testing.assert_allclose(direction, cell[0] / np.linalg.norm(cell[0]))
    assert w.axis_actions['a'].isEnabled() and not w.axis_actions['c'].isEnabled()


def test_field_controls_fit_in_pairs_at_default_sidebar_width(gui):
    w = gui.window
    w.show()
    w.centralWidget().setSizes([295, 940])
    field = page(w.sidebar_tabs, 'Field')
    w.sidebar_tabs.setCurrentWidget(field)
    gui.app.processEvents()
    controls = ((w.field_import_button, w.field_arithmetic_button), (w.positive_color, w.negative_color))
    labels = {label.text():label for label in field.findChildren(QLabel)}
    for left, right in (*controls, (labels['Representation'], w.surface_style),
                        (labels['Line / point size'], w.surface_line_width)):
        start = left.mapTo(field.viewport(), left.rect().center())
        end = right.mapTo(field.viewport(), right.rect().center())
        assert abs(start.y() - end.y()) <= 2 and start.x() < end.x()
        assert right.mapTo(field.viewport(), right.rect().topRight()).x() < field.viewport().width()
    assert field.horizontalScrollBar().maximum() == 0


def test_panel_and_color_controls(gui):
    w = gui.window
    scene = page(w.bottom_control_tabs, 'Scene')
    view = page(w.bottom_control_tabs, 'View')
    axes = page(w.bottom_control_tabs, 'Axes / Color Bar')
    assert all(scene.isAncestorOf(control) for control in (w.cell_check, w.bg_btn, w.charge_spin))
    assert axes.isAncestorOf(w.field_legend_button) and view.isAncestorOf(w.rotation_controls)
    buttons = {b.defaultAction() for b in view.findChildren(QToolButton)}
    assert set(w.axis_actions.values()) | set(w.projection_actions.values()) | {w.fit_action, w.isometric_action} <= buttons
    assert any(b.defaultAction() is w.atom_legend_action for b in scene.findChildren(QToolButton))
    assert w.dipole_action in w.analysis_menu.actions()
    assert any(a.text() == 'Overall settings' for a in w.file_menu.actions())
    assert w.convert_all_action.text() == 'Export all…' and w.add_atom_action.shortcut().toString() == 'Ctrl+Shift+A'
    geom = page(w.sidebar_tabs, 'Geometry')
    assert geom.isAncestorOf(w.displacement_spin) and w.random_displace_action not in w.edit_menu.actions()
    assert not any('Rotate the complete structure' in l.text() or 'XYZ: periodic' in l.text() for l in geom.findChildren(QLabel))
    panel = w.boundary_panel
    grid = next(g for g in panel.findChildren(QGridLayout) if g.indexOf(panel.spins[0][0]) >= 0)
    for axis in range(3):
        for side in range(2):
            assert grid.itemAtPosition(side+1, axis+1).widget() is panel.spins[axis][side]
    with patch('lele.style_actions.QColorDialog.getColor', return_value=QColor('#1e843f')):
        w.atom_panel._double_clicked(w.atom_panel._groups['C'], 1)
    assert w.render_options.element_colors['C'] == '#1e843f'
    assert w.atom_panel._groups['C'].data(1, Qt.ItemDataRole.DecorationRole).name() == '#1e843f'
    assert not w.frame.atom_appearance


def test_open_paths_tree_keys_title_camera_and_caption(tmp_path):
    from lele.app import LELEWindow
    app = QApplication.instance() or QApplication([])
    w = LELEWindow()
    w.show()
    try:
        # Identical file names in different folders must remain distinguishable.
        files = [tmp_path / name / 'path.xyz' for name in ('one', 'two', 'three')]
        for index, path in enumerate(files):
            path.parent.mkdir()
            path.write_text(''.join(f'1\nstep {j}\nHe {index} {j} 0\n' for j in range(3)))
            w._open_path_now(path)
        tree = w.files_tree
        tree.collapseAll()
        tree.setFocus()
        app.processEvents()
        assert w.frame_index == 2 and w.current_doc == 2
        for key, index in [(Qt.Key.Key_Up,1), (Qt.Key.Key_Up,0), (Qt.Key.Key_Down,1)]:
            QTest.keyClick(tree, key)
            assert w.current_doc == index and w.frame_index == 2
            assert w.windowTitle().endswith(str(files[index])) and files[index].name in w.windowTitle()
            assert all(not tree.topLevelItem(i).isExpanded() for i in range(3))
        w.vtk.setFocus()
        QTest.keyClick(w.vtk, Qt.Key.Key_Down)
        assert w.current_doc == 2
        head = tree.topLevelItem(2)
        head.setExpanded(True)
        QTest.keyClick(tree, Qt.Key.Key_Up)
        assert w.current_doc == 2 and w.frame_index == 1
        QTest.keyClick(w.vtk, Qt.Key.Key_Down)
        QTest.keyClick(w.vtk, Qt.Key.Key_Up)
        assert w.frame_index == 1
        QTest.keyClick(tree, Qt.Key.Key_Down)
        assert w.current_doc == 2 and w.frame_index == 2
        crystal = tmp_path / 'POSCAR'
        crystal.write_text('oblique\n1\n3 2 1\n0 4 0\n0 0 5\nC\n1\nDirect\n.2 .3 .4\n')
        w._open_path_now(crystal)
        camera = w.scene.GetActiveCamera()
        np.testing.assert_allclose(-np.array(camera.GetDirectionOfProjection()), np.array([3,2,1]) / np.sqrt(14))
        camera.Azimuth(23)
        saved = camera.GetPosition()
        w.change_frame(0, switch_doc=0)
        w.change_frame(0, switch_doc=3)
        np.testing.assert_allclose(camera.GetPosition(), saved)
        assert w._caption.title.toolTip() == w.windowTitle() and w.windowTitle().endswith(str(crystal))
        buttons = {b.accessibleName():b for b in w._caption.findChildren(QToolButton)}
        assert all(not b.icon().pixmap(24, 24).isNull() for b in buttons.values())
        buttons['Maximize'].click()
        app.processEvents()
        assert w.isMaximized() and buttons['Maximize'].accessibleName() == 'Restore'
        buttons['Maximize'].click()
        app.processEvents()
        assert not w.isMaximized()
        for doc in list(reversed(w.documents[1:])):
            w._unload_document(doc)
        tree.collapseAll()
        w.change_frame(1)
        QTest.keyClick(tree, Qt.Key.Key_Up)
        assert w.current_doc == 0 and w.frame_index == 0
        tree.setFocus()
        QTest.keyClick(tree, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        assert w._element_picker.isVisible()
        # QtTest may leave the second modifier latched after focus moves into the picker.
        QTest.keyRelease(w._element_picker, Qt.Key.Key_Shift)
        w._element_picker.close()
        w._unload_document(w.doc)
        assert w.windowTitle() == APP_TITLE
    finally:
        for doc in w.documents:
            doc.modified = False
        w.close()
        w.deleteLater()
        app.processEvents()



def test_return_from_band_plot_keeps_the_picked_band_during_queued_redraw(gui):
    from test_band_desktop_v530 import prepare, INPUTS
    from lele import band_dialog
    from lele.band_workflow import choose_bands
    w, _, document = prepare(gui)
    dialog = choose_bands(w, document, INPUTS)
    dialog.cbutton.click()
    dialog.render()
    picked = dialog.state
    targets = list(w.selection)
    w.change_frame(0, switch_doc=0)
    activate = band_dialog.activate

    def activate_and_redraw(*args):
        activate(*args)
        dialog.timer.timeout.emit()

    with patch.object(band_dialog, 'activate', activate_and_redraw):
        dialog.show_structure()
    assert dialog.state == picked and targets and w.selection == targets


def test_explicit_statistics_distance_releases_the_unloaded_frame(gui):
    from lele.boundary_selection import select_bond_images
    w = gui.window
    gui.attach(Frame(['He', 'He'], [[0, 0, 0], [7, 0, 0]]))
    w._add_document_tree(0, w.doc)
    w.bond_length_check.setChecked(True)
    select_bond_images(w, 0, 1, (0, 0, 0), measure=True)
    assert len(w.renderer._length_segments) == 1
    gui.select([0, 1])
    assert not w.renderer._length_segments
    select_bond_images(w, 0, 1, (0, 0, 0), measure=True)
    assert w._unload_document(w.doc)
    assert w._statistics_pair is None and w.atom_table.rowCount() == 0
