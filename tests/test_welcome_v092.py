#!/usr/bin/env python3
"""Startup and file-opening workflows without a native OpenGL dependency."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl, Signal, QObject, QTimer
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from vtkmodules.vtkRenderingCore import vtkRenderWindow, vtkRenderWindowInteractor

from lele import APP_CONTACT_EMAIL, APP_FULL_NAME, APP_NAME, APP_REPOSITORY_URL, __version__
from lele.app import LELEWindow
from lele.welcome import WelcomePage, WALK_STEP_COUNT


class HeadlessCanvas(QWidget):
    atomClick = Signal(float, float)
    clearSelectionClick = Signal()
    fragmentGestureBegin = Signal(str, float, float)
    fragmentGestureMove = Signal(str, float, float)
    fragmentGestureEnd = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.initialize_count = 0
        self.window = vtkRenderWindow()
        self.interactor = vtkRenderWindowInteractor()
        self.interactor.SetRenderWindow(self.window)
        self.window.Render = lambda: None

    def GetRenderWindow(self): return self.window
    def Initialize(self): self.initialize_count += 1
    def TerminateApp(self): pass


class ControlledLoader(QObject):
    graphics_ready = Signal()
    finished = Signal()

    def __init__(self, *, auto_finish=True):
        super().__init__()
        self.graphics_loaded = False
        self.loaded = False
        self.error = ''
        self.start_count = 0
        self.auto_finish = auto_finish

    def prioritize_file(self):
        self.file_requested = True

    def ensure_started(self):
        self.start_count += 1
        if self.auto_finish:
            QTimer.singleShot(0, self.complete)

    def complete(self, error=''):
        self.error = error
        self.graphics_loaded = self.loaded = not error
        self.finished.emit()


class WelcomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(['WelcomeTests'])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'water.xyz'
        self.path.write_text('3\nwater\nO 0 0 0\nH .76 .59 0\nH -.76 .59 0\n')

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while not predicate() and time.monotonic() < deadline:
            QTest.qWait(5)
        self.assertTrue(predicate())

    def window(self, initial_files=(), *, loader=None, wait_ready=True):
        loader = loader or ControlledLoader()
        self.enterContext(patch('lele.app.get_backend_loader', return_value=loader))
        self.enterContext(patch('lele.interaction.InteractiveVTKView', HeadlessCanvas))
        with patch.object(LELEWindow, '_read_user_style_presets', return_value={}), \
                patch.object(LELEWindow, '_sync_corner_axes'):
            window = LELEWindow(initial_files)
        window._sync_corner_axes = lambda: None
        self.assertIsNone(window.vtk)
        self.assertIsNone(window._backend_loader)
        window.show()
        window.activateWindow()
        self.app.processEvents()
        self.addCleanup(window.close)
        if wait_ready:
            self.wait_for(lambda: window._backend_state == 'ready')
        return window

    def assert_loaded(self, window):
        self.assertEqual(window.files_tree.topLevelItemCount(), 1)
        self.assertEqual(window.doc.path, self.path)
        self.assertEqual(window.atom_table.rowCount(), 3)
        self.assertIs(window.canvas_stack.currentWidget(), window.structure_page)
        self.assertFalse(window.welcome_page.parrot_walk.pose_timer.isActive())
        self.assertEqual(window.vtk.initialize_count, 1)

    def test_empty_startup_keeps_white_welcome_with_prepared_native_canvas(self):
        window = self.window()
        page = window.welcome_page
        self.assertIs(window.canvas_stack.currentWidget(), page)
        self.assertEqual(window.files_tree.topLevelItemCount(), 0)
        self.assertIsNone(window.doc)
        self.assertEqual(window._backend_state, 'ready')
        self.assertEqual(window.vtk.initialize_count, 1)
        self.assertIsNone(window.renderer.frame)
        self.assertIsNone(window.renderer.source_frame)
        self.assertEqual(window.scene.GetViewProps().GetNumberOfItems(), 0)
        self.assertEqual(page.title_label.text(), APP_NAME)
        self.assertEqual(page.full_name_label.accessibleName(), APP_FULL_NAME)
        self.assertEqual(page.version_label.text(), f'Version {__version__}')
        self.assertIn(APP_CONTACT_EMAIL, page.contact_label.text())
        self.assertIn('mailto:' + APP_CONTACT_EMAIL, page.contact_label.text())
        self.assertTrue(page.contact_label.openExternalLinks())
        self.assertLessEqual(abs(page.title_label.geometry().center().y()
                                 - page.version_label.geometry().center().y()), 1)
        self.assertLess(page.title_label.geometry().right(), page.version_label.geometry().left())
        self.assertIn(APP_REPOSITORY_URL, page.repository_label.text())
        self.assertIn('href="' + APP_REPOSITORY_URL + '"', page.repository_label.text())
        self.assertTrue(page.repository_label.openExternalLinks())
        self.assertLess(page.full_name_label.geometry().bottom(), page.citation_label.geometry().top())
        self.assertLess(page.citation_label.geometry().bottom(), page.parrot_walk.geometry().top())
        self.assertGreater(page.link_bar.y(), page.viewport().geometry().bottom())
        self.assertEqual(page.findChildren(QPushButton), [])
        self.assertFalse(any('Drop a structure or calculation' in label.text() for label in page.findChildren(QLabel)))
        self.assertFalse(window.windowIcon().isNull())
        self.assertFalse(window.windowIcon().pixmap(32, 32).isNull())
        self.assertEqual(page.parrot_walk.findChildren(QLabel), [])
        self.assertEqual(page.grab().toImage().pixelColor(1, 1).name(), '#ffffff')
        self.assertFalse(window.structure_page.isVisible())

    def test_open_menu_loads_file_and_stops_welcome_animation(self):
        window = self.window()
        with patch('lele.app.QFileDialog.getOpenFileNames', return_value=([str(self.path)], '')):
            window.file_menu.actions()[0].trigger()
        self.wait_for(lambda: window.doc is not None)
        self.assert_loaded(window)
        window.change_frame(0)
        self.assertEqual(window.vtk.initialize_count, 1)

    def test_manual_link_opens_exact_address_with_mouse_and_keyboard(self):
        from PySide6.QtCore import Slot
        from PySide6.QtGui import QDesktopServices
        page = self.window().welcome_page
        link = page.manual_label
        expected = 'https://sjzhang0905.dpdns.org/lele/manual/'
        self.assertTrue(link.openExternalLinks())
        self.assertEqual(link.toolTip(), expected)
        self.assertEqual(page.repository_label.geometry().center().y(), link.geometry().center().y())
        self.assertLess(page.repository_label.geometry().right(), link.geometry().left())
        self.assertGreater(page.link_bar.y(), page.viewport().geometry().bottom())
        opened = []
        class Handler(QObject):
            @Slot(QUrl)
            def receive(self, url):
                opened.append(url.toString())
        handler = Handler()
        QDesktopServices.setUrlHandler('https', handler, 'receive')
        try:
            QTest.mouseClick(link, Qt.MouseButton.LeftButton, pos=link.rect().center())
            link.setFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(link, Qt.Key.Key_Return)
            self.assertEqual(opened, [expected, expected])
        finally:
            QDesktopServices.unsetUrlHandler('https')

    def test_ctrl_o_works_from_welcome_focus(self):
        window = self.window()
        window.welcome_page.setFocus()
        self.app.processEvents()
        with patch('lele.app.QFileDialog.getOpenFileNames', return_value=([str(self.path)], '')):
            QTest.keyClick(window.welcome_page, Qt.Key.Key_O,
                           Qt.KeyboardModifier.ControlModifier)
        self.wait_for(lambda: window.doc is not None)
        self.assert_loaded(window)

    def test_drop_from_welcome_loads_file(self):
        window = self.window()
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(self.path))])
        event = QDropEvent(QPointF(500, 200), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        window.dropEvent(event)
        self.assertTrue(event.isAccepted())
        self.assertIsNone(window.doc)
        self.wait_for(lambda:window.doc is not None)
        self.assert_loaded(window)

    def test_command_line_file_opens_directly_and_failure_preserves_welcome(self):
        loaded = self.window([str(self.path)])
        self.wait_for(lambda: loaded.doc is not None)
        self.assert_loaded(loaded)
        with patch('lele.app.LELEWindow._show_file_load_error') as warning:
            empty = self.window([str(self.path.with_name('missing.xyz'))])
            self.wait_for(lambda: warning.called)
        warning.assert_called_once()
        self.assertIsNone(empty.doc)
        self.assertIs(empty.canvas_stack.currentWidget(), empty.welcome_page)
        self.wait_for(lambda: empty.vtk.initialize_count == 1)

    def test_first_file_opens_with_default_style_and_backend_is_reused(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        window.preset_combo.setCurrentIndex(window.preset_combo.findData('Soft pastel'))
        window._set_option('background', '#eeeeee')
        window._set_option('bond_cutoff', 1.3)
        self.assertIsNone(window.renderer)
        loader.complete()
        self.wait_for(lambda: window._backend_state == 'ready')
        window.open_path(self.path)
        self.assert_loaded(window)
        canvas, renderer = window.vtk, window.renderer
        self.assertIs(renderer.options, window.render_options)
        from lele.render_options import RenderOptions
        defaults = RenderOptions()
        self.assertEqual(renderer.options.atom_palette, defaults.atom_palette)
        self.assertEqual(renderer.options.background, defaults.background)
        self.assertEqual(renderer.options.bond_cutoff, defaults.bond_cutoff)
        window.open_path(self.path)
        self.assertIs(window.vtk, canvas)
        self.assertIs(window.renderer, renderer)
        self.assertEqual(canvas.initialize_count, 1)

    def test_file_requested_while_loading_opens_automatically_when_ready(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        window.open_path(self.path)
        self.assertIsNone(window.doc)
        self.assertEqual(window._pending_open_paths, [self.path])
        self.assertTrue(window.welcome_page.parrot_walk.pose_timer.isActive())
        loader.complete()
        self.wait_for(lambda: window.doc is not None)
        self.assert_loaded(window)
        self.assertEqual(loader.start_count, 1)

    def test_file_can_open_while_optional_imports_are_still_running(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        loader.graphics_loaded = True
        loader.graphics_ready.emit()
        self.wait_for(lambda: window._vtk_initialized)
        self.assertFalse(loader.loaded)
        window.open_paths([self.path])
        self.wait_for(lambda: window.doc is not None)
        self.assertTrue(loader.file_requested)
        self.assert_loaded(window)
        loader.complete()
        self.app.processEvents()
        self.assertEqual(window.files_tree.topLevelItemCount(), 1)

    def test_early_file_uses_its_own_scene_for_the_first_draw(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window([str(self.path)], loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        self.assertTrue(loader.file_requested)
        with patch.object(window, '_warm_up_3d_view', side_effect=AssertionError('file already queued')):
            loader.graphics_loaded = True
            loader.graphics_ready.emit()
            self.wait_for(lambda: window.doc is not None)
            self.assertFalse(loader.loaded)
            self.assert_loaded(window)
        loader.complete()

    def test_hidden_context_failure_retries_when_the_real_structure_is_visible(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        with patch.object(window, '_warm_up_3d_view', side_effect=RuntimeError('hidden context')) as warm:
            loader.graphics_loaded = True
            loader.graphics_ready.emit()
            loader.complete()
            self.wait_for(lambda: window._backend_state == 'ready')
            self.assertIs(window.canvas_stack.currentWidget(), window.welcome_page)
            self.assertFalse(window._vtk_initialized)
            window.open_path(self.path)
            self.assert_loaded(window)
            warm.assert_called_once()

    def test_real_import_worker_can_finish_after_the_first_file(self):
        import threading
        from lele.backend_loader import BackendLoader

        loader = BackendLoader()
        entered, release = threading.Event(), threading.Event()

        def idle_readers(file_requested):
            entered.set()
            assert release.wait(8)

        with patch('lele.backend_loader.load_idle_modules', idle_readers):
            try:
                window = self.window(loader=loader, wait_ready=False)
                self.wait_for(entered.is_set)
                window.open_paths([self.path])
                self.wait_for(lambda: window.doc is not None)
                self.assert_loaded(window)
                self.assertTrue(loader.isRunning())
            finally:
                release.set()
                loader.wait()

    def test_closing_during_preload_does_not_create_canvas_or_open_queued_files(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        window.open_path(self.path)
        window.close()
        loader.complete()
        self.app.processEvents()
        self.assertIsNone(window.vtk)
        self.assertIsNone(window.doc)
        self.assertEqual(window._pending_open_paths, [])

    def test_preload_failure_keeps_welcome_and_file_open_can_retry(self):
        loader = ControlledLoader(auto_finish=False)
        window = self.window(loader=loader, wait_ready=False)
        self.wait_for(lambda: loader.start_count == 1)
        loader.complete('Test import failure')
        self.wait_for(lambda: window._backend_state == 'failed')
        self.assertIs(window.canvas_stack.currentWidget(), window.welcome_page)
        window.open_path(self.path)
        self.assertEqual(loader.start_count, 2)
        loader.complete()
        self.wait_for(lambda: window.doc is not None)
        self.assert_loaded(window)

    def test_pose_timer_holds_first_pose_for_800ms_and_pauses_when_hidden(self):
        page = WelcomePage()
        page.resize(1020, 798)
        page.show()
        self.addCleanup(page.close)
        self.app.processEvents()
        walk = page.parrot_walk
        self.assertEqual(len(walk.poses), 4)
        self.assertTrue(all(not pose.isNull() for pose in walk.poses))
        initial_x = walk.bird_rect().x()
        QTest.qWait(250)
        self.assertEqual(walk.pose_index, 0)
        self.assertEqual(walk.bird_rect().x(), initial_x)
        QTest.qWait(600)
        self.assertEqual(walk.pose_index, 1)
        self.assertGreater(walk.bird_rect().x(), initial_x)
        next_x = walk.bird_rect().x()
        QTest.qWait(200)
        self.assertEqual(walk.pose_index, 1)
        self.assertEqual(walk.bird_rect().x(), next_x)
        page.hide()
        self.assertFalse(walk.pose_timer.isActive())
        index = walk.pose_index
        QTest.qWait(850)
        self.assertEqual(walk.pose_index, index)
        self.assertEqual(walk.bird_rect().x(), next_x)

    def test_steps_cross_canvas_loop_and_stay_inside_after_resize(self):
        page = WelcomePage()
        page.resize(1020, 798)
        page.show()
        self.addCleanup(page.close)
        self.app.processEvents()
        walk = page.parrot_walk
        walk.pose_timer.stop()
        self.assertEqual(WALK_STEP_COUNT % 4, 0)
        # Cross both the four-pose boundary and the full-canvas boundary.
        sequence = []
        for _ in range(WALK_STEP_COUNT * 2):
            sequence.append(walk.pose_index)
            walk._next_pose()
        self.assertEqual(sequence, [0, 1, 2, 3] * (WALK_STEP_COUNT // 2))
        self.assertEqual(walk.step_index, 0)
        positions = []
        for step in range(WALK_STEP_COUNT):
            rect = walk.bird_rect()
            positions.append(rect.x())
            self.assertGreaterEqual(rect.left(), 0)
            self.assertLessEqual(rect.right(), walk.width())
            self.assertEqual(walk.pose_index, step % len(walk.poses))
            walk._next_pose()
        self.assertEqual(positions, sorted(positions))
        self.assertGreater(positions[-1] - positions[0], walk.width() * .7)
        self.assertEqual(walk.step_index, 0)
        self.assertEqual(walk.bird_rect().x(), positions[0])
        walk.step_index = WALK_STEP_COUNT - 1
        for width, columns in ((760, 2), (510, 1), (1020, 4)):
            page.resize(width, 600)
            self.app.processEvents()
            self.assertEqual(page._columns, columns)
            if columns == 4:
                from lele.welcome import SHORTCUT_GROUPS
                self.assertEqual([len(rows) for _, rows in SHORTCUT_GROUPS[1:3]], [8, 7])
                for column, group in enumerate(page.shortcut_groups):
                    self.assertIs(page.shortcut_grid.itemAtPosition(0, column).widget(), group)
            self.assertLessEqual(walk.bird_rect().right(), walk.width())
            self.assertEqual(page.horizontalScrollBar().maximum(), 0)
            self.assertLessEqual(page.body.minimumSizeHint().width(), page.viewport().width())


if __name__ == '__main__':
    unittest.main()
