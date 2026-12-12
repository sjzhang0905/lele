"""6.0.4 navigation, frosted controls and destinations under Help > Link."""
from unittest.mock import patch

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QUrl, Slot
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QLabel

from lele.theme import GlassPanel
from test_periodic_fragment_ui_v171 import gui
from test_workspace_v602 import show


LINKS = {
    'Periodic Table': 'https://sjzhang0905.dpdns.org/tools/periodic-table/',
    'Unit Converter': 'https://sjzhang0905.dpdns.org/tools/unit-converter/',
    'GitHub Repo': 'https://github.com/sjzhang0905/lele',
    'Manual': 'https://sjzhang0905.dpdns.org/lele/manual/',
    'Scientific Computing Services': 'https://www.shiyanjia.com/simulate.html',
}


def test_original_navigation_and_data_tree_use_available_height(gui):
    w = show(gui, 1280, 768)
    assert 'QMenuBar::item { padding: 3px 4px; }' in w.menuBar().styleSheet()
    for tabs in (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs):
        rules = tabs.tabBar().styleSheet()
        assert 'border-bottom-color: #BFB5DC' in rules
        assert 'border-radius' not in rules
        pad = '6px 7px' if tabs is w.sidebar_tabs else '4px 7px'
        assert f'padding: {pad};' in rules
    assert not any('files and calculation steps' in label.text().lower()
                   for label in w.files_page.findChildren(QLabel))
    assert w.files_tree.accessibleName()
    assert w.files_page.layout().itemAt(0).widget() is w.files_tree
    assert w.files_tree.mapTo(w.files_page, QPoint()).y() == w.files_page.layout().contentsMargins().top()


def test_glass_is_local_and_does_not_cover_canvas(gui):
    w = show(gui)
    assert w.windowOpacity() == 1
    assert not w.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    panels = w.findChildren(GlassPanel)
    assert len(panels) == 2
    assert all(p.graphicsEffect() is None and not p.isAncestorOf(w.vtk) for p in panels)
    for tabs in (w.sidebar_tabs, w.bottom_control_tabs):
        assert any(p.isAncestorOf(tabs) for p in panels)
    page = w.bottom_control_tabs.currentWidget()
    assert not page.viewport().autoFillBackground() and not page.widget().autoFillBackground()
    # The tree alone is translucent. The parent paints the reflection behind it.
    tree = w.files_tree.viewport()
    layer = tree.grab().toImage()
    assert 0 < layer.pixelColor(layer.width() // 3, layer.height() // 4).alpha() < 255
    panel = next(p for p in panels if p.isAncestorOf(tree))
    bounds = QRect(tree.mapTo(panel, QPoint()), tree.size())
    image = panel.grab(bounds).toImage()
    x = image.width() // 3
    assert image.pixelColor(x, image.height() // 4) != image.pixelColor(x, image.height() * 3 // 4)
    assert image == panel.grab(bounds).toImage()


def test_help_link_submenu_dispatches_all_five_exact_urls(gui):
    w = show(gui)
    menu = next(a.menu() for a in w.help_menu.actions() if a.text() == 'Link')
    assert menu is w.link_menu and menu.isEnabled()
    assert [a.text() for a in menu.actions()] == list(LINKS)
    assert LINKS['GitHub Repo'] in w.welcome_page.repository_label.text()
    assert LINKS['Manual'] == w.welcome_page.manual_label.toolTip()
    opened = []

    class Handler(QObject):
        @Slot(QUrl)
        def receive(self, url):
            opened.append(url.toString())

    handler = Handler()
    QDesktopServices.setUrlHandler('https', handler, 'receive')
    try:
        for action in menu.actions():
            assert action.isEnabled() and action.shortcut().isEmpty()
            assert action.statusTip() == LINKS[action.text()]
            action.trigger()
        assert opened == list(LINKS.values())
    finally:
        QDesktopServices.unsetUrlHandler('https')


def test_panel_reuses_backing_only_at_matching_size_and_scale(gui):
    panel = GlassPanel(horizontal=True)
    panel.resize(353, 179)
    first = panel.grab().toImage()
    assert panel.grab().toImage() == first
    backing = panel._backing
    panel.grab()
    assert panel._backing is backing and backing is not None
    panel.resize(391, 163)
    resized = panel.grab().toImage()
    assert resized.size() != first.size()
    assert panel.grab().toImage() == resized
    assert panel._backing is not backing
    assert panel._backing.devicePixelRatioF() == panel.devicePixelRatioF()


def test_failed_browser_launch_shows_the_address(gui):
    w = show(gui)
    with patch('lele.window_menus.QDesktopServices.openUrl', return_value=False), \
            patch('lele.dialog_policy.QMessageBox.warning') as warn:
        w.link_menu.actions()[1].trigger()
        warn.assert_called_once()
        assert LINKS['Unit Converter'] in warn.call_args.args[2]
