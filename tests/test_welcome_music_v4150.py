"""Welcome-only playback state, placement, and first-paint import boundary."""
import subprocess
import sys
from unittest.mock import patch

from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QApplication, QLabel

from lele.app import LELEWindow
from lele.welcome import WelcomePage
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


def setup_player(music, tmp_path):
    # Public source builds may omit the optional recording.
    music._path = tmp_path / 'demo.mp3'
    music._path.touch()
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


def test_music_stays_at_bottom_left_of_welcome_canvas(tmp_path):
    app = QApplication.instance() or QApplication([])
    page = WelcomePage()
    try:
        events = []
        page.firstPainted.connect(lambda: events.append(True))
        page.show()
        music = page.music
        assert music.parentWidget() is page and music._player is None
        assert music.credit.text() == '波来岛PineNana《最好的朋友》'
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
            assert music.button.geometry().right() < music.credit.x()
        assert len(events) == 1
        p = setup_player(music, tmp_path)
        music.button.click()
        assert p.starts == 1 and music._active
        music._media_status(p.MediaStatus.EndOfMedia)
        assert not music._active and p.starts == 1
        music.button.click()
        music.button.click()
        assert p.starts == 2 and p.stopped and p.url.isEmpty()
        music._play_error(None, 'Codec unavailable')
        assert music.issue.text() and not music._active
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
            p = setup_player(music, tmp_path)
            music.button.click()
            w.open_path(str(path))
            assert not music._active and p.stopped and p.url.isEmpty()
            loader.complete()
            wait_for(lambda: w.doc is not None)
            assert not music.button.isVisible() and not music.credit.isVisible()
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
