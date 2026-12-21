"""F11 keeps the same native canvas, central widget and camera across toggles."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lele.project_actions import camera_data
from lele.window_caption import install_caption
from test_periodic_fragment_ui_v171 import gui


@pytest.mark.parametrize('maximized', [False, True])
def test_keyboard_round_trip(gui, maximized):
    w, app = gui.window, gui.app
    w.resize(1100, 710)
    w._caption = install_caption(w)
    w.showMaximized() if maximized else w.show()
    w.activateWindow()
    app.processEvents()
    w.centralWidget().setSizes([325, max(380,w.width()-325)])
    w.structure_page.setSizes([400,232])
    w.sidebar_tabs.setCurrentIndex(2)
    w.bottom_control_tabs.setCurrentIndex(1)
    gui.select([1, 2])
    cam = w.scene.GetActiveCamera()
    cam.Azimuth(15)
    app.processEvents()
    canvas = w.vtk
    splitters = w.canvas_mode.splitters
    sizes = [q.sizes() for q in splitters]
    geometry = w.geometry()
    for _ in range(2):
        QTest.keyClick(w.atom_table, Qt.Key.Key_F11)
        app.processEvents()
        assert not w.isFullScreen() and w.isMaximized() == maximized
        assert w.geometry() == geometry
        assert not w.menuBar().isVisible() and w._caption.isVisible()
        assert not any(panel.isVisible() for panel in w.canvas_mode.panels)
        assert canvas is w.vtk and canvas.isVisible()
        assert canvas.size() == w.contentsRect().size()
        assert canvas.mapTo(w, canvas.rect().topLeft()).y() > w._caption.geometry().bottom()
        cam.Azimuth(8)
        expected = camera_data(cam)
        QTest.keyClick(canvas, Qt.Key.Key_F11)
        app.processEvents()
        assert not w.isFullScreen() and w.isMaximized() == maximized
        assert w._caption.isVisible() and w.menuBar().isVisible()
        assert all(panel.isVisible() for panel in w.canvas_mode.panels)
        assert w.sidebar_tabs.currentIndex() == 2 and w.bottom_control_tabs.currentIndex() == 1
        assert w.selection == [1, 2] and camera_data(cam) == expected
        assert w.geometry() == geometry
        for splitter, old in zip(splitters, sizes):
            assert splitter.sizes() == pytest.approx(old, abs=1)
    w.hide()


def test_canvas_mode_exits_when_canvas_is_replaced(gui):
    w, app = gui.window, gui.app
    w.show()
    app.processEvents()
    mode = w.canvas_mode
    from lele.welcome import SHORTCUT_GROUPS
    assert any(key == mode.action.shortcut().toString() == 'F11'
               for _, items in SHORTCUT_GROUPS for key, _ in items)
    assert not mode.action.autoRepeat()
    mode.action.trigger()
    app.processEvents()
    assert not w.isFullScreen() and not w.sidebar_column.isVisible()
    w.showMaximized()
    app.processEvents()
    assert mode.saved is not None and not w.sidebar_column.isVisible()
    w.canvas_stack.setCurrentWidget(w.welcome_page)
    app.processEvents()
    assert not mode.action.isEnabled() and not w.isFullScreen() and w.menuBar().isVisible()
    assert mode.saved is None and w.isMaximized()
    w.hide()
