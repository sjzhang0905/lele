"""Desktop resources, menu spacing, load status and one-shot Scene backgrounds."""
from pathlib import Path
from random import Random, getstate
import struct
from unittest.mock import Mock, patch
from xml.etree import ElementTree

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle

from lele.backgrounds import (BACKGROUND_MODES, GRADIENT_MODES, option_background,
                              random_background, scene_background, validate_background)
from lele.project_file import load_project, save_project
from lele.render_options import RenderOptions
from lele.style_presets import snapshot
from lele.theme import FEATHER
from test_compact_panels_v431 import check_row, show_page
from test_periodic_fragment_ui_v171 import gui
from test_workspace_v602 import show
from tools.pyinstaller.install_start_assets import REQUIRED, group_sizes, install_tiles


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'lele' / 'assets'
EXAMPLES = ROOT / 'examples'


def test_native_icon_and_visual_manifest(tmp_path, gui):
    ico = QIcon(str(ASSETS / 'lele.ico'))
    assert {size.width() for size in ico.availableSizes()} == REQUIRED
    for side in REQUIRED:
        assert not ico.pixmap(side, side).isNull()
    # Windows stores 14-byte group entries, not 16-byte ICO file entries.
    icon = (ASSETS / 'lele.ico').read_bytes()
    group = bytearray(icon[:6])
    for i in range(struct.unpack_from('<H', icon, 4)[0]):
        start = 6 + 16*i
        group.extend(icon[start:start+12])
        group.extend(struct.pack('<H', i+1))
        length, offset = struct.unpack_from('<II', icon, start+8)
        png = QImage.fromData(icon[offset:offset+length])
        assert png.width() == png.height() == (icon[start] or 256)
    assert group_sizes(group) == REQUIRED
    with pytest.raises(ValueError):
        group_sizes(group[:-1])
    bird = QImage(str(ASSETS / 'lele_icon.png'))
    assert bird.hasAlphaChannel() and bird.pixelColor(0, 0).alpha() == 0
    opaque = [(x, y) for x in range(256) for y in range(256)
              if bird.pixelColor(x, y).alpha() >= 128]
    for coords in zip(*opaque):
        assert max(coords) - min(coords) >= 240
        assert min(coords) > 0 and max(coords) < 255
    assert FEATHER == '#C3C0DA'
    assert any(bird.pixelColor(x, y).name().upper() == FEATHER for x, y in opaque)
    # Confirm that portable paths are relative to the EXE even with Unicode.
    exe = tmp_path / '测试 directory' / 'LELE.exe'
    exe.parent.mkdir()
    exe.write_bytes(b'fixture')
    install_tiles(exe)
    assert exe.read_bytes() == b'fixture'
    tile = ElementTree.parse(exe.with_suffix('.VisualElementsManifest.xml')).find('VisualElements')
    assert tile.attrib['ShowNameOnSquare150x150Logo'] == 'off'
    for side in (70, 150):
        rel = tile.attrib[f'Square{side}x{side}Logo'].replace('\\', '/')
        img = QImage(str(exe.parent / rel))
        assert img.width() == img.height() == side and img.hasAlphaChannel()
    for file in ('build_windows.bat', '.github/workflows/windows-build.yml'):
        commands = (ROOT / file).read_text().replace('\\', '/')
        assert commands.index('--icon') < commands.index('tools/pyinstaller/install_start_assets.py')


@pytest.mark.parametrize('style', ['Fusion', 'Windows'])
def test_left_packed_menus_and_scene_controls(gui, style):
    app = QApplication.instance()
    original = app.style().objectName()
    try:
        app.setStyle(style)
        w = show(gui, 1280, 768)
        page = show_page(app, w.bottom_control_tabs, 'Scene')
        w.bg_preset.setCurrentText('Glacier')
        positions = []
        for width in [295, 410]:
            w.centralWidget().setSizes([width, 1280 - width])
            app.processEvents()
            bar = w.menuBar()
            rects = [bar.actionGeometry(action) for action in bar.actions()]
            spacing = bar.style().pixelMetric(QStyle.PixelMetric.PM_MenuBarItemSpacing, None, bar)
            assert 0 <= rects[0].left() <= spacing + 1
            assert all(b.left() - a.right() - 1 == spacing for a, b in zip(rects, rects[1:]))
            assert rects[-1].right() < bar.width()
            positions.append(rects)
            check_row(page, [w.bg_preset, w.bg_random])
            check_row(page, [w.bg_mode, w.bg_btn, w.bg_swap, w.bg_end_btn])
        assert positions[0] == positions[1]
    finally:
        app.setStyle(original)


