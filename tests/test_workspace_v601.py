"""LELE 6.0.1 — native key dispatch, background persistence and real viewport pixels."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel, QStyle
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow

from lele import APP_TITLE
from lele.animation_export import GifSettings, export_animation_gif
from lele.backgrounds import (BACKGROUND_PRESETS, GRADIENT_MODES, apply_background,
                              background_lightness, option_background, scene_background)
from lele.core import Frame
from lele.formats import load_document
from lele.overall_settings import apply_defaults, capture
from lele.png_export import PngSettings, content_box, export_png
from lele.project_file import load_project, save_project
from lele.render_options import RenderOptions
from lele.renderer import MoleculeRenderer
from lele.style_presets import snapshot, validate_preset
from lele.window_caption import document_title
from lele.workspace_keys import TAB_KEYS
from test_periodic_fragment_ui_v171 import gui

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def test_shortcuts_and_document_view_in_live_window():
    from lele.app import LELEWindow
    app = QApplication.instance() or QApplication(['LELE'])
    w = LELEWindow()
    w._backend_state = 'ready'
    w.show()
    app.processEvents()
    try:
        assert any(l.text() == 'Drop files/folders here' for l in w.findChildren(QLabel))
        first = EXAMPLES / 'water_trajectory.xyz'
        w._open_path_now(first)
        w.activateWindow()
        app.processEvents()
        app.processEvents()
        assert w.windowTitle() == f'{APP_TITLE}  ·  {first}'
        assert w._caption.title.toolTip() == w.windowTitle()
        assert w.add_atom_action.shortcut() == QKeySequence('Ctrl+Shift+A')
        bindings = {}

        def register(seq, description):
            key = seq.toString(QKeySequence.SequenceFormat.PortableText)
            assert key and key not in bindings, (key, bindings.get(key), description)
            bindings[key] = description

        def alt(key):
            w.vtk.setFocus()
            QTest.keyClick(w.vtk, getattr(Qt.Key, 'Key_' + key), Qt.KeyboardModifier.AltModifier)
            app.processEvents()

        def check_underline(bar):
            assert bar.style().styleHint(QStyle.StyleHint.SH_UnderlineShortcut, None, bar)

        for a in w.findChildren(QAction):
            for seq in a.shortcuts():
                register(seq, a.text())
        for button in w.findChildren(QAbstractButton):
            if not button.shortcut().isEmpty():
                register(button.shortcut(), button.text())
        for shortcut in w.findChildren(QShortcut):
            for seq in shortcut.keys():
                register(seq, shortcut.objectName())

        check_underline(w.menuBar())
        menus = (w.file_menu, w.edit_menu, w.analysis_menu, w.help_menu)
        for menu, key in zip(menus, 'FEAH'):
            seq = QKeySequence.mnemonic(menu.title())
            assert seq == QKeySequence('Alt+' + key)
            register(seq, menu.title())
            alt(key)
            assert menu.isVisible(), (key, app.activeWindow(), app.focusWidget())
            menu.close()
            app.processEvents()
        seen = set()
        for tabs in (w.sidebar_tabs, w.bottom_control_tabs, w.tabs, w.selection_tabs):
            check_underline(tabs.tabBar())
            for i in range(tabs.count()):
                name = tabs.tabText(i)
                key = TAB_KEYS[name]
                seen.add(name)
                seq = QKeySequence.mnemonic(tabs.tabBar().tabText(i))
                assert seq == QKeySequence('Alt+' + key)
                assert 'Alt+' + key in tabs.tabToolTip(i)
                register(seq, name)
                tabs.setCurrentIndex((i + 1) % tabs.count())
                alt(key)
                assert tabs.currentIndex() == i
        assert seen == set(TAB_KEYS) and len(seen) == 16
        assert 'Alt+S' not in bindings and 'Ins' not in bindings
        assert bindings['Ctrl+S'] == 'Save PNG…'
        before = [tabs.currentIndex() for tabs in w.findChildren(type(w.tabs))]
        vtk_chars = []
        interactor = w.vtk.GetRenderWindow().GetInteractor()
        observer = interactor.AddObserver('CharEvent', lambda obj, _: vtk_chars.append(obj.GetKeySym()))
        alt('S')
        interactor.RemoveObserver(observer)
        assert 's' not in vtk_chars
        assert not any(menu.isVisible() for menu in menus)
        assert before == [tabs.currentIndex() for tabs in w.findChildren(type(w.tabs))]
        w.tabs.setTabText(0, 'Coordinates (reference)')
        assert w.tabs.tabBar().tabText(0) == '&Coordinates (reference)'
        w.tabs.setTabText(0, 'Coordinates')
        w.bg_preset.setCurrentText('Glacier')
        saved = scene_background(w.scene)
        w.change_frame(1)
        assert scene_background(w.scene) == saved
        w._open_path_now(EXAMPLES / 'water.xyz')
        assert w.bg_mode.currentText() == 'Solid'
        assert not w.scene.GetGradientBackground()
        w.change_frame(0, switch_doc=0)
        assert w.bg_preset.currentText() == 'Glacier' and scene_background(w.scene) == saved
    finally:
        for doc in w.documents:
            doc.modified = False
        w.close()
        w.deleteLater()
        app.processEvents()


def test_windows_path_from_portable_project_is_not_duplicated():
    path = r'D:\simulations\优化\OUTCAR'
    doc = SimpleNamespace(project_original_path=path, path=Path('OUTCAR'), ssneb=None)
    assert document_title(doc) == f'{APP_TITLE}  ·  {path}'
    doc.ssneb = {}
    assert document_title(doc) == f'{APP_TITLE}  ·  {path} (SSNEB path)'


def test_background_controls_skip_geometry_and_surface_build(gui):
    w = gui.window
    options = w.render_options
    initial = w.renderer.drag_atom_points[0][0]
    with patch.object(w.renderer, 'set_scene', side_effect=AssertionError('scene rebuilt')):
        for name, values in BACKGROUND_PRESETS.items():
            w.bg_preset.setCurrentText(name)
            assert (options.background_mode, options.background, options.background_end) == values
            assert scene_background(w.scene) == option_background(options)
        assert not w.bg_end_btn.isHidden() and not w.bg_swap.isHidden()
        w.bg_mode.setCurrentText('Horizontal')
        for btn, color in ((w.bg_btn, '#132547'), (w.bg_end_btn, '#dfecfe')):
            with patch('lele.style_actions.QColorDialog.getColor', return_value=QColor(color)):
                btn.click()
            assert btn.property('leleColor') == color
        assert w.bg_preset.currentText() == 'Custom'
        w.bg_swap.click()
        assert (options.background, options.background_end) == ('#dfecfe', '#132547')
        assert w._custom_style_state == snapshot(options)
        assert scene_background(w.scene) == option_background(options)
        assert background_lightness(scene_background(w.scene), 0, .5) > .8
        assert background_lightness(scene_background(w.scene), 1, .5) < .3
        w.bg_mode.setCurrentText('Solid')
        assert not w.scene.GetGradientBackground() and w.bg_end_btn.isHidden()
        assert w.renderer.drag_atom_points[0][0] is initial


def test_saved_background_defaults_and_legacy_presets(tmp_path):
    opts = RenderOptions(background='#001234', background_end='#fef6f8', background_mode='Glow')
    saved = snapshot(opts)
    assert validate_preset(saved) == saved
    previous = {k: v for k, v in saved.items() if k not in ('background_mode', 'background_end')}
    assert validate_preset(previous) == snapshot(RenderOptions(background='#001234'))
    for key, bad in (('background_mode', 'Diagonal'), ('background_end', '#fedx21')):
        with pytest.raises(ValueError):
            validate_preset({**saved, key: bad})
        with pytest.raises(ValueError):
            RenderOptions(**{key: bad})
    doc = load_document(EXAMPLES / 'water.xyz')
    restored = RenderOptions()
    apply_defaults(restored, doc.frames[0], capture(opts, doc.frames[0], {}))
    assert snapshot(restored) == saved
    path = tmp_path / 'gradient.lele'
    save_project(path, dict(documents=[dict(document=doc, options=opts, frame_index=0)],
                            current_document=0, selection=[]))
    assert snapshot(load_project(path)['documents'][0]['options']) == saved


@pytest.mark.parametrize('mode', GRADIENT_MODES)
def test_gradient_png_blank_crop_and_restoration(tmp_path, mode):
    scene = vtkRenderer()
    window = vtkRenderWindow()
    window.SetOffScreenRendering(True)
    window.SetMultiSamples(0)
    window.SetSize(180, 120)
    window.AddRenderer(scene)
    try:
        draw = MoleculeRenderer(scene)
        opts = draw.options = RenderOptions(background='#10243B', background_end='#F7FAFE',
                                            background_mode=mode, axes_position='Off')
        apply_background(scene, opts)
        window.Render()
        expected = option_background(opts)
        assert scene_background(scene) == expected
        path = tmp_path / 'sample.png'
        export_png(path, window, PngSettings(315, 210, 2, white_background=False))
        with Image.open(path) as img:
            assert content_box(img, expected) is None
            assert max(c[1]-c[0] for c in img.getextrema()) > 150
        draw.set_scene(Frame(['O'], [[0, 0, 0]]), reset_camera=True)
        scene.GetActiveCamera().Zoom(.65)
        window.Render()
        export_png(path, window, PngSettings(315, 210, 2, cropped=True, white_background=False))
        with Image.open(path) as img:
            assert 10 < img.width < 315 and 10 < img.height < 210
        export_png(path, window, PngSettings(180, 120, 1, white_background=True))
        with Image.open(path) as img:
            assert img.getpixel((0, 0))[:3] == (255, 255, 255)
        assert scene_background(scene) == expected
    finally:
        window.Finalize()


@pytest.mark.parametrize('white,cropped', [(True, False), (False, False), (False, True)])
def test_gradient_animation_export(tmp_path, white, cropped):
    path = tmp_path / 'gradient.gif'
    opts = RenderOptions(background='#162031', background_end='#7CCFFF',
                         background_mode='Horizontal', axes_position='Off')
    settings = GifSettings(width=160, height=100, supersample=1, last_frame=2,
                           white_background=white, cropped=cropped)
    doc = load_document(EXAMPLES / 'water_trajectory.xyz')
    assert export_animation_gif(path, doc, settings, opts) == 2
    with Image.open(path) as gif:
        assert gif.n_frames == 2
        if cropped:
            assert 5 < gif.width < 160 and 5 < gif.height < 100
        else:
            with gif.convert('RGB') as img:
                left, right = img.getpixel((0, 0)), img.getpixel((159, 0))
                if white:
                    assert left == right == (255, 255, 255)
                else:
                    assert right[1] - left[1] > 100
    assert opts.background_mode == 'Horizontal' and opts.background == '#162031'

