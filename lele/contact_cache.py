"""One captured geometry per window. Worker threads never access Qt or live frames."""
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QTimer

from .periodic_geometry import short_contact_details

_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='LELE contacts')
_ASYNC_ATOMS = 64


def same_geometry(a, b):
    return (a is not None and b is not None and tuple(a.pbc) == tuple(b.pbc)
            and np.array_equal(a.cell, b.cell) and np.array_equal(a.positions, b.positions))


def snapshot(frame):
    return SimpleNamespace(symbols=tuple(frame.symbols), positions=frame.positions.copy(),
                           cell=frame.cell.copy(), pbc=tuple(frame.pbc))


class ContactCache:
    def __init__(self, window):
        self.window = window
        self.timer = QTimer(window)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.poll)
        self.active = self.request = self.cache = None

    def remember(self, frame, threshold, rows):
        self.cache = snapshot(frame), threshold, rows

    def current(self):
        return self.window.frame, getattr(self.window, '_short_contact_threshold', .6)

    @staticmethod
    def matches(record, frame, threshold):
        return record is not None and record[1] == threshold and same_geometry(record[0], frame)

    def refresh(self):
        frame, threshold = self.current()
        button = self.window.short_contacts_button
        button.setEnabled(frame is not None)
        self.request = None
        if frame is None:
            self.cache = None
            button.setText('Short contacts -')
            return
        if self.matches(self.cache, frame, threshold):
            button.setText(f'Short contacts {len(self.cache[2])}')
            return
        # For a few atoms, scheduling work takes longer than the search.
        if len(frame.symbols) < _ASYNC_ATOMS:
            self.remember(frame, threshold, short_contact_details(frame, threshold))
            button.setText(f'Short contacts {len(self.cache[2])}')
            return
        button.setText('Short contacts …')
        if not self.matches(self.active, frame, threshold):
            # Coalesce playback updates. Never queue a trajectory of snapshots.
            self.request = snapshot(frame), threshold
        if not self.timer.isActive():
            self.timer.start(0)

    def poll(self):
        if getattr(self.window, '_closing', False):
            return
        if self.active is not None:
            data, threshold, task = self.active
            if not task.done():
                self.timer.start(20)
                return
            self.active = None
            if self.matches((data, threshold), *self.current()):
                button = self.window.short_contacts_button
                try:
                    rows = task.result()
                except Exception as exc:
                    button.setText('Short contacts -')
                    self.window.statusBar().showMessage(str(exc), 5000)
                else:
                    self.cache = data, threshold, rows
                    button.setText(f'Short contacts {len(rows)}')
        if self.request is not None:
            data, threshold = self.request
            self.request = None
            if self.matches((data, threshold), *self.current()):
                self.active = data, threshold, _POOL.submit(short_contact_details, data, threshold)
                self.timer.start(20)

    def details(self, frame, threshold):
        if self.matches(self.cache, frame, threshold):
            return self.cache[2]
        if self.matches(self.active, frame, threshold):
            # A click may precede the first timer tick or task completion.
            from .operations import run_data_task
            rows = run_data_task(self.window, 'Finding short contacts', self.active[2].result)
            self.remember(frame, threshold, rows)
            return rows
        data = snapshot(frame)
        if self.matches(self.request, frame, threshold):
            self.request = None
        from .operations import run_data_task
        rows = run_data_task(self.window, 'Finding short contacts',
                             lambda: short_contact_details(data, threshold))
        self.cache = data, threshold, rows
        return rows


def refresh_contacts(window):
    if not hasattr(window, '_contact_cache'):
        window._contact_cache = ContactCache(window)
    window._contact_cache.refresh()
