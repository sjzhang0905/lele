"""Navigation, source lifetime, availability and lazy data in the 5.0 workspace."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPushButton

from lele.core import Document, Frame
from lele.formats import load_document
from lele.workspace_commands import first_spectrum
from test_periodic_fragment_ui_v171 import gui

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def commands(menu):
    for action in menu.actions():
        if action.menu():
            yield from commands(action.menu())
        elif not action.isSeparator():
            yield action


def test_permanent_navigation_and_shortcuts_are_unambiguous(gui):
    w = gui.window
    panels = (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs)
    tabs = [p.tabText(i) for p in panels for i in range(p.count())]
    menus = [act.text().replace('&','') for act in w.menuBar().actions()]
    assert menus == ['File','Edit','Analysis','Help']
    assert tabs[:5] == ['Data','Atoms','Style','Field','Geometry']
    assert len(menus+tabs) == len(set(menus+tabs))
    visible = list(commands(w.menuBar()))
    titles = [act.text() for act in visible]
    assert len(titles) == len(set(titles))
    assert w.open_project_action not in visible and w.open_project_action in w.actions()
    assert w.box_select_action not in visible and w.box_select_action in w.actions()
    keys = [key.toString() for act in set(visible + w.actions()) for key in act.shortcuts()]
    assert len(keys) == len(set(keys))
    assert w.apply_coordinates_action in list(commands(w.edit_menu))
    assert w.add_text_action in w.canvas_text_actions and w.add_text_action not in visible
    assert w.work_function_action in list(commands(w.analysis_menu))
    assert [text for text in titles if 'Raman' in text or 'UV-Vis' in text] == [w.spectrum_action.text()]
    assert not w.results_only_page.findChildren(QPushButton)
    assert not any('Energy / RMS' in text or 'Geometry curves' in text for text in titles)


def test_inactive_removal_updates_vasp_neb_without_losing_view(gui):
    w = gui.window
    w._add_document_tree(0,w.doc)
    w.frame.info['source_kind'] = 'vasp_out'
    old = w.doc
    new = Document(Path('OUTCAR.2'), 'VASP output',[w.frame.clone()])
    w._attach_loaded_document(new)
    assert w.vasp_neb_action.isEnabled()
    gui.select([2])
    before = w.scene.GetActiveCamera().GetPosition()
    assert w._unload_document(old)
    assert w.doc is new and not w.vasp_neb_action.isEnabled()
    assert w.selection == [2] and before == w.scene.GetActiveCamera().GetPosition()
    assert w._unload_document(new)
    assert w.canvas_stack.currentWidget() is w.welcome_page
    assert not w.convert_all_action.isEnabled() and not w.save_project_action.isEnabled()
    assert w.cp2k_neb_action.isEnabled() and w.work_function_action.isEnabled()


def test_geometry_free_file_has_own_transition_table_and_no_previous_arrows(gui):
    w = gui.window
    geometry = gui.attach_properties()
    assert w.dipole_panel.table.rowCount() > 0
    only = Document(Path('spectrum.out'),'Transitions',[],
                    electronic_spectra=deepcopy(geometry.electronic_spectra))
    w._attach_loaded_document(only)
    assert w.frame is None and w.renderer.dipole_vector is None
    assert w.dipole_action.isEnabled() and w.transition_action.isEnabled()
    assert w.dipole_panel.table.rowCount() == 0 and not w.dipole_panel.save_image.isEnabled()
    assert not w.export_action.isEnabled() and not w.apply_coordinates_action.isEnabled()
    assert w.spectrum_action.isEnabled() and 'Analysis → Dipole' in w.results_hints.text()
    assert w._unload_document(geometry)
    assert not w.export_png_all_action.isEnabled()
    assert w._unload_document(only)
    assert not w.dipole_action.isEnabled() and not w.transition_action.isEnabled()


def test_modeless_dipole_save_does_not_change_other_file(gui, monkeypatch):
    w = gui.window
    geometry = gui.attach_properties()
    original = w.render_options
    original.dipole_mode = 'Off'
    other = Document(Path('other.xyz'), 'XYZ', [geometry.frames[0].clone()])
    def switch(*args):
        assert original.dipole_mode == 'Total'
        w._attach_loaded_document(other)
        w.render_options.dipole_mode = 'Total + components'
    monkeypatch.setattr(w,'save_png',switch)
    w.save_dipole_image()
    assert w.render_options.dipole_mode == 'Total + components'
    assert original.dipole_mode == 'Off'


def test_first_spectrum_selects_nonempty_calculation_before_first_plot(gui, monkeypatch):
    from lele.spectrum_dialog import SpectrumDialog
    w = gui.window
    source = gui.attach_properties()
    empty = deepcopy(source.electronic_spectra[0])
    empty.transitions = []
    document = Document(Path('spectrum.out'), 'UV-Vis', [],
                        electronic_spectra=[empty, *source.electronic_spectra])
    w._attach_loaded_document(document)
    calls = []
    original = SpectrumDialog.redraw
    def plot(dialog,*args):
        calls.append((dialog.kind.currentText(),dialog.calculation.currentIndex()))
        original(dialog,*args)
    monkeypatch.setattr(SpectrumDialog,'redraw',plot)
    w.spectrum_action.trigger()
    assert calls == [('UV-Vis',1)]
    d = w._analysis_windows[-1]
    assert d.table.rowCount() and d._curve is not None
    d.close()


def test_raman_only_and_multistage_reference():
    from lele.vibration_navigation import matching_frame
    reference = Frame(['C'],[[0.,0.,0.]])
    other = reference.clone()
    other.positions[0,0] = 1.
    mode = SimpleNamespace(frequency_cm1=200.,ir_intensity=None,raman_activity=1.)
    analysis = SimpleNamespace(modes=[mode],reference=reference,stage_index=0)
    doc = SimpleNamespace(frames=[reference.clone(),reference.clone(),other],
                          vibrations=[SimpleNamespace(modes=[]),analysis],electronic_spectra=[])
    assert first_spectrum(doc) == ('Raman',1)
    assert matching_frame(doc,analysis) == 1
    reference.info['vasp_reference_source_line'] = 120
    doc.frames[0].info['source_line'] = 120
    assert matching_frame(doc,analysis) == 0


def test_vtst_only_has_one_convergence_entry(gui,tmp_path):
    path = tmp_path / 'DIMCAR'
    path.write_text('Step Force Torque Energy Curvature Angle\n1 .3 .6 -5 -.9 20\n')
    w = gui.window
    w._add_document_tree(0,w.doc)
    w._attach_loaded_document(load_document(path))
    assert w.energy_curve_button.isEnabled() and 'Dimer' in w.energy_curve_button.text()
    assert 'Data → Dimer curves' in w.results_hints.text()
    head = w.files_tree.topLevelItem(1)
    assert all(head.child(i).data(0,Qt.ItemDataRole.UserRole) != (1,'analysis','vtst_dimer')
               for i in range(head.childCount()))
    w.change_frame(0,switch_doc=0)
    assert 'Energy / RMS' in w.energy_curve_button.text()


def test_static_structure_paged_coordinates_edit_and_reveal(gui):
    w = gui.window
    w._add_document_tree(0,w.doc)
    # 300 separated atoms, including a chemically distinct last site.
    xyz = np.indices((10,10,3)).reshape(3, -1).T * 3.
    frame = Frame(['C']*299+['O'],xyz)
    w._attach_loaded_document(Document(Path('large.xyz'),'XYZ',[frame]))
    assert w.atom_panel._frame is not frame
    assert w.atom_table.rowCount() == 300
    assert w.atom_table.item(299,0) is None
    w.tabs.setCurrentWidget(w.atom_table)
    w.resize(1320,790)
    w.show()
    gui.app.processEvents()
    w.atom_table.scrollToBottom()
    gui.app.processEvents()
    assert w.atom_table.item(299,0).text() == '300 O'
    w._coordinate_atom_activated(w.atom_table.item(299,0))
    assert w.selection == [299] and w.atom_panel._frame is frame
    assert w.atom_panel._items[299].isSelected()
    w.atom_table.item(299,1).setText('27.875')
    assert w.frame.positions[299,0] == 27.875
    w.undo_edit()
    assert w.frame.positions[299,0] == 27.
    w.change_frame(0,switch_doc=0)
    assert w.atom_table.rowCount() == 4 and len(w.atom_panel._items) == 4
    w.hide()


def test_printed_transitions_without_coordinates_or_total_energy(tmp_path):
    cases = {'only.log': ' Entering Gaussian System\n #P TD\n'
             ' Excited State   1: Singlet  3.5 eV 354.2 nm f=0.23\n Normal termination of Gaussian 16\n',
             'only.out':' * O   R   C   A *\nSTATE 1: E= 0.15 au  4.0817 eV\n'
             'ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS\n'
             '  1 32921.2 303.75 0.12 0.1 0.31 0.22 0.14\n\n****ORCA TERMINATED NORMALLY****\n'}
    for name,content in cases.items():
        path = tmp_path / name
        path.write_text(content)
        doc = load_document(path)
        assert not doc.frames and len(doc.electronic_spectra[0].transitions) == 1


def test_rejected_scene_rolls_back_and_next_import_still_works(gui,monkeypatch):
    import pytest
    w = gui.window
    w._add_document_tree(0,w.doc)
    gui.select([1])
    previous = w.doc
    bad = Document(Path('bad.xyz'),'XYZ',[w.frame.clone()])
    set_scene = w.renderer.set_scene
    def fail_for_one_document(*args,**kwargs):
        if w.doc is bad:
            raise ValueError('Scene could not be built')
        return set_scene(*args,**kwargs)
    monkeypatch.setattr(w.renderer,'set_scene',fail_for_one_document)
    with pytest.raises(ValueError,match='could not be built'):
        w._attach_loaded_document(bad)
    assert w.doc is previous and w.selection == [1]
    assert w.files_tree.topLevelItemCount() == len(w.documents) == 1
    assert id(bad) not in w._document_views
    good = Document(Path('good.xyz'),'XYZ',[w.frame.clone()])
    w._attach_loaded_document(good)
    assert w.doc is good and w.files_tree.topLevelItemCount() == 2


def test_unloading_another_file_does_not_walk_frames(gui,monkeypatch):
    from lele.files_tree import FileItem
    w = gui.window
    w._add_document_tree(0,w.doc)
    previous = w.doc
    frame = Frame(['C'],[[1,2,3]],energy_ev=-1.)
    w._attach_loaded_document(Document(Path('many.xyz'),'XYZ',[frame]*4001))
    counted = []
    child = FileItem.child
    def observe(group,row,*args):
        if group.rows:
            counted.append(row)
        return child(group,row,*args)
    monkeypatch.setattr(FileItem,'child',observe)
    assert w._unload_document(previous)
    assert len(counted) < 20 and w.frame_index == 4000
    assert w.files_tree.currentItem().data(0,Qt.ItemDataRole.UserRole) == (0,4000)


def test_raw_transition_csv_current_or_all_calculations(gui,tmp_path,monkeypatch):
    import csv
    from lele.transition_dialog import QFileDialog
    w = gui.window
    source = gui.attach_properties()
    original = source.electronic_spectra[0]
    empty = deepcopy(original)
    empty.transitions.clear()
    copy = deepcopy(original)
    copy.transitions = copy.transitions[:1]
    document = Document(Path('two.log'), 'UV-Vis', [], electronic_spectra=[empty,original,copy])
    w._attach_loaded_document(document)
    d = w.show_transition_results()
    assert d.calculation.currentIndex() == 1
    assert not hasattr(w.dipole_panel,'export_transitions')
    target = tmp_path / 'transitions.csv'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a,**kw:(str(target),'CSV'))
    def data():
        with target.open(encoding='utf-8-sig') as stream:
            return [int(row['calculation']) for row in csv.DictReader(stream)]
    d.export_button.click()
    assert data() == [2] * len(original.transitions)
    d.calculation.setCurrentIndex(0)
    assert not d.export_button.isEnabled()
    d.export_scope.setCurrentIndex(1)
    assert d.export_button.isEnabled()
    d.export_button.click()
    assert data() == [2] * len(original.transitions) + [3]
    d.close()


def test_choose_strengths_for_plot_without_dropping_unweighted_table():
    from lele.gaussian_properties import Transition,ElectronicSpectrum
    no_strength = Transition(1,'Singlet',2.5,496.,None)
    weighted = Transition(1,'Singlet',3.0,413.,.12)
    doc = Document(Path('states.out'),'TD',[],electronic_spectra=[
        ElectronicSpectrum(transitions=[no_strength]),ElectronicSpectrum(transitions=[weighted])])
    assert first_spectrum(doc) == ('UV-Vis',1)
    assert first_spectrum(doc, 'UV-Vis') == ('UV-Vis',1)
    assert len(doc.electronic_spectra[0].transitions) == 1


def test_welcome_reflows_before_scroll_ranges_are_updated():
    from PySide6.QtWidgets import QApplication
    from lele.welcome import WelcomePage

    app = QApplication.instance() or QApplication([])
    page = WelcomePage()
    try:
        # Reproduce a wide system font without requiring it on the runner.
        for group in page.shortcut_groups:
            group.setMinimumWidth(180)
        page.resize(1020, 600)
        page.show()
        app.processEvents()
        assert page._columns == 4
        for width, expected in ((760, 2), (510, 1), (1020, 4), (760, 2)):
            page.resize(width, 600)
            app.processEvents()
            assert page._columns == expected
            assert page.horizontalScrollBar().maximum() == 0
            assert page.body.width() == page.viewport().width()
    finally:
        page.close()
        page.deleteLater()
