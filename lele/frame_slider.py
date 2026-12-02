"""Live trajectory scrubbing with at most one pending redraw."""
from PySide6.QtCore import QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtWidgets import QSlider

from .operations import ui_busy


class FrameSlider(QSlider):
    scrubStarted = Signal()
    frameRequested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setAccessibleName('Trajectory frame')
        self.setToolTip('Drag to browse frames in the current trajectory or calculation stage.')
        self.setRange(1, 1)
        self._sequence = None
        self._pending = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(35)
        self._timer.timeout.connect(self._display_pending)
        self.sliderPressed.connect(self.scrubStarted)
        self.valueChanged.connect(self._seek)
        self.sliderReleased.connect(self._display_pending)

    def sync(self, sequence=None, number=1):
        self._timer.stop()
        self._pending = None
        with QSignalBlocker(self):
            if sequence is not self._sequence and self.isSliderDown():
                self.setSliderDown(False)
            self._sequence = sequence
            self.setRange(1, max(1, len(sequence) if sequence is not None else 1))
            self.setValue(number)
        self.setEnabled(sequence is not None and len(sequence) > 1)

    def _seek(self, number):
        if not self.isEnabled() or self._sequence is None:
            return
        self._pending = number
        if self.isSliderDown():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self.scrubStarted.emit()
            self._display_pending()

    def _display_pending(self):
        if self._pending is None:
            return
        if ui_busy():
            self._timer.start()
            return
        self._timer.stop()
        number, self._pending = self._pending, None
        self.frameRequested.emit(number)
