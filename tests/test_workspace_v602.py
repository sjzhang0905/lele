"""6.0.2 — navigation, inline controls and a footer anchored in both inspector columns."""
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QTabWidget, QToolButton, QWidget

from lele.annotations import TextAnnotation
from lele.wheel_guard import install_wheel_guard
from test_periodic_fragment_ui_v171 import gui
from test_wheel_guard_v380 import wheel


def show(gui, width=1380, height=850):
    w = gui.window
    w.resize(width, height)
    w.show()
    w.activateWindow()
    gui.app.processEvents()
    gui.app.processEvents()
    return w


def test_navigation_font_and_tab_wheel_suppression(gui):
    install_wheel_guard(gui.app)
    w = show(gui)
    # 6.0.4 restores the 6.0.1 native text size, retaining wheel suppression.
    assert w.menuBar().fontMetrics().height() == w.fontMetrics().height()
    for tabs in (w.bottom_control_tabs, w.tabs, w.selection_tabs, w.sidebar_tabs):
        bar = tabs.tabBar()
        assert bar.fontMetrics().height() == w.fontMetrics().height()
        assert bar.tabRect(1).left() > bar.tabRect(0).right()
        tabs.setCurrentIndex(1)
        bar.setFocus()
        for amount in (120, -120, -240):
            wheel(bar, amount)
            assert tabs.currentIndex() == 1
        QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.tabRect(0).center())
        assert tabs.currentIndex() == 0
    # Page contents must still scroll. Dialog tab bars get the same protection.
    w.sidebar_tabs.setCurrentIndex(3)
    gui.app.processEvents()
    field = w.sidebar_tabs.currentWidget()
    field.verticalScrollBar().setValue(0)
    wheel(field.viewport())
    assert field.verticalScrollBar().value() > 0
    extra = QTabWidget(w)
    extra.addTab(QWidget(), 'First')
    extra.addTab(QWidget(), 'Second')
    extra.show()
    wheel(extra.tabBar())
    assert extra.currentIndex() == 0


def test_appearance_switches_lights_per_document_and_drives_text_actions(gui):
    w = show(gui, 1280, 768)
    w._add_document_tree(0, w.doc)
    tabs = w.bottom_control_tabs
    assert [tabs.tabText(i) for i in range(tabs.count())][-2:] == ['View', 'Appearance']
    assert all('Appearance' not in a.text().replace('&', '') for a in w.menuBar().actions())
    tabs.setCurrentIndex(tabs.count()-1)
    gui.app.processEvents()
    page = tabs.currentWidget()
    buttons = {b.defaultAction(): b for b in page.findChildren(QToolButton)}
    assert set(buttons) == set(w.light_actions + list(w.canvas_text_actions))
    assert page.horizontalScrollBar().maximum() == 0
    assert page.verticalScrollBar().maximum() == 0
    for button in buttons.values():
        assert page.viewport().rect().contains(button.mapTo(page.viewport(), button.rect().center()))
    front = buttons[w.light_actions[0]]
    assert front.isChecked()
    front.click()
    assert not w.render_options.light_enabled[0] and not front.isChecked()
    w._open_path_now(Path(__file__).resolve().parents[1] / 'examples' / 'water.xyz')
    assert w.render_options.light_enabled[0] and front.isChecked()
    w.change_frame(0, switch_doc=0)
    assert not w.render_options.light_enabled[0] and not front.isChecked()
    assert buttons[w.add_text_action].isEnabled() and not buttons[w.delete_text_action].isEnabled()
    w._append_annotation(TextAnnotation('LELE', [0, 1, 0]))
    assert buttons[w.edit_text_action].isEnabled() and buttons[w.manage_text_action].isEnabled()
    buttons[w.delete_text_action].click()
    assert not w.doc.annotations
    w.undo_edit()
    assert w.doc.annotations[0].text == 'LELE'


