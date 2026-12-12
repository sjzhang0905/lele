"""Ordinary file and atom clicks should leave the footer message channel alone."""
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QStatusTipEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from lele.app import LELEWindow
from test_periodic_fragment_ui_v171 import gui
from test_workspace_v602 import show


def atom_point(w, index):
    position = next(pos for i, pos in w.renderer.displayed_atoms() if i == index)
    w.scene.SetWorldPoint(*position, 1.)
    w.scene.WorldToDisplay()
    x, y, _ = w.scene.GetDisplayPoint()
    width, height = w.vtk.GetRenderWindow().GetSize()
    return QPoint(round(x * w.vtk.width() / width),
                  round((height - y) * w.vtk.height() / height))


def test_mouse_clicks_keep_file_and_atom_feedback_in_their_panels(tmp_path):
    app = QApplication.instance() or QApplication([])
    w = LELEWindow()
    try:
        w.resize(1280, 800)
        w.show()
        path = tmp_path / 'nine.xyz'
        grid = ''.join(f'H {x} {y} 0\n' for x in (-3, 0, 3) for y in (-3, 0, 3) if x or y)
        path.write_text('9\ncentre oxygen\n' + grid + 'O 0 0 0\n')
        w._open_path_now(path)
        w._open_path_now(Path(__file__).resolve().parents[1] / 'examples' / 'water_trajectory.xyz')
        tree = w.files_tree
        tree.collapseAll()
        app.processEvents()
        messages = []
        w.statusBar().messageChanged.connect(messages.append)

        def click(widget, pos, button=Qt.MouseButton.LeftButton):
            QTest.mouseClick(widget, button, pos=pos)
            app.processEvents()
            # Catch even a transient message cleared before the next paint.
            assert not any(messages)
            assert not w.statusBar().currentMessage() and not w.statusBar().isVisible()
            assert not w.footer_row.toolTip()

        click(tree.viewport(), tree.visualRect(tree.topLevelItem(0).index()).center())
        assert w.doc.path == path and w.summary_label.text().startswith('Atoms 9 ')
        empty = QPoint(w.vtk.width() - 12, 12)
        click(w.vtk, empty)
        assert not w.selection
        click(w.vtk, atom_point(w, 8))
        assert w.selection == [8] and len(w.renderer.atom_highlights) == 1
        assert list(w.selection_panel.model.indices) == [8]
        assert w.atom_table.selectionModel().isRowSelected(8)
        assert not w.measurement_label.text()
        click(w.vtk, empty)
        assert w.selection == [8]
        click(w.vtk, atom_point(w, 8))
        assert not w.selection
        click(w.vtk, atom_point(w, 8))
        click(w.vtk, atom_point(w, 1))
        assert w.selection == [8, 1]
        assert 'Bond length' in w.measurement_label.text() and 'O9' in w.measurement_label.text()
        click(w.vtk, empty, Qt.MouseButton.RightButton)
        assert not w.selection and not w.renderer.atom_highlights
        assert not w.measurement_label.text() and not w.selection_panel.model.indices
        item = w.atom_table.item(8, 0)
        w.atom_table.scrollToItem(item)
        app.processEvents()
        click(w.atom_table.viewport(), w.atom_table.visualItemRect(item).center())
        assert w.selection == [8]
        trajectory = tree.topLevelItem(1)
        click(tree.viewport(), tree.visualRect(trajectory.index()).center())
        assert w.current_doc == 1 and not trajectory.isExpanded()
        trajectory.setExpanded(True)
        app.processEvents()
        click(tree.viewport(), tree.visualRect(trajectory.child(0).index()).center())
        assert w.frame_index == 0
    finally:
        w.close()
        w.deleteLater()
        app.processEvents()


def test_clicks_do_not_replace_internal_status_or_expose_it_in_footer(gui):
    w = show(gui)
    w.vtk.GetRenderWindow().SetSize(800, 500)
    warning = 'Example import warning'
    w.statusBar().showMessage(warning)
    w.vtk.atomClick.emit(2., 2.)
    w.vtk.atomClick.emit(*atom_point(w, 0).toTuple())
    assert w.selection == [0]
    w.vtk.clearSelectionClick.emit()
    assert not w.selection
    assert w.statusBar().currentMessage() == warning
    assert not w.statusBar().isVisible() and not w.footer_row.toolTip()


def test_no_workspace_message_area_on_any_page(gui):
    w = show(gui)
    assert w.centralWidget().widget(1) is w.canvas_stack
    assert not hasattr(w, 'page_status') and not hasattr(w, 'status_message_label')
    marker = 'LELE transient status test'
    for page in (w.welcome_page, w.results_only_page, w.structure_page):
        w.canvas_stack.setCurrentWidget(page)
        gui.app.processEvents()
        before = page.geometry()
        for text in (marker, marker + ' ' + 'x' * 400):
            w.statusBar().showMessage(text, 5000)
            gui.app.processEvents()
            assert w.statusBar().currentMessage() == text
            assert not w.statusBar().isVisible()
            assert page.geometry() == before
            assert page.height() == w.canvas_stack.height() == w.centralWidget().height()
            assert not any(marker in label.text() for label in w.findChildren(QLabel))
            assert not any(marker in child.toolTip() for child in w.findChildren(QWidget))
        w.statusBar().clearMessage()
        QApplication.sendEvent(w, QStatusTipEvent(marker))
        gui.app.processEvents()
        assert not w.statusBar().isVisible() and not w.footer_row.toolTip()
        assert not any(marker in label.text() for label in w.findChildren(QLabel))
    assert w.summary_label.isVisible() and w.short_contacts_button.isVisible()
    gui.select([0, 1])
    assert w.measurement_label.isVisible() and w.measurement_value.isVisible()
