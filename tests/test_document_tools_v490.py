"""New-document state, visible controls and repeated canvas placement."""
from copy import deepcopy
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtWidgets import QPushButton

from lele.document_display import change_bond_search
from lele.render_options import RenderOptions
from lele.style_presets import DEFAULT_PRESET
from test_drop_loading_v357 import drop, wait_for
from test_periodic_fragment_ui_v171 import gui


@pytest.mark.parametrize('entry', ['open', 'drop'])
def test_new_document_owns_defaults_and_renderer(gui, tmp_path, entry):
    w = gui.window
    if entry == 'drop':
        w._backend_state = 'ready'
        w._pending_open_paths = []
    w.preset_combo.setCurrentIndex(w.preset_combo.findData('Space filling (VESTA)'))
    w.atom_slider.setValue(145)
    w.label_combo.setCurrentText('Index (1..N)')
    w.volume_check.setChecked(False)
    w.light_actions[0].setChecked(False)
    w.fps_spin.setValue(23)
    w.vibration_controls.arrows_check.setChecked(True)
    w.vibration_controls.amplitude.setValue(.85)
    w.show_plane_check.setChecked(False)
    w._set_option('background', '#123456')
    w._set_option('element_colors', {'C': '#123456'})
    gui.select([0])
    panel = w.atom_panel
    panel.representation_combo.setCurrentIndex(panel.representation_combo.findData('Space filling'))
    panel.size_spin.setValue(1.7)
    assert w.frame.atom_appearance[0].representation == 'Space filling'
    old = deepcopy(w.render_options)
    camera = w.scene.GetActiveCamera()
    camera.SetWindowCenter(.22, -.15)
    camera.SetViewAngle(48)
    path = tmp_path / 'fresh.xyz'
    path.write_text('2\nnext\nC 0 0 0\nH 1 0 0\n')
    if entry == 'open':
        w._open_path_now(path)
    else:
        mime, event = drop([path])
        w.dropEvent(event)
        assert event.isAccepted()
        wait_for(lambda: len(w.documents) == 2 and getattr(w, '_file_load_active', None) is None)
    assert w.render_options == RenderOptions()
    assert w.renderer.options is w.render_options
    assert w.preset_combo.currentData() == DEFAULT_PRESET
    assert w.style_combo.currentText() == 'Ball and stick' and w.bond_check.isChecked()
    assert w.volume_check.isChecked() and w.label_combo.currentText() == 'None'
    assert not w.frame.atom_appearance and not w.selection and not w.renderer._label_actors
    assert w.renderer._atom_style(w.frame, 0) == 'Ball and stick'
    assert w.renderer._atom_display_radius(w.frame, 0) < .5
    assert w.fps_spin.value() == 6 and w.show_plane_check.isChecked()
    assert w.vibration_controls.amplitude.value() == .35 and not w.vibration_controls.arrows_check.isChecked()
    assert panel.representation_combo.currentData() == 'Global' and panel.size_spin.value() == 1.
    assert camera.GetWindowCenter() == (0., 0.) and camera.GetViewAngle() == 30.
    w.change_frame(0, switch_doc=0)
    assert w.render_options == old and w.renderer._atom_style(w.frame, 0) == 'Space filling'
    assert w.fps_spin.value() == 23 and not w.show_plane_check.isChecked()
    assert w.vibration_controls.amplitude.value() == .85 and w.vibration_controls.arrows_check.isChecked()
    assert camera.GetWindowCenter() == (.22, -.15) and camera.GetViewAngle() == 48.


def test_add_atom_menu_palette_survives_switching_element_and_canvas_clicks(gui):
    w = gui.window
    assert w.add_atom_action in w.edit_menu.actions()
    assert not any(b.text() == 'Add atom…' for b in w.findChildren(QPushButton))
    w.add_atom_action.trigger()
    table = w._element_picker
    assert table.isVisible() and not table.isModal()
    n = len(w.frame.symbols)
    with patch.object(w, '_placement_point', side_effect=[np.array([i, 1., 0.]) for i in (1., 2., 3.)]):
        table.buttons['O'].click()
        w.vtk.atomClick.emit(5., 5.)
        w.vtk.atomClick.emit(10., 5.)
        w.add_atom_action.trigger()
        assert w._element_picker is table and table.isVisible()
        table.buttons['H'].click()
        w.vtk.atomClick.emit(15., 5.)
    assert table.isVisible() and table.buttons['H'].isChecked()
    assert w.frame.symbols[n:] == ['O', 'O', 'H']
    w.undo_edit()
    assert w.frame.symbols[n:] == ['O', 'O']
    table.close()
    assert not w._adding_element and w._element_picker is None


def test_connectivity_rule_updates_do_not_need_a_window():
    from lele.core import Frame
    frame = Frame(['H', 'H'], [[0., 0., 0.], [0., 0., .75]], bond_added={(0, 1)})
    frame.bond_snapshot = frozenset()
    opts = RenderOptions()
    assert not change_bond_search(opts, 'bond_cutoff', .93, [frame])
    assert frame.bond_snapshot == frozenset()
    assert change_bond_search(opts, 'bond_model', 'Covalent radii', [frame])
    assert opts.bond_cutoff == 1.18 and frame.bond_snapshot is None
    assert frame.info['bond_model'] == 'Covalent radii' and frame.bond_added == {(0, 1)}


def test_over_budget_project_keeps_current_scene(gui, tmp_path):
    from lele.project_file import save_project
    w = gui.window
    old_doc, options = w.doc, w.render_options
    path = save_project(tmp_path / 'saved.lele', w._project_state())
    with patch('lele.project_limits.available_bytes', return_value=32), patch('lele.project_actions.QMessageBox.warning') as warning:
        assert not w._load_project_path(path)
    assert warning.called and w.documents == [old_doc] and w.render_options is options


def test_palette_places_first_atom_on_welcome_and_stays_open(gui):
    w = gui.window
    assert w._unload_document(w.doc) and w.doc is None
    w.add_atom_action.trigger()
    picker = w._element_picker
    with patch.object(w, '_placement_point', side_effect=[np.zeros(3), np.ones(3)]):
        picker.buttons['Cu'].click()
        w.vtk.atomClick.emit(6., 5.)
        assert picker.isVisible() and picker.buttons['Cu'].isChecked()
        picker.buttons['O'].click()
        w.vtk.atomClick.emit(7., 5.)
    assert w.frame.symbols == ['Cu', 'O']
    picker.close()
    assert w._adding_element is None


@pytest.mark.parametrize('mode', ['Direct', 'Cartesian'])
def test_poscar_export_through_named_input_button(gui, tmp_path, mode):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMessageBox
    from lele.formats import load_document
    from test_input_groups_v490 import write_source, GROUPS
    w = gui.window
    w._open_path_now(write_source(tmp_path / 'CONTCAR'))
    destination = tmp_path / 'export'
    def select_group():
        box = next(box for box in w.findChildren(QMessageBox) if box.isVisible())
        next(b for b in box.buttons() if b.text().replace('&', '') == 'Match input groups').click()
    with patch('lele.app.QInputDialog.getItem', return_value=(f'POSCAR {mode} (POSCAR)', True)), \
            patch('lele.app.QFileDialog.getSaveFileName', return_value=(str(destination), '')):
        QTimer.singleShot(0, select_group)
        w.export_dialog()
    exported = load_document(tmp_path / 'POSCARexport').frames[0]
    assert exported.info['poscar_groups'] == GROUPS
