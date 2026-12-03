"""Manual playback on the welcome page. Qt Multimedia loads on first use."""
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

RECORDING = Path(__file__).with_name('assets') / 'best_friend.mp3'
CREDIT = '波来岛PineNana《最好的朋友》'


class WelcomeMusic(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._player = self._audio = None
        self._path = RECORDING
        self._active = False
        self.setFixedHeight(44)
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 4, 12, 12)
        row.setSpacing(9)
        self.button = QToolButton(self)
        self.button.setFixedSize(28, 28)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setStyleSheet('''
            QToolButton { color: #55426f; background: #f1ecf7; font-size: 16px;
                          border: 1px solid #d9cce7; border-radius: 14px; }
            QToolButton:hover, QToolButton:focus { background: #e4d9f1; }
        ''')
        self.button.clicked.connect(self.toggle)
        self.credit = QLabel(CREDIT, self)
        self.credit.setStyleSheet('color: #675777; font-size: 13px;')
        self.issue = QLabel(self)
        self.issue.setTextFormat(Qt.TextFormat.PlainText)
        self.issue.setStyleSheet('color: #995436; font-size: 12px;')
        row.addWidget(self.button)
        row.addWidget(self.credit)
        row.addWidget(self.issue, 1)
        self._set_active(False)

    def _set_active(self, active):
        self._active = active
        self.button.setText('■' if active else '♫')
        action = 'Stop' if active else 'Play once'
        self.button.setToolTip(action)
        self.button.setAccessibleName(action + ' · ' + CREDIT)

    def _make_player(self):
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        player = QMediaPlayer(self)
        self._audio = QAudioOutput(self)
        player.setAudioOutput(self._audio)
        player.setLoops(1)
        player.mediaStatusChanged.connect(self._media_status)
        player.errorOccurred.connect(self._play_error)
        self._player = player

    def toggle(self):
        if self._active:
            self.stop()
            return
        if not self._path.is_file():
            from .dialog_policy import QFileDialog
            path, _ = QFileDialog.getOpenFileName(self, 'Choose ' + CREDIT, '', 'MP3 (*.mp3)')
            if not path or not self.isVisible():
                return
            self._path = Path(path)
        self.issue.clear()
        self._set_active(True)
        try:
            if self._player is None:
                self._make_player()
            self._player.setSource(QUrl.fromLocalFile(str(self._path.resolve())))
            if self._active:
                self._player.play()
        except (ImportError, OSError, RuntimeError) as exc:
            self._play_error(None, str(exc))

    def _media_status(self, status):
        if status == self._player.MediaStatus.EndOfMedia:
            self._set_active(False)

    def _play_error(self, _code, message):
        self._set_active(False)
        self.issue.setText('Audio unavailable')
        self.issue.setToolTip(message)
        self.button.setToolTip(message)

    def stop(self):
        if self._player is not None:
            self._player.stop()
            # Also cancel pending asynchronous decoding when a file opens.
            self._player.setSource(QUrl())
        self._set_active(False)

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)