def test_inline_field_controls_fit_narrow_sidebar(gui):
    w = show(gui, 1280, 768)
    w.centralWidget().setSizes([295, 970])
    w.sidebar_tabs.setCurrentIndex(3)
    gui.app.processEvents()
    field = w.sidebar_tabs.currentWidget()
    assert field.horizontalScrollBar().maximum() == 0
    for text, editor in (('Isosurface signs', w.field_signs), ('Positive/shared opacity', w.opacity_slider)):
        label = next(l for l in field.findChildren(QLabel) if l.text() == text)
        assert not label.wordWrap() and label.buddy() is editor
        viewport = field.viewport()
        left = label.mapTo(viewport, label.rect().center())
        right = editor.mapTo(viewport, editor.rect().center())
        assert abs(left.y() - right.y()) <= 1
        assert label.mapTo(viewport, label.rect().topRight()).x() < editor.mapTo(viewport, QPoint()).x()
        assert editor.mapTo(viewport, editor.rect().topRight()).x() < viewport.width()
    w.field_signs.setCurrentText('Positive')
    w.opacity_slider.setValue(41)
    assert w.render_options.volume_signs == 'Positive' and w.render_options.volume_opacity == pytest.approx(.41)


@pytest.mark.parametrize('width', [800, 1100, 1366, 1600])
def test_summary_belongs_to_inspectors_and_never_spans_controls(gui, width):
    w = show(gui, width, 820)
    assert not w.statusBar().isVisible()
    assert 'Composition' not in w.summary_label.text()
    assert w.summary_label.text().startswith('Atoms 4  |  C4  |')
    assert w.centralWidget().widget(1) is w.canvas_stack
    for target in ((340, 800), (508, 640)):
        w.lower_splitter.setSizes(target)
        w.inspector_splitter.setSizes([355, 300])
        gui.app.processEvents()
        canvas_height = w.vtk.height()
        for selection in ([0, 1], [0, 1, 2, 3], []):
            gui.select(selection)
            gui.app.processEvents()
            gui.app.processEvents()
            assert w.vtk.height() == canvas_height
            assert w.summary_label.mapTo(w, QPoint()).x() == w.tabs.mapTo(w, QPoint()).x()
            assert w.footer_row.mapTo(w, QPoint()).x() == w.tabs.mapTo(w, QPoint()).x()
            floor = w.footer_row.mapTo(w, w.footer_row.rect().bottomRight()).y()
            for panel in (w.sidebar_tabs, w.bottom_control_tabs):
                assert floor == panel.mapTo(w, panel.rect().bottomRight()).y()
            assert w.footer_row.mapTo(w, w.footer_row.rect().bottomRight()).x() == w.selection_tabs.mapTo(
                w, w.selection_tabs.rect().bottomRight()).x()
            assert w.short_contacts_button.mapTo(w, w.short_contacts_button.rect().topRight()).x() < w.width()
            if selection:
                assert w.measurement_value.isVisible()
                assert w.measurement_set.mapTo(w, w.measurement_set.rect().topRight()).x() < w.width()
    message = 'Active file ' + 'x' * 180
    w.statusBar().showMessage(message)
    assert not w.footer_row.toolTip()
    w.canvas_stack.setCurrentWidget(w.welcome_page)
    gui.app.processEvents()
    assert not w.statusBar().isVisible() and not w.footer_row.isVisible()
    w.canvas_stack.setCurrentWidget(w.structure_page)
    gui.app.processEvents()
    assert w.footer_row.isVisible() and not w.statusBar().isVisible()



def test_structure_fills_final_viewport_before_first_render(gui):
    w = show(gui, 1380, 850)
    for page in (w.welcome_page, w.results_only_page):
        w.canvas_stack.setCurrentWidget(page)
        gui.app.processEvents()
        before = w.canvas_stack.height()
        assert before == w.centralWidget().height()
        w._show_structure_canvas()
        initial = w.vtk.size()
        assert w.canvas_stack.height() == before
        gui.app.processEvents()
        assert w.vtk.size() == initial