def test_open_does_not_echo_filename_and_counts(gui):
    w = show(gui)
    log = []
    w.statusBar().messageChanged.connect(log.append)
    for filename in ('water.xyz', 'water_trajectory.xyz', 'SrTiO3_polyhedra.POSCAR'):
        w.statusBar().showMessage('Loading ' + filename + '…')
        w._open_path_now(EXAMPLES / filename)
        gui.app.processEvents()
        assert w.doc.path.name == filename
        assert not w.statusBar().currentMessage() and not w.statusBar().isVisible()
        assert not w.footer_row.toolTip()
        assert w.summary_label.text().startswith(f'Atoms {len(w.frame.symbols)} ')
    assert not any(m.startswith('Opened ') for m in log)
    w.statusBar().showMessage('Example warning', 5000)
    assert w.statusBar().currentMessage() == 'Example warning'
    assert not w.statusBar().isVisible() and not w.footer_row.toolTip()


@pytest.mark.parametrize('mode', BACKGROUND_MODES)
def test_random_palette_preserves_mode_and_random_stream(mode):
    opt = RenderOptions(background_mode=mode)
    state = getstate()
    random_background(opt)
    assert state == getstate()
    rng = Random(603)
    for _ in range(80):
        old = opt.background
        picked, first, end = random_background(opt, rng=rng)
        validate_background(picked, first, end)
        assert picked == mode and first.lower() != old.lower()
        if mode != 'Solid':
            assert first != end
        else:
            assert end == opt.background_end
        opt.background, opt.background_end = first, end
    with pytest.raises(ValueError):
        random_background(opt, kind='unsupported')


def test_random_uses_one_render_and_keeps_geometry(gui):
    w = show(gui)
    show_page(gui.app, w.bottom_control_tabs, 'Scene')
    assert w.bg_random.isVisible()
    assert w.bg_mode.currentText() == 'Solid'
    point = w.renderer.drag_atom_points[0][0]
    rw = w.vtk.GetRenderWindow()
    with patch.object(w.renderer, 'set_scene', side_effect=AssertionError('geometry rebuilt')), \
            patch.object(rw, 'Render', Mock()) as draw:
        QTest.mouseClick(w.bg_random, Qt.MouseButton.LeftButton)
        draw.assert_called_once_with()
        assert w.bg_mode.currentText() == 'Solid' and w.bg_end_btn.isHidden()
        assert w.render_options.background.lower() != '#ffffff'
        solid, gradient = w.bg_random.menu().actions()
        gradient.trigger()
        assert draw.call_count == 2 and w.bg_mode.currentText() in GRADIENT_MODES
        assert w.bg_preset.currentText() == 'Custom' and not w.bg_end_btn.isHidden()
        prev = w.bg_mode.currentText()
        w.bg_random.click()
        assert draw.call_count == 3 and w.bg_mode.currentText() == prev
        assert scene_background(w.scene) == option_background(w.render_options)
        assert w._custom_style_state == snapshot(w.render_options)
        solid.trigger()
        assert draw.call_count == 4 and w.bg_mode.currentText() == 'Solid'
        assert w.renderer.drag_atom_points[0][0] is point


def test_random_gradient_survives_frames_documents_and_project(gui, tmp_path):
    w = show(gui)
    w._open_path_now(EXAMPLES / 'water_trajectory.xyz')
    index = w.current_doc
    w.bg_random.menu().actions()[1].trigger()
    saved = scene_background(w.scene)
    path = tmp_path / 'random.lele'
    save_project(path, dict(documents=[dict(document=w.doc, options=w.render_options, frame_index=0)],
                            current_document=0, selection=[]))
    assert option_background(load_project(path)['documents'][0]['options']) == saved
    w.change_frame(0)
    w.change_frame(1)
    assert scene_background(w.scene) == saved
    w._open_path_now(EXAMPLES / 'water.xyz')
    assert w.bg_mode.currentText() == 'Solid'
    w.change_frame(0, switch_doc=index)
    assert scene_background(w.scene) == saved
    assert w.bg_preset.currentText() == 'Custom'

