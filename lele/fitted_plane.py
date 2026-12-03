"""Lifetime of a fit in source Cartesian coordinates, independent of the GUI."""
from dataclasses import dataclass, replace
import numpy as np
from .selection_geometry import SelectionPlane

PIN = 'pinned_selection_plane'


@dataclass
class FitContext:
    frame: object
    selection: tuple
    positions: np.ndarray
    cell: np.ndarray
    nearest: bool

    def matches(self, frame, selection, nearest):
        return (frame is self.frame and tuple(selection) == self.selection and self.nearest == nearest
                and np.array_equal(frame.cell, self.cell)
                and np.array_equal(frame.positions[list(selection)], self.positions))


def remember_fit(frame, fit, selection, nearest, keep):
    if keep:
        # The fit holds independent points. Its original indices describe the
        # fit and are never used to look up potentially edited/deleted atoms.
        frame.info[PIN] = fit
        return None
    frame.info.pop(PIN, None)
    return FitContext(frame, tuple(selection), frame.positions[list(selection)].copy(),
                      frame.cell.copy(), nearest)


def current_fit(frame, fit, context, selection, nearest):
    if frame is not None:
        saved = frame.info.get(PIN)
        if isinstance(saved, SelectionPlane):
            return saved, None
        if fit is not None and context is not None and context.matches(frame, selection, nearest):
            return fit, context
    return None, None


def transformed_fit(fit, rotation, translation):
    """Carry a plane with a rigid rotation/translation of the source coordinates."""
    return replace(fit, center=fit.center @ rotation.T + translation,
                   points=fit.points @ rotation.T + translation,
                   corners=fit.corners @ rotation.T + translation, normal=fit.normal @ rotation.T)


def carry_fixed_plane(frame, rotation, translation):
    fit = frame.info.get(PIN)
    if isinstance(fit, SelectionPlane):
        frame.info[PIN] = transformed_fit(fit, rotation, translation)


def validate_saved_fit(fit):
    if (not isinstance(fit, SelectionPlane) or not isinstance(fit.indices, tuple) or len(fit.indices) < 3
            or any(type(i) is not int or i < 0 for i in fit.indices)):
        raise ValueError('Invalid saved selection plane.')
    for value, shape in ((fit.center, (3,)), (fit.normal, (3,)), (fit.corners, (4, 3)),
                         (fit.points, (len(fit.indices), 3))):
        if (not isinstance(value, np.ndarray) or value.dtype.kind != 'f' or value.shape != shape
                or not np.isfinite(value).all()):
            raise ValueError('Invalid saved selection plane geometry.')
    if (not np.isclose(np.linalg.norm(fit.normal), 1.)
            or not np.isfinite([fit.rms, fit.max_distance]).all()
            or min(fit.rms, fit.max_distance) < 0):
        raise ValueError('Invalid saved selection plane geometry.')
