"""Inline workspace messages and the summary beneath the two inspection panels."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import (
    QBoxLayout, QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget,
)


class CompactLabel(QLabel):
    """Only the displayed text is shortened. Retain the full value for reading and sizing."""
    _full = ''

    def __init__(self):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(False)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def text(self):
        return self._full

    def setText(self, text):
        if text == self._full:
            return
        self._full = text
        self.setAccessibleName(text)
        self._elide()
        self.updateGeometry()

    def clear(self):
        self.setText('')

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight,
                                               max(0, self.contentsRect().width()))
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
        return QSize(0, self.sizeHint().height())


def status_label(window):
    label = CompactLabel()
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    label.setContentsMargins(8, 2, 4, 2)
    label.setStyleSheet('color: #656B83;')
    bar = window.statusBar()
    bar.messageChanged.connect(label.setText)
    bar.messageChanged.connect(label.setToolTip)
    label.setText(bar.currentMessage())
    label.setToolTip(bar.currentMessage())
    return label


class InspectorFooter(QWidget):
    """Stay aligned with Coordinates as either splitter moves, without timers."""

    def __init__(self, w):
        super().__init__()
        self.setObjectName('inspectorFooter')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet("""
            QWidget#inspectorFooter { border-top: 1px solid #D1D7E3;
               background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
               stop:0 rgba(255,255,255,238),stop:1 rgba(229,232,242,155)); }
        """)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.rows = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.rows.setContentsMargins(0, 2, 3, 1)
        self.rows.setSpacing(0)
        primary = QHBoxLayout()
        primary.setSpacing(0)
        self.rows.addLayout(primary, 1)
        self.summary = w.summary_label = CompactLabel()
        self.summary.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.summary.setContentsMargins(0, 0, 5, 0)
        primary.addWidget(self.summary)
        self.contacts = w.short_contacts_button = QPushButton('Short contacts -')
        self.contacts.setFlat(True)
        self.contacts.setEnabled(False)
        self.contacts.setCursor(Qt.CursorShape.PointingHandCursor)
        self.contacts.setStyleSheet('QPushButton { color: palette(link); text-decoration: underline;'
                                    ' padding: 1px 2px; border: none; }')
        self.contacts.setToolTip('Click to inspect atom pairs and distances.')
        self.contacts.clicked.connect(w.show_short_contacts)
        primary.addWidget(self.contacts)
        w.status_message_label = status_label(w)
        self.setToolTip(w.statusBar().currentMessage())
        w.statusBar().messageChanged.connect(self.setToolTip)
        primary.addWidget(w.status_message_label, 1)

        self.detail = QHBoxLayout()
        self.detail.setSpacing(3)
        self.rows.addLayout(self.detail)
        self.detail.addStretch()
        self.measure = w.measurement_label = CompactLabel()
        self.measure.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.measure.setContentsMargins(6, 0, 2, 0)
        self.measure.setStyleSheet('font-weight: 600;')
        self.detail.addWidget(self.measure)
        w.measurement_value = QDoubleSpinBox()
        w.measurement_value.setDecimals(4)
        w.measurement_value.setKeyboardTracking(False)
        w.measurement_value.installEventFilter(w)
        w.measurement_value.lineEdit().installEventFilter(w)
        w.measurement_value.setFixedWidth(118)
        w.measurement_value.setToolTip('Enter a target value and press Enter or Set. Move the last selected atom and its bonded terminal fragment.')
        w.measurement_value.valueChanged.connect(w._measurement_value_changed)
        w.measurement_value.editingFinished.connect(w._apply_measurement_value)
        w.measurement_set = QPushButton('Set')
        w.measurement_set.setFixedWidth(36)
        w.measurement_set.clicked.connect(w._apply_measurement_value)
        w.measurement_value.hide()
        w.measurement_set.hide()
        w._measurement_context = None
        w._measurement_pending = False
        self.detail.addWidget(w.measurement_value)
        self.detail.addWidget(w.measurement_set)
        self.hide()

    def arrange(self):
        # At smaller widths keep the editor on a separate line above the
        # summary. Both rows belong to the inspector, never to the canvas.
        active = bool(self.measure.text())
        self.measure.setVisible(active)
        wrapped = active and (self.summary.sizeHint().width() + self.contacts.sizeHint().width()
                              + self.detail.sizeHint().width() + 15 > self.width())
        direction = QBoxLayout.Direction.BottomToTop if wrapped else QBoxLayout.Direction.LeftToRight
        if direction != self.rows.direction():
            self.rows.setDirection(direction)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.oldSize().width() != self.width():
            self.arrange()

