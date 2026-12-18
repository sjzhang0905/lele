"""Prepare the 3D canvas and common controls after the welcome window has been painted."""
from __future__ import annotations

import traceback

from PySide6.QtCore import QCoreApplication, QThread, Signal


def load_backend_modules():
    """Import libraries only; widgets and VTK objects belong to the GUI thread."""
    # Native graphics can start loading while an early structure reader is
    # importing NumPy. Both imports finish before the first VTK object exists.
    import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
    from . import renderer, interaction  # noqa: F401
    from vtkmodules.vtkInteractionWidgets import vtkOrientationMarkerWidget  # noqa: F401
    import vtkmodules.vtkRenderingFreeType  # noqa: F401 - register text before first draw


def load_idle_modules(file_requested):
    """Warm only modules shared by the ordinary first-structure view.

    Leave native grids, ASE I/O, neighbor search and analysis to the readers
    that need them. A file already waiting has priority over this short pass.
    """
    if file_requested():
        return
    from . import (  # noqa: F401
        annotations, bond_filter, boundary, boundary_selection, camera_views,
        chemical_analysis, energy_units, frame_information, structure_summary,
        workflow_ui, site_occupancy, element_rules,
    )
    # These readers are shared by the first small files. No ASE I/O registry,
    # native grid library, or SciPy imports are needed to prepare them.
    if not file_requested():
        from . import (  # noqa: F401
            formats, trajectory_io, trajectory_storage, calculation_results,
            atom_constraints, overall_settings, vasp_volume_detection, simple_cif,
        )


class BackendLoader(QThread):
    graphics_ready = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('LELE backend preload')
        from threading import Event
        self._file_requested = Event()
        self.graphics_loaded = False
        self.loaded = False
        self.error = ''

    def prioritize_file(self):
        self._file_requested.set()

    def ensure_started(self):
        if self.loaded or self.isRunning():
            return
        self.error = ''
        self.start()

    def run(self):
        try:
            load_backend_modules()
        except Exception:
            self.error = traceback.format_exc()
        else:
            self.graphics_loaded = True
            self.graphics_ready.emit()
            try:
                load_idle_modules(self._file_requested.is_set)
            except Exception:
                # Only the reader that actually needs an optional module should
                # report its failure. The ordinary structure view is ready.
                import logging
                logging.getLogger(__name__).debug('Optional reader preload failed', exc_info=True)
            self.loaded = True


def get_backend_loader():
    """Share imports across windows and keep the thread alive until app exit."""
    app = QCoreApplication.instance()
    loader = getattr(app, '_lele_backend_loader', None)
    if loader is None:
        loader = BackendLoader(app)
        app._lele_backend_loader = loader
        # Closing a window need not wait. Application shutdown must finish any
        # active import before Qt or Python tears down the native libraries.
        app.aboutToQuit.connect(loader.prioritize_file)
        app.aboutToQuit.connect(loader.wait)
    return loader
