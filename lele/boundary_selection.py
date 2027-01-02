"""Keep atom identity and its selected display image separate.

Editing and atom tables retain unique source indices. Measurements additionally
retain ordered lattice-image picks, including two images of one source atom.
"""
from dataclasses import dataclass
import numpy as np

from .core import Frame, measure
from .periodic_geometry import lattice_coordinates


@dataclass(frozen=True)
class AtomImage:
    index: int
    shift: tuple[int, int, int] = (0, 0, 0)

    def position(self, frame):
        return frame.positions[self.index] + np.asarray(self.shift) @ frame.cell


def selected_images(window):
    """Return picks only while they still describe the current selection."""
    frame = window.frame
    records = getattr(window, '_selected_atom_images', None)
    context = getattr(window, '_selected_atom_image_frame', None)
    bounds = tuple(tuple(pair) for pair in window.render_options.boundary_bounds)
    preserve_origin = bool(window.render_options.boundary_preserve_origin)
    if (frame is None or context is not frame or records is None
            or list(dict.fromkeys(item.index for item in records)) != list(window.selection)
            or getattr(window, '_selected_atom_image_bounds', None) != bounds
            or getattr(window, '_selected_atom_image_preserve_origin', None) != preserve_origin
            or getattr(window, '_selected_atom_image_boundary_enabled', None) != window.render_options.boundary_enabled
            or not any(frame.pbc)):
        window._selected_atom_images = None
        window._selected_atom_image_frame = None
        return [AtomImage(i) for i in window.selection]
    return list(records)


def appearance_images(window):
    """Exact canvas picks, when a single source can have multiple visible copies."""
    if not getattr(window, '_selected_atom_images', None):
        return ()
    records = selected_images(window)
    display = getattr(window.renderer, 'boundary_display', None)
    if display is None or not window._selected_atom_images:
        return ()
    if (len(display.tiles) > 1 or len(display.source_indices) > len(window.frame.symbols)
            or window.frame.image_appearance or any(any(item.shift) for item in records)
            or not np.array_equal(window.render_options.boundary_bounds, ((0, 1),) * 3)):
        return tuple(records)
    return ()


def displayed_image(window, index, world_position):
    frame = window.frame
    shift = (0, 0, 0)
    if (world_position is not None and window.renderer.boundary_display is not None
            and any(frame.pbc)):
        renderer = window.renderer
        point = ((np.asarray(world_position) - renderer.display_translation)
                 @ renderer.display_rotation.T)
        fractions = lattice_coordinates(point - frame.positions[index], frame.cell, frame.pbc)
        shift = tuple(int(x) for x in np.rint(fractions))
    return AtomImage(int(index), shift)


def toggle_atom_image(window, index, world_position=None):
    """Toggle the exact displayed copy while preserving source selections."""
    records = selected_images(window)
    item = displayed_image(window, index, world_position)
    if item in records:
        records.remove(item)
    else:
        records.append(item)
    _set_images(window, records)
    if not window.render_options.boundary_enabled and not any(any(record.shift) for record in records):
        window._selected_atom_images = None
    return item


def _set_images(window, records):
    window._statistics_pair = None
    window.selection = list(dict.fromkeys(record.index for record in records))
    window._selected_atom_images = list(records)
    window._selected_atom_image_frame = window.frame
    window._selected_atom_image_bounds = tuple(tuple(pair) for pair in window.render_options.boundary_bounds)
    window._selected_atom_image_preserve_origin = bool(window.render_options.boundary_preserve_origin)
    window._selected_atom_image_boundary_enabled = window.render_options.boundary_enabled


def select_bond_images(window, first, second, shift, *, measure=False):
    """Keep the measured displacement, preferring copies already on the canvas."""
    origin = (0, 0, 0)
    display = window.renderer.boundary_display
    if display is not None:
        indices = (first, second)
        offsets = np.zeros((2, 3), dtype=int)
        if not window.render_options.boundary_preserve_origin:
            from .periodic_geometry import normalized_positions
            _, floors = normalized_positions(window.frame)
            offsets = floors[list(indices)]
        first_tiles = {tuple(t) for t in display.shifts[display.source_indices == first] - offsets[0]}
        second_tiles = {tuple(t) for t in display.shifts[display.source_indices == second] - offsets[1] - shift}
        candidates = first_tiles & second_tiles or first_tiles or second_tiles
        if candidates:
            origin = min(candidates, key=lambda t: (sum(abs(x) for x in t), t))
    other = tuple(a + b for a, b in zip(origin, shift))
    _set_images(window, [AtomImage(first, origin), AtomImage(second, other)])
    if measure:
        window._statistics_pair = (window.frame, tuple(window._selected_atom_images))
    window._sync_selection_to_table(preserve_images=True)
    window.refresh_scene()


def image_measurement(frame, records):
    """Use the clicked Cartesian images, never an implicit minimum image."""
    points = [record.position(frame) for record in records]
    temporary = Frame([frame.symbols[record.index] for record in records], points)
    return measure(temporary, list(range(len(records))))


def image_label(frame, record):
    label = f'{frame.symbols[record.index]}{record.index + 1}'
    if any(record.shift):
        label += '[' + ','.join(str(i) for i in record.shift) + ']'
    return label


def image_editable(records):
    """A common translation does not change an internal-coordinate edit."""
    return len({record.shift for record in records}) <= 1
