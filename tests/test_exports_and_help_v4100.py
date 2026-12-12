from pathlib import Path
import xml.etree.ElementTree as ET

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import pytest

from test_periodic_fragment_ui_v171 import gui


def test_boundary_arrow_and_fractional_keyboard_input(gui):
    from lele.boundary_panel import BoundaryPanel
    panel = BoundaryPanel(gui.window)
    panel.setEnabled(True)
    repeat = panel.repeat_spins[0]
    repeat.selectAll()
    QTest.keyClicks(repeat, '1.2')
    QTest.keyClick(repeat, Qt.Key.Key_Return)
    assert repeat.value() == pytest.approx(1.2)
    QTest.keyClick(repeat, Qt.Key.Key_Up)
    assert repeat.value() == pytest.approx(2.2)
    QTest.keyClick(repeat, Qt.Key.Key_Down)
    assert repeat.value() == pytest.approx(1.2)
    panel.growth.setCurrentText('Manual')
    start = panel.spins[1][0]
    start.selectAll()
    QTest.keyClicks(start, '-0.125')
    QTest.keyClick(start, Qt.Key.Key_Return)
    assert panel.bounds()[1][0] == pytest.approx(-0.125)
    start.stepDown()
    assert panel.bounds()[1][0] == pytest.approx(-1.125)
    assert all(spin.singleStep() == 1 for spin in panel.repeat_spins)
    assert all(spin.singleStep() == 1 for pair in panel.spins for spin in pair)


def test_help_displays_distributed_notices_and_data_sources(gui):
    from lele import xrd_scattering
    from lele.license_info import bundled_notice
    w = gui.window
    action = next(a for a in w.help_menu.actions() if 'Licenses' in a.text())
    action.trigger()
    dialog = w._licenses_window
    try:
        assert w.show_licenses() is dialog
        project = dialog.tabs.widget(0).toPlainText()
        assert 'Copyright (c) 2026 sjzhang0905' in project
        assert bundled_notice('LELE.txt') == (Path(__file__).resolve().parents[1] / 'LICENSE').read_text()
        names = {dialog.package.itemText(i) for i in range(dialog.package.count())}
        assert {'ase', 'numpy', 'scipy', 'PySide6', 'vtk', 'matplotlib', 'Pillow', 'contourpy'} <= names
        for name, phrase in [('PySide6', 'GNU LESSER GENERAL PUBLIC LICENSE'),
                             ('vtk', 'Ken Martin'), ('matplotlib', 'License agreement')]:
            dialog.package.setCurrentText(name)
            assert phrase.lower() in dialog.package_text.toPlainText().lower()
        assert bundled_notice('pymatgen-scattering.txt').strip() == xrd_scattering.__doc__.strip()
        credits = dialog.tabs.widget(2).toPlainText()
        assert all(name in credits for name in ('pymatgen', 'Lawrence Berkeley', 'p4vasp', 'VESTA'))
        assert 'Sibyl atom palette' not in credits
    finally:
        dialog.close()
    assert w._licenses_window is None


def test_welcome_recording_credit_only_in_licenses(gui):
    from PySide6.QtWidgets import QLabel, QPlainTextEdit
    source = 'https://www.bilibili.com/video/BV1Bfht6sEQp/'
    help_window = gui.window.help_dialog()
    licenses = gui.window.show_licenses()
    try:
        guide = help_window.findChild(QPlainTextEdit).toPlainText()
        assert 'Ctrl+O opens files' in guide and 'Help > Link' in guide
        guide += ''.join(label.text() for label in help_window.findChildren(QLabel))
        terms = 'Used with permission for non-commercial use only. The MIT license does not cover this recording.'
        credit = '波来岛PineNana《最好的朋友》'
        for text in ('Welcome music', '♫', source, credit, terms):
            assert text not in guide
        project = licenses.tabs.widget(0)
        assert project.openExternalLinks() and f'href="{source}"' in project.toHtml()
        contents = project.toPlainText()
        assert contents.index('Windows executable') < contents.index('Welcome music')
        assert contents.count(credit) == contents.count(terms) == 1
        assert contents.rstrip().endswith(terms)
        assert '仅限非商业用途' not in contents and '录音不适用' not in contents
    finally:
        help_window.close()
        licenses.close()


def test_neb_toolbar_and_xrd_button_export_real_svg(gui, tmp_path, monkeypatch):
    from lele import figure_export
    from lele.vasp_neb import build_neb_path, natural_path_key
    from lele.vasp_neb_dialog import VaspNebDialog
    from lele.xrd_dialog import XrdDialog
    from test_vasp_neb_dialog_v370 import documents
    docs = sorted(documents(), key=natural_path_key)
    w = gui.window
    neb = VaspNebDialog(build_neb_path(docs), w)
    xrd = XrdDialog(docs[0].frames[0], parent=w)
    try:
        for name, save, figure, axis in (
                ('neb', neb.findChild(figure_export.FigureExportToolbar).save_figure, neb.figure, 'Relative'),
                ('xrd', xrd.export_plot, xrd.figure, 'Relative intensity')):
            path = tmp_path / (name + '.svg')
            monkeypatch.setattr(figure_export.QFileDialog, 'getSaveFileName', lambda *_, p=path: (str(p), 'SVG'))
            canvas = figure.canvas
            assert save() == path
            root = ET.parse(path).getroot()
            ns = {'s': 'http://www.w3.org/2000/svg'}
            assert root.findall('.//s:path', ns)
            assert any(axis in ''.join(node.itertext()) for node in root.findall('.//s:text', ns))
            assert figure.canvas is canvas
    finally:
        neb.close()
        xrd.close()
