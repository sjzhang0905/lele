"""Qt startup, first paint and handoff of queued imports to the file loader.

Only the warmup on the GUI thread imports the rendering modules. The loader
factory is provided by the application so that startup can be tested without
creating a native rendering context.
"""
import traceback

from PySide6.QtCore import Qt, QTimer
from .dialog_policy import QMessageBox
from .render_options import RenderOptions


class StartupActions:
    def _init_startup(self, initial_files, loader_factory):
        self._loader_factory = loader_factory
        self._backend_state = 'waiting'
        self._backend_loader = None
        from .import_paths import ImportBatch
        self._pending_open_paths = [ImportBatch(tuple(initial_files))] if initial_files else []
        self._first_structure_read = None
        self._startup_painted = False
        self._backend_start_timer = QTimer(self)
        self._backend_start_timer.setSingleShot(True)
        self._backend_start_timer.timeout.connect(self._start_backend_loading)
        self.welcome_page.firstPainted.connect(self._welcome_painted)
        self.statusBar().showMessage('Open a calculation input/output file or a structure.')

    def _welcome_painted(self):
        self._startup_painted = True
        if not self._closing:
            self._backend_start_timer.start(0)

    def _queue_during_startup(self, filename):
        if self._backend_state != 'ready':
            self._pending_open_paths.append(filename)
            if self._backend_loader is not None:
                self._backend_loader.prioritize_file()
                if self._backend_state == 'loading' and self._backend_loader.graphics_loaded:
                    # Do not wait for an unrelated optional import to finish.
                    QTimer.singleShot(0, self, self._backend_loaded)
            if self._backend_state == 'failed':
                self._start_backend_loading()
            elif self._startup_painted and self._backend_state == 'waiting':
                self._backend_start_timer.start(0)
            self._read_first_structure()
            self.statusBar().showMessage('Loading components… The selected file will open when ready.')
            return True
        return False

    def _read_first_structure(self):
        if (self._closing or not self._startup_painted or self._backend_state != 'loading'
                or not self._pending_open_paths or self._first_structure_read is not None
                or self._backend_loader is None or self._backend_loader.graphics_loaded):
            return
        from pathlib import Path
        from .file_loading import FirstStructureRead, _keep_until_finished
        from .import_paths import ImportBatch
        request = self._pending_open_paths[0]
        paths = request.paths if isinstance(request, ImportBatch) else (request,)
        if len(paths) == 1 and Path(paths[0]).suffix.lower() in ('.xyz', '.cif'):
            reader = self._first_structure_read = FirstStructureRead(paths[0])
            _keep_until_finished(reader)
            reader.start()

    def _discard_first_structure(self):
        if getattr(self, '_first_structure_read', None) is not None:
            self._first_structure_read.requestInterruption()
            self._first_structure_read = None

    def _stop_startup(self):
        self._discard_first_structure()
        self._backend_start_timer.stop()
        self._pending_open_paths.clear()

    def _start_backend_loading(self):
        if self._closing or self._backend_state in ('loading', 'initializing', 'ready'):
            return
        self._backend_state = 'loading'
        self._graphics_error = ''
        self.statusBar().showMessage('Loading components… You can choose a file while loading.')
        loader = self._loader_factory()
        if self._backend_loader is not loader:
            self._backend_loader = loader
            loader.graphics_ready.connect(self._graphics_ready, Qt.ConnectionType.QueuedConnection)
            loader.finished.connect(self._backend_loaded, Qt.ConnectionType.QueuedConnection)
        if self._pending_open_paths:
            loader.prioritize_file()
        if loader.loaded:
            self._backend_loaded()
        elif loader.graphics_loaded:
            self._graphics_ready()
        else:
            loader.ensure_started()
            self._read_first_structure()
        QTimer.singleShot(0, self, self._prepare_welcome_panels)

    def _prepare_welcome_panels(self):
        if self._closing:
            return
        self._ensure_workspace()
        self._ensure_field_panel()
        if not self._pending_open_paths and self.canvas_stack.currentWidget() is self.welcome_page:
            from .welcome import _parrot_poses
            _parrot_poses()

    def _graphics_ready(self):
        if self._closing or self._backend_state != 'loading':
            return
        if self._pending_open_paths:
            self._backend_loaded()
        else:
            self._prepare_idle_view()

    def _prepare_idle_view(self):
        # The reader worker can continue importing while the GUI thread prepares
        # OpenGL. If a file is waiting, let its own scene initialize the canvas.
        if (self._closing or self._idle_view_attempted or self._vtk_initialized or self._pending_open_paths
                or self.canvas_stack.currentWidget() is not self.welcome_page
                or getattr(self, '_file_load_active', None) or getattr(self, '_file_batch_active', None)
                or getattr(self, '_file_load_sync_active', False) or getattr(self, '_file_load_queue', ())):
            return
        if self.vtk is None:
            try:
                self._ensure_3d_view()
            except Exception:
                self._graphics_error = traceback.format_exc()
                return
        self._idle_view_attempted = True
        try:
            self._warm_up_3d_view()
        except Exception:
            # Some drivers only initialize when their native canvas is visible.
            # Retry through change_frame() with the user's actual structure.
            self._vtk_initialized = False
            import logging
            logging.getLogger(__name__).debug('Hidden canvas warmup failed', exc_info=True)

    def _backend_loaded(self):
        if self._closing or self._backend_state != 'loading':
            return
        error = self._backend_loader.error or self._graphics_error
        if not error:
            try:
                # Cached imports are now cheap; all QWidget/VTK construction
                # happens here, on the GUI thread.
                self._backend_state = 'initializing'
                self.statusBar().showMessage('Preparing the 3D view…')
                if self.vtk is None:
                    self._ensure_3d_view()
                if not self._pending_open_paths:
                    self._prepare_idle_view()
            except Exception:
                error = traceback.format_exc()
        if error:
            self._discard_first_structure()
            self._backend_state = 'failed'
            self.statusBar().showMessage('Loading failed. Open a file to retry.')
            if self._pending_open_paths:
                self._pending_open_paths.clear()
                QMessageBox.warning(self, 'Could not load components', error)
            return
        self._backend_state = 'ready'
        self.statusBar().showMessage('Ready. Open a calculation input/output file or a structure.')
        pending, self._pending_open_paths = self._pending_open_paths, []
        if pending:
            # Transfer the entire FIFO before a fast parser enters a nested Qt loop.
            self._file_load_queue = getattr(self, '_file_load_queue', [])
            self._file_load_queue.extend(pending)
            self._drain_file_import_queue()

    def _warm_up_3d_view(self):
        """Prepare the native context and common pipelines before the first file.

        This runs on the GUI thread after the welcome page has painted and the
        rendering modules have loaded. The tiny temporary scene never becomes a
        document or replaces the visible welcome page or the user's settings.
        """
        if not self._vtk_initialized:
            self.vtk.Initialize()
            self._vtk_initialized = True
        from .core import Frame
        from .backgrounds import apply_background
        options = self.renderer.options
        try:
            self.renderer.options = RenderOptions()
            frame = Frame(['O', 'H', 'H'], [[0., 0., 0.], [.96, 0., 0.], [-.24, .92, 0.]],
                          bond_snapshot=frozenset({(0, 1), (0, 2)}))
            self.renderer.set_scene(frame, reset_camera=True)
            self.axes_widget.SetOrientationMarker(self.renderer.make_corner_marker(frame))
            self.axes_widget.SetEnabled(1)
            self.renderer.attach_corner_labels(self.axes_widget.GetRenderer())
            self.axes_widget.InteractiveOff()
            self.vtk.GetRenderWindow().Render()
        finally:
            self.renderer.detach_corner_labels()
            if self.axes_widget.GetEnabled():
                self.axes_widget.SetEnabled(0)
            self.renderer.clear()
            self.renderer.frame = self.renderer.source_frame = None
            self.renderer.volume = None
            self.renderer.boundary_display = None
            self.renderer._boundary_cache = None
            self.renderer.options = options
            self.renderer.apply_lighting()
            apply_background(self.scene, options)
            # Do not leave the temporary warmup pixels in a hidden framebuffer
            # that could flash when the first real document reveals the canvas.
            self.vtk.GetRenderWindow().Render()
