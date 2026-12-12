"""Structure summary and measurements beneath the two inspection panels."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget,
)


class CompactLabel(QLabel):
    """Only the displayed text is shortened. Retain the full value for reading and sizing."""
    _full = _compact = ''

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def text(self):
        return self._full

    def setText(self, text, *, compact=''):
        if text == self._full and compact == self._compact:
            return
        self._full, self._compact = text, compact
        self.setAccessibleName(text)
        self._elide()
        self.updateGeometry()

    def clear(self):
        self.setText('')

    def _elide(self):
        metrics = self.fontMetrics()
        width = max(0, self.contentsRect().width())
        text = self._full
        if self._compact and metrics.horizontalAdvance(text) > width:
            text = self._compact
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, width)
        if shown != super().text():
            super().setText(shown)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def sizeHint(self):
        margins = self.contentsMargins()
        return QSize(self.fontMetrics().horizontalAdvance(self._full) + 2 + margins.left() + margins.right(),
                     self.fontMetrics().height() + 2 + margins.top() + margins.bottom())

    def minimumSizeHint(self):
        width = 0
        if self._compact:
            # Keep short site pairs readable without letting long image
            # indices crowd out the value or the structure summary.
            metrics = self.fontMetrics()
            margins = self.contentsMargins()
            width = min(metrics.horizontalAdvance(self._compact), metrics.horizontalAdvance('Ti12—O34'))
            width += margins.left() + margins.right() + 2
        return QSize(width, self.sizeHint().height())


class InspectorFooter(QWidget):
    """Stay aligned with Coordinates as either splitter moves, without timers."""

    def __init__(self, w):
        super().__init__()
        self.setObjectName('inspectorFooter')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("""
            QWidget#inspectorFooter { border-top: 1px solid #D1D7E3;
               background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
               stop:0 rgba(255,255,255,228),stop:0.5 rgba(255,255,255,125),stop:1 rgba(213,224,242,113)); }
        """)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 3, 1)
        row.setSpacing(3)
        self.summary = w.summary_label = CompactLabel()
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.summary.setContentsMargins(0, 0, 5, 0)
        row.addWidget(self.summary)
        self.contacts = w.short_contacts_button = QPushButton('Short contacts -')
        self.contacts.setFlat(True)
        self.contacts.setEnabled(False)
        self.contacts.setCursor(Qt.CursorShape.PointingHandCursor)
        self.contacts.setStyleSheet('QPushButton { color: palette(link); text-decoration: underline;'
                                    ' padding: 1px 2px; border: none; }')
        self.contacts.setToolTip('Click to inspect atom pairs and distances.')
        self.contacts.clicked.connect(w.show_short_contacts)
        row.addWidget(self.contacts)
        row.addStretch()
        self.measure = w.measurement_label = CompactLabel()
        self.measure.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.measure.setContentsMargins(3, 0, 1, 0)
        self.measure.setStyleSheet('font-weight: 600;')
        self.measure.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.measure, 1)
        w.measurement_value = QDoubleSpinBox()
        w.measurement_value.setDecimals(4)
        w.measurement_value.setKeyboardTracking(False)
        w.measurement_value.installEventFilter(w)
        w.measurement_value.lineEdit().installEventFilter(w)
        w.measurement_value.setMinimumWidth(94)
        w.measurement_value.setMaximumWidth(118)
        w.measurement_value.setToolTip('Enter a target value and press Enter or Set. Move the last selected atom and its bonded terminal fragment.')
        w.measurement_value.valueChanged.connect(w._measurement_value_changed)
        w.measurement_value.editingFinished.connect(w._apply_measurement_value)
        w.measurement_set = QPushButton('Set')
        w.measurement_set.setFixedWidth(max(36, w.measurement_set.fontMetrics().horizontalAdvance('Set') + 14))
        w.measurement_set.clicked.connect(w._apply_measurement_value)
        w.measurement_value.hide()
        w.measurement_set.hide()
        w._measurement_context = None
        w._measurement_pending = False
        row.addWidget(w.measurement_value)
        row.addWidget(w.measurement_set)
        self._editors = (self.measure, w.measurement_value, w.measurement_set)
        self.hide()

    def sizeHint(self):
        # Reserve only the height of hidden controls. Read the current style's
        # metrics so a font or theme change cannot make the first pick jump.
        size = super().sizeHint()
        margins = self.layout().contentsMargins()
        height = max(editor.sizeHint().height() for editor in self._editors)
        size.setHeight(max(size.height(), height + margins.top() + margins.bottom()))
        return size
