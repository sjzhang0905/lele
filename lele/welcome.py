#!/usr/bin/env python3
"""White startup canvas with a four-frame parrot gait (Qt only)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPalette, QPixmap, QTransform
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import (APP_CONTACT_EMAIL, APP_CONTACT_EMAIL_SECONDARY, APP_FULL_NAME, APP_MANUAL_URL,
               APP_NAME, APP_REPOSITORY_URL, __version__)
from .citation import CitationLabel
from .welcome_music import WelcomeMusic
from .workspace_keys import ADD_ATOM_KEY


POSE_INTERVAL_MS = 800
ARTWORK_PATH = Path(__file__).with_name('assets') / 'lele_walk.png'
# The supplied strip has uneven spacing. Equal fifths would cut the fourth
# bird's beak into the third pose. All crops share the same ground baseline.
# Omit the final standing pose: the next cycle already starts with standing.
POSE_RECTS = ((14, 174, 400, 350), (408, 174, 400, 350),
              (805, 174, 400, 350), (1197, 174, 400, 350))
# Complete eight gaits before returning to the left edge, without cutting a
# gait short or repeating the standing pose at either loop boundary.
WALK_STEP_COUNT = len(POSE_RECTS) * 8
WALK_DURATION_MS = WALK_STEP_COUNT * POSE_INTERVAL_MS

SHORTCUT_GROUPS = (
    ('Files & editing', (
        ('Ctrl+O', 'Open files'),
        ('Ctrl+Shift+S', 'Export structure'),
        ('Ctrl+S', 'Save PNG'),
        ('Ctrl+Z', 'Undo edit'),
        ('Ctrl+Shift+Z', 'Redo edit'),
    )),
    ('Atom selection & editing', (
        (ADD_ATOM_KEY, 'Add atom'),
        ('Ctrl+A', 'Select all atoms'),
        ('Ctrl+I', 'Invert atom selection'),
        ('Ctrl+F', 'Fix selected atoms'),
        ('Ctrl+Shift+F', 'Clear fixed axes on selected atoms'),
        ('Ctrl+Alt+F', 'Select fully fixed atoms'),
        ('Delete', 'Delete selected atoms'),
        ('Ctrl+Shift+B', 'Toggle box selection (Esc to exit)'),
    )),
    ('Fragments & bonds', (
        ('Ctrl+G', 'Select connected fragments'),
        ('1–9', 'Select numbered fragment (canvas)'),
        ('Ctrl+1–9', 'Save / replace numbered fragment (canvas)'),
        ('Shift+1–9', 'Add selected atoms to fragment (canvas)'),
        ('Ctrl+B', 'Toggle selected bonds'),
        ('Ctrl+H', 'Toggle selected hydrogen bond (dashed)'),
        ('Alt + drag', 'Left: rotate fragment; right: roll; middle: move'),
    )),
    ('Mouse & navigation', (
        ('Click atom', 'Add / remove selection'),
        ('Right click', 'Atom indices / clear empty space'),
        ('Left drag', 'Rotate view'),
        ('Right drag', 'Roll view'),
        ('Middle drag', 'Pan view'),
        ('Wheel', 'Zoom'),
        ('Up / Down', 'Browse frames or collapsed files'),
        ('F11', 'Hide / restore panels'),
    )),
)


def _white(widget):
    palette = widget.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor('#FFFFFF'))
    palette.setColor(QPalette.ColorRole.Base, QColor('#FFFFFF'))
    palette.setColor(QPalette.ColorRole.WindowText, QColor('#2C3946'))
    widget.setPalette(palette)
    widget.setAutoFillBackground(True)


def _parrot_poses():
    """Share immutable Qt pixmaps across welcome and transient progress UI.

    The cache belongs to the current GUI application, so quick operations do
    not repeatedly read, crop and mirror the artwork or retain it across Qt
    application lifetimes. Both callers construct widgets on the GUI thread.
    """
    app = QGuiApplication.instance()
    poses = getattr(app, '_lele_parrot_poses', None)
    if poses is None:
        source = QPixmap(str(ARTWORK_PATH))
        if source.isNull():
            raise RuntimeError(f'Could not load LELE welcome artwork: {ARTWORK_PATH}')
        mirror = QTransform().scale(-1, 1)
        poses = tuple(source.copy(*rect).transformed(mirror) for rect in POSE_RECTS)
        app._lele_parrot_poses = poses
    return poses


class ParrotWalk(QWidget):
    """Hold each pose and position for 800 ms, then jump to the next step."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('parrotWalk')
        self.setFixedHeight(192)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        _white(self)
        # The original bird faces left; cached poses face right for travel.
        app = QGuiApplication.instance()
        if not hasattr(app, '_lele_first_pose'):
            app._lele_first_pose = QPixmap(str(ARTWORK_PATH.with_name('lele_walk_first.png')))
        self._first_pose = app._lele_first_pose
        self.step_index = 0
        self.setToolTip("乐乐 (Lè Lè) · LELE's little explorer")
        self.setAccessibleName('Parrot 乐乐 walking from left to right')

        self.pose_timer = QTimer(self)
        self.pose_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.pose_timer.setInterval(POSE_INTERVAL_MS)
        self.pose_timer.timeout.connect(self._next_pose)

    def sizeHint(self):
        return QSize(700, 192)

    @property
    def poses(self):
        return _parrot_poses()

    @property
    def pose_index(self):
        return self.step_index % len(POSE_RECTS)

    def bird_rect(self):
        width = max(1.0, min(168.0, self.width() - 24.0))
        height = width * 350.0 / 400.0
        distance = max(0.0, self.width() - width - 24.0)
        progress = self.step_index / (WALK_STEP_COUNT - 1)
        return QRectF(12.0 + distance * progress,
                      self.height() - height - 4.0, width, height)

    def _next_pose(self):
        # One clock changes both pose and position; there is no travel between
        # ticks, including when the current pose shows the bird standing still.
        self.step_index = (self.step_index + 1) % WALK_STEP_COUNT
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self.step_index = 0
        self.update()
        self.pose_timer.start()

    def hideEvent(self, event):
        self.pose_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#FFFFFF'))
        # Keep the pixel-art edge character while Qt handles display DPI.
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        pose = self._first_pose if self.pose_index == 0 else self.poses[self.pose_index]
        painter.drawPixmap(self.bird_rect(), pose, QRectF(pose.rect()))


