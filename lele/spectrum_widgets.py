"""Shared widgets for on-demand spectrum windows."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QComboBox, QHBoxLayout
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT


class Navigation(NavigationToolbar2QT):
    toolitems = tuple(t for t in NavigationToolbar2QT.toolitems if t[3] in
                      ('home', 'back', 'forward', 'pan', 'zoom'))


def label(text=''):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    w.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return w


def button(title, action, hint=''):
    button = QPushButton(title)
    button.setAutoDefault(False)
    button.setToolTip(hint)
    button.clicked.connect(action)
    return button


def row(*widgets):
    box = QHBoxLayout()
    for widget in widgets:
        box.addWidget(QLabel(widget) if isinstance(widget, str) else widget)
    return box


def combo(entries):
    widget = QComboBox()
    for key, text in entries:
        widget.addItem(text, key)
    return widget
