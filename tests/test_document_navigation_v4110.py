from pathlib import Path

import pytest
from PySide6.QtCore import Qt

from lele.core import Document, Frame
from lele.formats import load_document
from lele.view_location import ViewLocation
from test_hydrogen_bonds_and_views_v203 import camera_values, energy_item, set_camera
from test_periodic_fragment_ui_v171 import gui


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def test_subsequence_survives_a_new_file_batch_and_project_reopen(gui, tmp_path):
    window = gui.window
    assert window._unload_document(window.doc)
    a = Document(tmp_path/'a.xyz', 'XYZ', [Frame(['C'], [[i, 0, 0]]) for i in range(7)])
    b = Document(tmp_path/'b.xyz', 'XYZ', [Frame(['H'], [[3, 1, 0]])])
    window._attach_loaded_document(a)
    window._set_option('style', 'Space filling')
    window._set_option('labels', 'Index')
    subset = (0, 2, 4, 6)
    window._jump_to_result_sequence(a, 4, subset, 'Even frames')
    window._attach_loaded_document(b)
    assert window.render_options.style == 'Ball and stick' and window.render_options.labels == 'None'
    def check_a():
        assert window.frame_index == 4 and window.frame is window.doc.frames[4]
        assert tuple(window._navigation_indices()) == subset and window.frame_spin.value() == 3
        assert window._result_sequence[2] == 'Even frames'
        assert window.render_options.style == 'Space filling' and window.render_options.labels == 'Index'
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(0))
    check_a()
    state = window._batch_scene_snapshot()
    window.change_frame(1, switch_doc=0)
    window.change_frame(0, switch_doc=1)
    window._restore_batch_scene(state)
    check_a()
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(1))
    assert window.save_project_to(tmp_path/'views.lele')
    assert window._load_project_path(tmp_path/'views.lele')
    assert window.current_doc == 3 and window.render_options.labels == 'None'
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(2))
    check_a()


def test_heading_recovers_vibration_camera_and_energy_project_recovers_row(gui, tmp_path):
    window = gui.window
    assert window._unload_document(window.doc)
    vibr = load_document(EXAMPLES/'synthetic_opt_freq.log')
    energies = load_document(EXAMPLES/'synthetic_xtb_energy_only_v1111.out')
    window._attach_loaded_document(vibr)
    window.select_vibration(0, 0, 0, autoplay=False)
    set_camera(window)
    saved = camera_values(window, False)
    window._attach_loaded_document(energies)
    window.files_tree.setCurrentItem(energy_item(window.files_tree.topLevelItem(1)))
    step = window._energy_only_context[1]
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(0))
    assert window._active_vibration == (0, 0, 0)
    assert camera_values(window, False) == saved
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(1))
    assert window.frame is None and window._energy_only_context == (1, step)
    assert window.save_project_to(tmp_path/'modes.lele')
    assert window._load_project_path(tmp_path/'modes.lele')
    assert window._energy_only_context == (3, step)
    assert window.files_tree.currentItem().data(0, Qt.ItemDataRole.UserRole) == (3, 'energy', step)
    window.files_tree.setCurrentItem(window.files_tree.topLevelItem(2))
    assert window._active_vibration == (2, 0, 0)
    for key, value in camera_values(window, False).items():
        assert value == pytest.approx(saved[key], abs=1.e-12)


@pytest.mark.parametrize('invalid', [{'frame': -1}, {'frame': True}, {'sequence': [0, 2]},
                                     {'vibration': (0, 0)}, {'energy_step': 1}])
def test_invalid_project_location_is_rejected_before_activation(invalid):
    doc = Document(Path('a.xyz'), 'XYZ', [Frame(['C'], [[0., 0., 0.]])])
    with pytest.raises(ValueError):
        ViewLocation.from_record(invalid, doc)