def _anchor(address, text):
    return f'<a style="color: #536D81;" href="{address}">{text}</a>'


def _link(parent, name, address, text):
    label = QLabel(_anchor(address, text), parent)
    label.setObjectName(name)
    label.setToolTip(address)
    label.setAccessibleName(text)
    label.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextBrowserInteraction | Qt.TextInteractionFlag.TextSelectableByKeyboard)
    label.setOpenExternalLinks(True)
    return label


class WelcomePage(QScrollArea):
    """Startup-only document-free page; scroll and reflow on smaller windows."""

    firstPainted = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('welcomePage')
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        _white(self)
        _white(self.viewport())
        self.body = QWidget()
        self.body.setObjectName('welcomeBody')
        _white(self.body)
        self.body.setStyleSheet('''
            QLabel { color: #2C3946; background: transparent; font-size: 13px; }
            QLabel#appName { color: #8986AB; font-size: 54px; font-weight: 700; letter-spacing: 4px; }
            QLabel#appFullName { color: #8986AB; font-size: 17px; }
            QLabel#version { color: #5A5C76; font-size: 12px; font-weight: 600;
                             background: transparent; border: none; padding: 0; }
            QLabel#citation { color: #4C576D; font-size: 13px; padding-top: 4px; }
            QLabel#parrotCaption { color: #637582; font-size: 12px; }
            QWidget#shortcutGroup {
                background: qlineargradient(x1:0,y1:0,x2:.83,y2:1, stop:0 rgba(232,235,250,176),
                    stop:.24 rgba(239,244,252,170),stop:.38 rgba(255,255,255,202),
                    stop:.40 rgba(225,233,248,110),stop:.72 rgba(209,222,239,152),
                    stop:1 rgba(223,221,242,126));
                border: 1px solid rgba(168,181,203,148); border-top-color: #E3E7F0;
                border-left-color: #E4E8F2; border-radius: 12px; }
            QLabel#groupTitle { color: #474C60; font-size: 13px; font-weight: 600; padding-bottom: 4px; }
            QLabel#shortcutKey { color: #4C516C; background: rgba(255,255,255,167); border-radius: 4px;
                border: 1px solid rgba(175,181,208,126); border-top-color: white;
                                 padding: 1px 3px; font-size: 11px; font-weight: 600; }
            QLabel#shortcutDescription { color: #445565; font-size: 12px; }
        ''')
        outer = QVBoxLayout(self.body)
        outer.setContentsMargins(28, 23, 28, 12)
        outer.setSpacing(6)

        self.title_label = QLabel(APP_NAME)
        self.title_label.setObjectName('appName')
        self.version_label = QLabel(f'Version {__version__}')
        self.version_label.setObjectName('version')
        title_row = QHBoxLayout()
        title_row.setSpacing(14)
        title_row.addStretch()
        for label in (self.title_label, self.version_label):
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)
            title_row.addWidget(label, 0, Qt.AlignmentFlag.AlignBottom)
        title_row.addStretch()
        outer.addLayout(title_row)
        self.full_name_label = QLabel('<b>L</b>ocal <b>E</b>nvironment and <b>L</b>attice <b>E</b>xplorer')
        self.full_name_label.setTextFormat(Qt.TextFormat.RichText)
        self.full_name_label.setAccessibleName(APP_FULL_NAME)
        self.full_name_label.setObjectName('appFullName')
        self.full_name_label.setWordWrap(True)
        self.full_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.full_name_label)
        self.citation_label = CitationLabel()
        self.citation_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.citation_label)

        self.parrot_walk = ParrotWalk()
        outer.addWidget(self.parrot_walk)
        caption = QLabel("Meet 乐乐 · LELE's little explorer")
        caption.setObjectName('parrotCaption')
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(caption)
        outer.addSpacing(16)

        self.shortcut_grid = QGridLayout()
        self.shortcut_grid.setHorizontalSpacing(12)
        self.shortcut_grid.setVerticalSpacing(20)
        self.shortcut_groups = []
        for title, rows in SHORTCUT_GROUPS:
            group = QWidget()
            group.setObjectName('shortcutGroup')
            group.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
            layout = QGridLayout(group)
            layout.setContentsMargins(11, 13, 11, 12)
            layout.setHorizontalSpacing(8)
            layout.setVerticalSpacing(8)
            layout.setColumnStretch(1, 1)
            label = QLabel(title)
            label.setObjectName('groupTitle')
            layout.addWidget(label, 0, 0, 1, 2)
            for i, (key, description) in enumerate(rows, 1):
                key_label = QLabel(key)
                key_label.setObjectName('shortcutKey')
                description_label = QLabel(description)
                description_label.setObjectName('shortcutDescription')
                description_label.setWordWrap(True)
                description_label.setMinimumWidth(0)
                layout.addWidget(key_label, i, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                layout.addWidget(description_label, i, 1)
            layout.setRowStretch(len(rows) + 1, 1)
            self.shortcut_groups.append(group)
        outer.addLayout(self.shortcut_grid)
        outer.addSpacing(2)
        outer.addStretch(1)
        self._columns = 0
        self._compact = False
        # Only the page body scrolls. Keep the links and playback control visible.
        self.music = WelcomeMusic(self)
        self.link_bar = QWidget(self)
        self.link_bar.setStyleSheet('QLabel { font-size: 12px; background: transparent; }')
        self.link_grid = QGridLayout(self.link_bar)
        self.link_grid.setContentsMargins(0, 0, 0, 0)
        self.link_grid.setHorizontalSpacing(24)
        self.link_grid.setVerticalSpacing(6)
        self.contact_label = _link(self.link_bar, 'contactEmail', 'mailto:' + APP_CONTACT_EMAIL, APP_CONTACT_EMAIL)
        self.secondary_email_label = _link(self.link_bar, 'secondaryEmail', 'mailto:' + APP_CONTACT_EMAIL_SECONDARY,
                                           APP_CONTACT_EMAIL_SECONDARY)
        self.repository_label = _link(self.link_bar, 'repositoryUrl', APP_REPOSITORY_URL, APP_REPOSITORY_URL)
        self.manual_label = _link(self.link_bar, 'manualUrl', APP_MANUAL_URL, 'LELE Manual')
        self.footer_links = (self.contact_label, self.secondary_email_label,
                             self.repository_label, self.manual_label)
        self._link_columns = 0
        self.music.installEventFilter(self)
        self._layout_footer()
        self.setWidget(self.body)
        self._reflow_shortcuts()
        self._paint_seen = set()
        self._paint_targets = [
            self.title_label, self.full_name_label, self.version_label, self.citation_label,
            *self.footer_links, self.parrot_walk, self.music.button,
            *self.shortcut_groups,
        ]
        for widget in self._paint_targets:
            widget.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.LayoutRequest and watched is getattr(self, 'music', None):
            # Playback errors add a message next to the button.
            self._layout_footer()
        # A scrolled-off section must not delay first paint or opening a file.
        targets = getattr(self, '_paint_targets', ())
        if event.type() == QEvent.Type.Paint and watched in targets:
            self._paint_seen.add(watched)
            visible = [widget for widget in targets if not widget.visibleRegion().isEmpty()]
            if visible and all(widget in self._paint_seen for widget in visible):
                for widget in targets:
                    widget.removeEventFilter(self)
                self._paint_targets.clear()
                self._paint_seen.clear()
                self.firstPainted.emit()
        return super().eventFilter(watched, event)

    def _layout_footer(self):
        # Balance the space used on the left so the links centre on the canvas.
        music_width = self.music.sizeHint().width()
        available = self.width() - 2 * music_width
        widths = [label.sizeHint().width() for label in self.footer_links]
        # On smaller screens shorten the caption only. The destination stays the same.
        repo_width = self.repository_label.fontMetrics().horizontalAdvance(APP_REPOSITORY_URL)
        room = available - widths[0] - widths[1] - widths[3]
        caption = APP_REPOSITORY_URL if room >= repo_width + 3 * 12 else 'GitHub'
        link = _anchor(APP_REPOSITORY_URL, caption)
        if link != self.repository_label.text():
            self.repository_label.setText(link)
            widths[2] = self.repository_label.sizeHint().width()
        if sum(widths) + 3 * 12 <= available:
            columns = 4
            gap = min(24, (available - sum(widths)) // 3)
        elif max(widths[::2]) + max(widths[1::2]) + 24 <= available:
            columns, gap = 2, 24
        else:
            columns, gap = 1, 24
        self.link_grid.setHorizontalSpacing(gap)
        if columns != self._link_columns:
            while self.link_grid.count():
                self.link_grid.takeAt(0)
            for i, label in enumerate(self.footer_links):
                self.link_grid.addWidget(label, i // columns, i % columns, Qt.AlignmentFlag.AlignCenter)
            self._link_columns = columns
        size = self.link_grid.sizeHint()
        height = max(self.music.height(), size.height() + 16)
        # At very small widths, place the music button on a separate line.
        separate = size.width() > available
        if separate:
            height += self.music.height()
        if self.viewportMargins().bottom() != height:
            self.setViewportMargins(0, 0, 0, height)
        self.music.setGeometry(0, self.height() - self.music.height(), music_width, self.music.height())
        y = self.height() - height + 4 if separate else self.height() - (height + size.height()) // 2 - 4
        self.link_bar.setGeometry((self.width() - size.width()) // 2, y, size.width(), size.height())

    def _reflow_shortcuts(self):
        width = self.viewport().width()
        if self._compact != (width < 350):
            self._compact = width < 350
            margin = 8 if self._compact else 28
            self.body.layout().setContentsMargins(margin, 23, margin, 12)
            self.title_label.setStyleSheet('font-size: 36px; letter-spacing: 2px;' if self._compact else '')
        # Align the text baselines across fonts, including the compact title.
        descent = self.title_label.fontMetrics().descent() - self.version_label.fontMetrics().descent()
        self.version_label.setContentsMargins(0, 0, 0, max(0, descent))
        columns = 4 if width >= 900 else 2 if width >= 640 else 1
        if columns == self._columns:
            return
        while self.shortcut_grid.count():
            self.shortcut_grid.takeAt(0)
        for i, group in enumerate(self.shortcut_groups):
            self.shortcut_grid.addWidget(group, i // columns, i % columns)
        for i in range(len(self.shortcut_groups)):
            self.shortcut_grid.setColumnStretch(i, 1 if i < columns else 0)
        self._columns = columns

    def resizeEvent(self, event):
        # QScrollArea computes its ranges in resizeEvent. Reflow first, so
        # shrinking from four columns does not retain the wider minimum size.
        if hasattr(self, '_columns'):
            self._reflow_shortcuts()
        if hasattr(self, '_link_columns'):
            self._layout_footer()
        super().resizeEvent(event)
