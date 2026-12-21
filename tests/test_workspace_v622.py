"""Hidden panels keep window commands live and expose their own mnemonics on demand."""
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lele.window_caption import install_caption
from test_periodic_fragment_ui_v171 import gui


def test_hidden_panels_keep_shortcuts_and_resize(gui):
    w, app = gui.window, gui.app
    w._caption = install_caption(w)
    w.show()
    w.activateWindow()
    app.processEvents()

    def key(code, modifiers=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(w.vtk, code, modifiers)
        app.processEvents()

    ctrl, alt, shift = (Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.AltModifier,
                        Qt.KeyboardModifier.ShiftModifier)
    key(Qt.Key.Key_F11)
    w.resize(1260, 779)
    app.processEvents()
    resized = w.geometry()
    key(Qt.Key.Key_A, ctrl)
    assert w.selection == list(range(len(w.frame.symbols)))
    key(Qt.Key.Key_I, ctrl)
    assert not w.selection
    key(Qt.Key.Key_B, ctrl | shift)
    assert w.box_select_action.isChecked()
    key(Qt.Key.Key_Escape)
    assert not w.box_select_action.isChecked()
    key(Qt.Key.Key_S, alt)
    assert w._caption.isVisible() and not w.sidebar_column.isVisible()
    key(Qt.Key.Key_O, alt)
    assert w.sidebar_tabs.currentWidget() is w.atom_panel and w.sidebar_column.isVisible()
    assert w.geometry() == resized
    key(Qt.Key.Key_F11)
    key(Qt.Key.Key_P, alt)
    assert w.bottom_control_tabs.isVisible()
    assert w.bottom_control_tabs.tabText(w.bottom_control_tabs.currentIndex()) == 'Appearance'
    key(Qt.Key.Key_F11)
    key(Qt.Key.Key_A, alt)
    assert w.analysis_menu.isVisible() and w.menuBar().isVisible()
    w.analysis_menu.close()
    app.processEvents()
    assert w.geometry() == resized
    w.hide()


def test_analysis_groups_have_unique_actions_and_follow_the_current_document(gui):
    w = gui.window
    main = w.analysis_menu.actions()
    for submenu, title, entries in (
            (w.neb_menu, 'NEB', [w.vasp_neb_action, w.ssneb_action, w.cp2k_neb_action]),
            (w.spectra_menu, 'Spectra', [w.spectrum_action, w.nmr_action, w.xrd_action])):
        assert submenu.title() == title and submenu.isEnabled()
        assert main.count(submenu.menuAction()) == 1
        assert submenu.actions() == entries
        assert not set(entries).intersection(main)
    assert w.cp2k_neb_action.isEnabled() and w.xrd_action.isEnabled()
    assert not any(a.isEnabled() for a in (w.ssneb_action, w.vasp_neb_action,
                                           w.nmr_action, w.spectrum_action))
    gui.attach_vibrations()
    assert w.spectrum_action.isEnabled() and not w.xrd_action.isEnabled()
