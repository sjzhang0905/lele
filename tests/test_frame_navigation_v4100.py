from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
import pytest

from lele.frame_navigation import TrajectoryNavigation
from test_periodic_fragment_ui_v171 import gui


def test_sequence_selection_order_and_large_frame_lookup():
    frames = [SimpleNamespace(info={'stage_index': i % 2}) for i in range(10001)]
    frames[1].info['series_key'] = frames[7].info['series_key'] = 'MD'
    nav = TrajectoryNavigation(frames)
    stage = nav.sequence_for(9998)
    assert stage.frame_at(4999) == 9998
    assert stage.index(9998) == 4999
    assert stage.step(10000, 1, wrap=True) == 0
    assert stage.step(0, -1) == 0
    assert nav.sequence_for(7) == (1, 7)
    subset = nav.shared_sequence([9, 7, 2])
    assert nav.sequence_for(7, selected=subset) is subset
    assert nav.sequence_for(1, selected=subset) is nav.series['MD']
    assert nav.shared_sequence((9, 7, 2)) is subset


@pytest.mark.parametrize('source', ['synthetic_opt_freq.log', 'synthetic_vasp_geometry_only_v210.XDATCAR'])
def test_slider_browses_loaded_optimization_and_md(gui, source):
    from lele.formats import load_document
    from lele.workflow_ui import frame_tree_item
    window = gui.window
    document = load_document(Path(__file__).resolve().parents[1] / 'examples' / source)
    window.documents = [document]
    window.files_tree.clear()
    window._add_document_tree(0, document)
    window.change_frame(0, switch_doc=0)
    slider = window.frame_slider
    sequence = window._navigation_indices()
    assert slider.isEnabled() and slider.maximum() == len(sequence) >= 2
    camera = window.scene.GetActiveCamera()
    pose = camera.GetPosition(), camera.GetFocalPoint()
    window.toggle_play()
    slider.setSliderDown(True)
    assert not window.playback.isActive()
    slider.setSliderPosition(slider.maximum())
    QTest.qWait(90)
    assert window.frame_index == sequence[-1] and window.renderer.source_frame is document.frames[sequence[-1]]
    assert window.frame_spin.value() == slider.value() == len(sequence)
    target = frame_tree_item(window, 0, sequence, sequence[-1], window.files_tree.topLevelItem(0))
    assert window.files_tree.currentItem() == target
    slider.setSliderPosition(1)
    slider.setSliderDown(False)
    assert window.frame_index == sequence[0]
    window.frame_spin.setValue(2)
    assert slider.value() == 2
    QTest.keyClick(slider, Qt.Key.Key_Home)
    assert window.frame_index == sequence[0]
    assert (camera.GetPosition(), camera.GetFocalPoint()) == pose


def test_scrub_uses_subset_and_discards_queued_frame_when_switching(gui):
    from lele.core import Document, Frame
    w = gui.window
    first = Document(Path('A.xyz'), 'XYZ', [Frame(['H'], [[0, 0, z]]) for z in range(8)])
    other = Document(Path('B.xyz'), 'XYZ', [Frame(['He'], [[1, 0, 0]])])
    w.documents = [first, other]
    w.files_tree.clear()
    for index, doc in enumerate(w.documents):
        w._add_document_tree(index, doc)
    w._jump_to_result_sequence(first, 0, (0, 4, 7), 'Selected trajectory')
    slider = w.frame_slider
    emitted = []
    slider.frameRequested.connect(emitted.append)
    slider.setSliderDown(True)
    slider.setSliderPosition(2)
    slider.setSliderPosition(3)
    slider.setSliderDown(False)
    assert emitted == [3] and w.frame_index == 7
    slider.setSliderDown(True)
    slider.setSliderPosition(1)
    w.change_frame(0, switch_doc=1)
    QTest.qWait(90)
    assert emitted == [3] and w.doc is other and w.frame_index == 0
    assert not slider.isEnabled() and not slider.isSliderDown()
    assert slider.minimum() == slider.maximum() == 1
    w._show_no_loaded_documents()
    assert not slider.isEnabled()


def test_slider_disabled_for_vibration(gui):
    gui.attach_vibrations()
    w = gui.window
    w.select_vibration(0, 0, 0, autoplay=False)
    assert not w.frame_slider.isEnabled()
    w.change_frame(0)
    assert w.frame_slider.isEnabled()
