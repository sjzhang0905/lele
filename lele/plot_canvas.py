"""A fixed publication figure with a uniformly scaled, interactive Qt preview."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal, QSignalBlocker
from PySide6.QtGui import QCursor, QImage, QPainter
from PySide6.QtWidgets import (QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg

from .dialog_policy import QDialog
from .plot_layout import DEFAULT_MM, MIN_MM, MAX_MM, configure_plot, layout_plot


class PlotSize(QGroupBox):
    """Reusable per-panel size controls for an inspector or the toolbar."""
    changed = Signal(float, float)

    def __init__(self, default=DEFAULT_MM, current=None):
        super().__init__('Plot area per panel')
        form = QFormLayout(self)
        self.default = default
        self.width_mm, self.height_mm = QDoubleSpinBox(), QDoubleSpinBox()
        for label, spin, value in zip(('Width', 'Height'), (self.width_mm, self.height_mm),
                                      current or default):
            spin.setObjectName('plot' + label + 'Mm')
            spin.setAccessibleName('Plot area ' + label.lower() + ' in millimetres')
            spin.setDecimals(1)
            spin.setRange(MIN_MM, MAX_MM)
            spin.setSingleStep(1.)
            spin.setSuffix(' mm')
            spin.setKeyboardTracking(False)
            spin.setValue(value)
            spin.valueChanged.connect(self._emit)
            form.addRow(label, spin)
        hint = QLabel('Width and height exclude labels, ticks and margins.')
        hint.setWordWrap(True)
        form.addRow(hint)
        reset = QPushButton('Reset size')
        reset.setAutoDefault(False)
        reset.clicked.connect(self.reset_size)
        form.addRow(reset)

    def values(self):
        return self.width_mm.value(), self.height_mm.value()

    def _emit(self):
        self.changed.emit(*self.values())

    def reset_size(self):
        with QSignalBlocker(self.width_mm), QSignalBlocker(self.height_mm):
            self.width_mm.setValue(self.default[0])
            self.height_mm.setValue(self.default[1])
        self._emit()


class PlotCanvas(FigureCanvasQTAgg):
    """Qt owns viewport geometry only. Agg and exports share figure geometry."""
    axesSizeChanged = Signal()

    def __init__(self, figure, controls=None):
        self.default_mm = controls.default if controls is not None else DEFAULT_MM
        configure_plot(figure, controls.values() if controls is not None else self.default_mm)
        super().__init__(figure)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        if controls is not None:
            controls.changed.connect(self.set_axes_size)

    @property
    def axes_mm(self):
        return self.figure._lele_axes_mm

    def set_axes_size(self, width, height):
        if not all(MIN_MM <= value <= MAX_MM for value in (width, height)):
            raise ValueError(f'Plot dimensions must be between {MIN_MM:g} and {MAX_MM:g} mm.')
        if (width, height) != self.axes_mm:
            self.figure._lele_axes_mm = (width, height)
            self.axesSizeChanged.emit()
            self.draw_idle()

    def edit_size(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Plot')
        layout = QVBoxLayout(dialog)
        fields = PlotSize(self.default_mm, self.axes_mm)
        layout.addWidget(fields)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.set_axes_size(*fields.values())
        dialog.deleteLater()

    def sizeHint(self):
        return QSize(680, 430)

    def minimumSizeHint(self):
        return QSize(100, 80)

    def _update_pixel_ratio(self):
        # QPainter handles screen scaling. A monitor change must not set the
        # figure DPI, or even a hidden export may use the new screen geometry.
        self.update()

    def resizeEvent(self, event):
        QWidget.resizeEvent(self, event)
        self.update()

    def draw(self):
        if not self.is_saving():
            self._draw_pending = False
            layout_plot(self.figure)
        super().draw()

    def preview_rect(self):
        w, h = self.figure.bbox.size
        scale = min(self.width() / w, self.height() / h)
        return QRectF((self.width() - w * scale) / 2, (self.height() - h * scale) / 2,
                      w * scale, h * scale)

    def mouseEventCoords(self, pos=None):
        if pos is None:
            pos = self.mapFromGlobal(QCursor.pos())
        elif hasattr(pos, 'position'):
            pos = pos.position()
        elif hasattr(pos, 'pos'):
            pos = pos.pos()
        rect = self.preview_rect()
        if rect.isEmpty():
            return -1., -1.
        scale = self.figure.bbox.width / rect.width()
        return (pos.x() - rect.left()) * scale, (rect.bottom() - pos.y()) * scale

    def blit(self, bbox=None):
        self.update()

    def paintEvent(self, event):
        self._draw_idle()
        painter = QPainter(self)
        try:
            painter.fillRect(event.rect(), Qt.GlobalColor.white)
            if not hasattr(self, 'renderer'):
                return
            buf = self.buffer_rgba()
            image = QImage(buf, buf.shape[1], buf.shape[0], buf.strides[0],
                           QImage.Format.Format_RGBA8888)
            rect = self.preview_rect()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(rect, image)
            # Matplotlib gives the drag-to-zoom rectangle in Agg pixels.
            painter.translate(rect.topLeft())
            scale = rect.width() / self.figure.bbox.width
            painter.scale(scale, scale)
            self._draw_rect_callback(painter)
        finally:
            painter.end()
