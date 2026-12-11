"""Loaded-only SSNEB selection and consistent frame-to-canvas updates."""
from pathlib import Path
import zipfile

import numpy as np
import pytest
from PySide6.QtCore import Qt
from lele.formats import load_document
from lele.frame_scene import FrameSceneState
from lele.neb_input_dialog import VaspNebInputDialog
from lele.ssneb import build_ssneb_path
from test_multireference_ssneb_v560 import band_files
from test_periodic_fragment_ui_v171 import gui


def test_ssneb_zip_redirects_to_loaded_outputs_without_reading_outcars(tmp_path, monkeypatch):
    archive = tmp_path/'neb.zip'
    with zipfile.ZipFile(archive, 'w') as zipped:
        zipped.writestr('run/00/OUTCAR', 'unread member')
        zipped.writestr('run/OUTCAR2', 'unread member')
    def unexpected(*args, **kwargs):
        pytest.fail('Opening an SSNEB ZIP must not read the image contents')
    monkeypatch.setattr(zipfile.ZipFile, 'open', unexpected)
    with pytest.raises(ValueError, match='load the individual OUTCAR'):
        load_document(archive)


def test_unchecked_image_gap_survives_unlink_and_in_memory_edits(tmp_path):
    paths = band_files(tmp_path, endpoint=True, grouped=True)
    docs = {int(path.parent.name):load_document(path) for path in paths}
    for path in paths:
        path.unlink()
    band = build_ssneb_path([docs[3], docs[1], docs[0]])
    assert band.numbers == (0, 1, 3)
    assert band.missing == [2] and band.steps == (1, 2, 4)
    assert np.isnan(band.path_data(2)['distance'][-1])
    assert band.path_data(2)['barriers'] is None
    original = band.at(1, 2)
    docs[1].frames[1].positions[:] = 20
    docs[1].frames[1].info['ssneb_distances_angle'][0] = 100
    assert original.positions[0,0] == pytest.approx(.1)
    assert original.info['ssneb_distances_angle'][0] == 1.
    docs[1].modified = True
    with pytest.raises(ValueError, match='printed energy'):
        build_ssneb_path([docs[0], docs[1]])


def test_numbering_uses_original_windows_path_and_allows_explicit_row_order(tmp_path):
    docs = [load_document(p) for p in reversed(band_files(tmp_path, endpoint=True))]
    for i, doc in enumerate(docs):
        doc.project_original_path = f'C:\\band\\{i:02d}\\OUTCAR'
        doc.path = tmp_path/'restored'/'OUTCAR'
    band = build_ssneb_path([docs[3], docs[1], docs[0], docs[2]])
    assert band.numbers == (0,1,2,3)
    assert band.files[2] == r'C:\band\02\OUTCAR'
    for doc, name in zip(docs, ('IS', 'a', 'b', 'FS')):
        doc.project_original_path = None
        doc.path = tmp_path/name/'OUTCAR'
    with pytest.raises(ValueError, match='no image number'):
        build_ssneb_path(docs)
    manual = build_ssneb_path(docs, use_path_numbers=False)
    assert list(manual.files.values()) == [str(d.path) for d in docs]
    assert manual.path_data(4)['barriers'] == pytest.approx((1.996, 2.996))


def test_menu_rebuilds_from_checked_documents_and_can_cancel(gui, tmp_path, monkeypatch):
    from lele.core import Document, Frame
    window = gui.window
    xyz = Document(tmp_path/'other.xyz', 'XYZ', [Frame(['H'], [[0,0,0]])])
    window._attach_loaded_document(xyz)
    assert not window.ssneb_action.isEnabled()
    paths = list(reversed(band_files(tmp_path, endpoint=True)))
    for n, path in enumerate(paths):
        window._open_path_now(path)
        assert window.ssneb_action.isEnabled() == (n >= 1)
    def choose(chooser):
        assert chooser.solid_state and len(chooser.documents) == 4
        chooser.files.item(2).setCheckState(Qt.CheckState.Unchecked)
        chooser.energy.setCurrentIndex(chooser.energy.findData('E0'))
        chooser.build()
        return chooser.result()
    monkeypatch.setattr(VaspNebInputDialog, 'exec', choose)
    window.ssneb_action.trigger()
    result = window.doc
    dialog = window._analysis_windows[-1]
    assert dialog.energy.currentText()=='E0'
    assert result.ssneb.numbers == (0,1,3)
    dialog.close()
    before = len(window.documents)
    monkeypatch.setattr(VaspNebInputDialog, 'exec', lambda chooser: chooser.DialogCode.Rejected)
    window.ssneb_action.trigger()
    assert len(window.documents)==before and window.doc is result
    reopened = window.show_ssneb(result)
    assert reopened.band is result.ssneb
    reopened.close()


