"""Welcome-only playback state, placement, and first-paint import boundary."""
from hashlib import sha256
import os
import subprocess
import sys
from unittest.mock import patch

import pytest
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QLabel

from lele.app import LELEWindow
from lele.welcome import WelcomePage
from lele.welcome_music import RECORDING
from test_drop_loading_v357 import wait_for
from test_welcome_v092 import ControlledLoader, HeadlessCanvas


class Player:
    class MediaStatus:
        EndOfMedia = 1

    def __init__(self):
        self.starts = 0
        self.stopped = True
        self.url = QUrl()

    def setSource(self, url):
        self.url = url

    def play(self):
        self.starts += 1
        self.stopped = False

    def stop(self):
        self.stopped = True


def setup_player(music):
    # Use the shipped file without requiring an audio device.
    assert music._path.is_file()
    music._player = Player()
    return music._player


def test_first_paint_without_optional_modules():
    subprocess.run([sys.executable, '-c', '''
import sys
from PySide6.QtWidgets import QApplication
from lele.app import LELEWindow
app = QApplication([])
LELEWindow._start_backend_loading = lambda self: None
w = LELEWindow()
w.show()
for _ in range(5):
    app.processEvents()
assert w._startup_painted
assert w.welcome_page.music._player is None
assert not {'PySide6.QtMultimedia', 'lele.work_function', 'lele.work_function_dialog',
            'matplotlib', 'numpy', 'vtkmodules'} & sys.modules.keys()
w.close()
'''], check=True)


def test_original_welcome_recording_is_bundled():
    assert sha256(RECORDING.read_bytes()).hexdigest() == (
        '8d97b4397d75a230aa4d74a4e8a01d31a9c8054b5e509281763336e941876d13')


@pytest.mark.skipif(sys.platform != 'linux', reason='Headless Linux audio backend')
def test_headless_music_without_audio_backend_fails_gracefully():
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    env.pop('QT_AUDIO_BACKEND', None)
    subprocess.run([sys.executable, '-c', '''
import sys
from PySide6.QtWidgets import QApplication
from lele.welcome_music import WelcomeMusic
app = QApplication([])
music = WelcomeMusic()
music.button.click()
assert 'PySide6.QtMultimedia' not in sys.modules
assert not music._active and music._player is None
assert music.issue.text() == 'Audio unavailable' and music.button.isEnabled()
'''], check=True, env=env, timeout=30)


def test_music_stays_at_bottom_left_of_welcome_canvas():
    app = QApplication.instance() or QApplication([])
    page = WelcomePage()
    try:
        events = []
        page.firstPainted.connect(lambda: events.append(True))
        page.show()
        music = page.music
        assert music.parentWidget() is page and music._player is None
        credit = '波来岛PineNana《最好的朋友》'
        assert music.button.text() == '♫' and music.button.toolTip() == credit
        assert not any(credit in label.text() for label in page.findChildren(QLabel))
        assert all(t.text() != 'Shortcuts' for t in page.findChildren(QLabel))
        assert len(page.shortcut_groups) == 4
        for width, height in [(1130, 800), (540, 305), (725, 550)]:
            page.resize(width, height)
            app.processEvents()
            page.verticalScrollBar().setValue(page.verticalScrollBar().maximum())
            app.processEvents()
            assert music.isVisible() and music.geometry().bottom() == page.height() - 1
            assert music.geometry().top() > page.viewport().geometry().bottom()
            assert music.x() == 0 and music.button.x() <= 30
            assert music.button.isVisible() and not music.issue.text()
        assert len(events) == 1
        p = setup_player(music)
        music.button.click()
        assert p.starts == 1 and music._active
        assert music.button.text() == '■' and music.button.toolTip() == credit
        assert p.url == QUrl.fromLocalFile(str(RECORDING.resolve()))
        music._media_status(p.MediaStatus.EndOfMedia)
        assert not music._active and p.starts == 1
        music.button.click()
        music.button.click()
        assert p.starts == 2 and p.stopped and p.url.isEmpty()
        assert music.button.text() == '♫' and music.button.toolTip() == credit
        music._play_error(None, 'Codec unavailable')
        assert music.issue.text() and not music._active
        assert music.issue.toolTip() == 'Codec unavailable' and music.button.toolTip() == credit
        music.button.click()
        assert not music.issue.toolTip() and music.button.toolTip() == credit
    finally:
        page.close()


def test_load_stops_then_hides_song_and_never_resumes(tmp_path):
    app = QApplication.instance() or QApplication([])
    path = tmp_path/'water.xyz'
    path.write_text('3\nwater\nO 0 0 0\nH 1 0 0\nH 0 1 0\n')
    loader = ControlledLoader(auto_finish=False)
    with patch('lele.app.get_backend_loader', return_value=loader), \
            patch('lele.interaction.InteractiveVTKView', HeadlessCanvas):
        w = LELEWindow()
        try:
            w.show()
            wait_for(lambda: w._backend_state == 'loading')
            music = w.welcome_page.music
            p = setup_player(music)
            music.button.click()
            w.open_path(str(path))
            assert not music._active and p.stopped and p.url.isEmpty()
            loader.complete()
            wait_for(lambda: w.doc is not None)
            assert not music.button.isVisible() and not music.isVisible()
            w.canvas_stack.setCurrentWidget(w.welcome_page)
            app.processEvents()
            assert music.isVisible() and p.starts == 1 and not music._active
            music.button.click()
            w.canvas_stack.setCurrentWidget(w.structure_page)
            assert not music._active and not music.isVisible() and p.stopped
            w.canvas_stack.setCurrentWidget(w.welcome_page)
            music.button.click()
            w.close()
            assert not music._active and p.url.isEmpty()
        finally:
            w.close()
            w.deleteLater()
            app.processEvents()
