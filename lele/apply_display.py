"""Apply a view to the open structures without activating or reloading them."""
from copy import deepcopy
from dataclasses import fields
from itertools import product

import numpy as np

from .operations import ui_checkpoint, ui_operation

# References to datasets, fitted geometry and analysis choices must stay local.
_LOCAL = frozenset({'volume_surfaces', 'volume_hidden_regions', 'esp_source_unit',
                    'dipole_source', 'lattice_planes'})
_CONNECTIVITY = ('bond_cutoff', 'bond_model', 'element_pair_rules', 'pair_rules_only')


def _extent(frame, options):
    """Reference centre and radius in world space, without materializing replicas."""
    from .periodic_geometry import periodic_basis
    xyz = frame.positions
    low, high = xyz.min(axis=0), xyz.max(axis=0)
    cell = periodic_basis(frame)
    if cell is not None:
        bounds = np.array(options.boundary_bounds if options.boundary_enabled else ((0, 1),)*3,
                          dtype=float)
        origin = np.zeros(3)
        if options.boundary_preserve_origin:
            origin = np.asarray(frame.info.get('cell_origin_fractional', (0, 0, 0))) @ cell
        corners = np.array(list(product(*bounds))) @ cell + origin
        if options.boundary_enabled:
            if options.boundary_preserve_origin and np.array_equal(bounds, bounds.round()):
                shifts = np.array(list(product(*(bounds - [0, 1])))) @ cell
                low, high = low + shifts.min(axis=0), high + shifts.max(axis=0)
            else:
                # The viewer wraps or clips these sites into the display box.
                low, high = corners.min(axis=0), corners.max(axis=0)
        if options.unit_cell:
            low = np.minimum(low, corners.min(axis=0))
            high = np.maximum(high, corners.max(axis=0))
    return (low+high)/2, max(.5, float(np.linalg.norm(high-low))/2)


def _transfer_camera(source, reference, target):
    """Preserve view direction, roll, projection and relative pan/zoom."""
    if source is None:
        return None
    from vtkmodules.vtkRenderingCore import vtkCamera
    camera = vtkCamera()
    camera.DeepCopy(source)
    center, radius = reference
    new_center, new_radius = target
    scale = new_radius / radius
    if scale != 1. or not np.array_equal(center, new_center):
        camera.SetFocalPoint(new_center + scale * (np.array(source.GetFocalPoint()) - center))
        camera.SetPosition(new_center + scale * (np.array(source.GetPosition()) - center))
        camera.SetParallelScale(source.GetParallelScale() * scale)
        camera.SetClippingRange(*(scale * v for v in source.GetClippingRange()))
    camera.Modified()
    return camera


def _copy_options(window, index, source, target):
    from .element_rules import install_rules
    options = target.options
    changed = any(getattr(source.options, key) != getattr(options, key) for key in _CONNECTIVITY)
    for field in fields(options):
        if field.name not in _LOCAL:
            setattr(options, field.name, deepcopy(getattr(source.options, field.name)))
    target.custom_style = deepcopy(source.custom_style)
    target.preset = source.preset
    target.controls = deepcopy(source.controls)
    if changed:
        # Every frame uses the same display search, including vibration previews.
        for n, (_, frame) in enumerate(window._rule_targets(target.document, index)):
            frame.info['bond_model'] = options.bond_model
            install_rules(frame, options.element_pair_rules, options.pair_rules_only)
            frame.bond_snapshot = frame.periodic_bond_snapshot = None
            if n % 256 == 255:
                ui_checkpoint()


def apply_to_all(window):
    if (window.frame is None or not window.frame.symbols or window._batch_exporting
            or window._view_document is not window.doc):
        return 0
    window._remember_document_view()
    source = window._document_views[id(window.doc)]
    if source.camera is None:
        return 0
    reference = _extent(window.frame, source.options)
    targets = [(i, doc) for i, doc in enumerate(window.documents)
               if doc is not window.doc and doc.frames]
    changed = 0
    with ui_operation(window, 'Applying display settings', defer=True):
        for n, (index, doc) in enumerate(targets, 1):
            state = window._document_views.get(id(doc))
            if state is None:
                state = window._new_document_view(doc)
                window._document_views[id(doc)] = state
            frame = doc.frames[min(state.frame_index, len(doc.frames)-1)]
            if not frame.symbols:
                continue
            _copy_options(window, index, source, state)
            state.camera = _transfer_camera(source.camera, reference, _extent(frame, state.options))
            # Recompute depth from the real target actors on its first redraw.
            state.update_view_depth = True
            changed += 1
            ui_checkpoint(doc.path.name, n, len(targets))
    window.statusBar().showMessage(
        f'Applied the current view to {changed} other structure(s).', 6000)
    return changed
