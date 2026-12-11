"""A single frame and its document-specific display choices for one scene update."""
from dataclasses import dataclass
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .core import Document, Frame
    from .render_options import RenderOptions


@dataclass(frozen=True, slots=True)
class CameraRequest:
    saved: object
    fit_new_document: bool
    reset: bool

    @classmethod
    def capture(cls, window, reset):
        return cls(window._pending_view_camera, window._view_fit_pending, reset)


@dataclass(frozen=True, slots=True)
class FrameSceneState:
    document: 'Document | None'
    frame: 'Frame | None'
    index: int
    vibration: tuple | None
    selection: tuple
    image_positions: tuple | None
    options: 'RenderOptions'
    camera: CameraRequest

    @classmethod
    def capture(cls, window, reset_camera=False):
        frame = window.frame
        count = len(frame.symbols) if frame is not None else 0
        selected = tuple(i for i in window.selection if 0 <= i < count)
        positions = None
        if frame is not None and getattr(window, '_selected_atom_images', None) is not None:
            from .boundary_selection import selected_images
            images = selected_images(window)
            if window._selected_atom_images is not None:
                positions = tuple((p.index, p.position(frame)) for p in images if 0 <= p.index < count)
        return cls(window.doc, frame, window.frame_index, window._active_vibration, selected,
                   positions, window.render_options, CameraRequest.capture(window, reset_camera))

    def is_current(self, window):
        return (self.document is window.doc and self.frame is window.frame and self.options is window.render_options
                and self.index == window.frame_index and self.vibration == window._active_vibration)