def test_frame_state_rejects_previous_target_and_synchronizes_canvas(gui,tmp_path):
    from lele.core import Document, Frame
    w = gui.window
    a = Document(tmp_path/'a.xyz','XYZ',
                 [Frame(['H','H'],[[0,0,0],[0,0,1]]), Frame(['Ni'],[[3,0,0]])])
    b = Document(tmp_path/'b.xyz','XYZ',[Frame(['Fe'],[[8,0,0]])])
    w._attach_loaded_document(a)
    w.change_frame(0)
    w.selection = [1,0]
    w.refresh_scene()
    old = FrameSceneState.capture(w)
    camera = w.scene.GetActiveCamera()
    camera.Azimuth(23)
    saved = camera.GetPosition()
    w.change_frame(1)
    assert not old.is_current(w)
    assert w.selection == w.renderer.selected == [0]
    assert w.renderer.source_frame is a.frames[1]
    assert w.frame_spin.value()==2
    w._attach_loaded_document(b)
    assert w.renderer.selected==[]
    live_pos = camera.GetPosition()
    w._refresh_frame_scene(old)
    assert w.renderer.source_frame is b.frames[0] and camera.GetPosition()==live_pos
    w._return_to_document(w._document_index(a))
    assert w.renderer.source_frame is a.frames[1] and w.frame_spin.value()==2
    np.testing.assert_allclose(camera.GetPosition(), saved)


def test_new_frame_selected_during_refresh_owns_the_canvas(gui,tmp_path,monkeypatch):
    from lele.core import Document, Frame
    w = gui.window
    doc = Document(tmp_path/'frames.xyz', 'XYZ',
                   [Frame(['Ni'], [[0,0,0]]), Frame(['O'], [[3,0,0]])])
    w._attach_loaded_document(doc)
    normal = w._refresh_properties
    def switch_during_refresh():
        monkeypatch.setattr(w, '_refresh_properties', normal)
        w.change_frame(1)
    monkeypatch.setattr(w, '_refresh_properties', switch_during_refresh)
    w.change_frame(0, reset_camera=True)
    assert w.frame_index == 1 and w.frame_spin.value() == 2
    assert w.renderer.source_frame is doc.frames[1]


def test_new_selection_on_same_frame_wins_during_refresh(gui,tmp_path,monkeypatch):
    from lele.core import Document, Frame
    w = gui.window
    w._attach_loaded_document(Document(tmp_path/'one.xyz','XYZ',[Frame(['Ni','N'],[[0,0,0],[1,0,0]])]))
    normal = w._refresh_properties
    def reselect():
        monkeypatch.setattr(w, '_refresh_properties', normal)
        w.selection = [1]
        w.refresh_scene()
    w.selection = [0]
    monkeypatch.setattr(w, '_refresh_properties', reselect)
    w.refresh_scene()
    assert w.selection == w.renderer.selected == [1]


def test_switching_out_of_vibration_exposes_target_geometry_to_controls(gui,tmp_path,monkeypatch):
    from lele.core import Document, Frame
    w = gui.window
    vib = load_document(Path(__file__).resolve().parents[1]/'examples'/'synthetic_opt_freq.log')
    w._attach_loaded_document(vib)
    index = w._document_index(vib)
    w.select_vibration(index,0,0,autoplay=False)
    target = Document(tmp_path/'periodic.xyz','XYZ',[Frame(['In'],[[0,0,0]],np.eye(3)*4,(True,)*3)])
    seen = []
    sync = w._sync_document_view_widgets
    def capture(state):
        if w.doc is target:
            seen.append((w._active_vibration,w.frame is target.frames[0]))
        sync(state)
    monkeypatch.setattr(w,'_sync_document_view_widgets',capture)
    w._attach_loaded_document(target)
    assert seen == [(None,True)]
    w._return_to_document(index)
    assert w._active_vibration == (index,0,0)

