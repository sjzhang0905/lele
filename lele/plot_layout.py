"""Physical plot layout shared by the desktop and batch exports.

Measure decorations around a known data rectangle. Only the gutters and page
grow. There is no second layout pass in the SVG, PDF or raster backends.
"""
from math import ceil, isfinite, sqrt

from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.text import Annotation
from matplotlib.transforms import Bbox
from mpl_toolkits.mplot3d import Axes3D

MM = 25.4
DEFAULT_MM = (150., 90.)
PORTRAIT_MM = DEFAULT_MM[::-1]
MIN_MM, MAX_MM = 10., 500.
PREVIEW_DPI = 150
_MAX_PREVIEW_PIXELS = 16_000_000


class Panel3D(Axes3D):
    """Keep the requested viewport. Expand the projected view, never the model."""

    def apply_aspect(self, position=None):
        if position is None:
            position = self.get_position(original=True)
        self._set_position(position, which='active')
        # Start from Matplotlib's native square projection on each draw.
        # These are the 2D camera coordinates, independent of x/y/z limits.
        self.set_top_view()
        w, h = self.bbox.size
        if min(w, h) > 0:
            if w > h:
                self.viewLim.intervalx = self.viewLim.intervalx * (w / h)
            elif h > w:
                self.viewLim.intervaly = self.viewLim.intervaly * (h / w)


def configure_plot(figure, size_mm=DEFAULT_MM):
    """Disable automatic subplot layout before any axes or colorbars exist."""
    figure.set_layout_engine('none')
    figure.set_dpi(PREVIEW_DPI)
    figure._lele_axes_mm = size_mm


def _cell(ax):
    spec = ax.get_subplotspec()
    if spec is None:
        return 0, 0
    spec = spec.get_topmost_subplotspec()
    return spec.rowspan.start, spec.colspan.start


def _set_rect(ax, rect):
    # Coordinates are page-relative inches from the lower left.
    fw, fh = ax.figure.get_size_inches()
    x, y, w, h = rect
    ax.set_position((x / fw, y / fh, w / fw, h / fh))


def _fit_map(ax, width, height):
    """Give an equal-scale map extra range on the short side, never crop it."""
    current = (*ax.get_xlim(), *ax.get_ylim())
    original, last = getattr(ax, '_lele_map_limits', (current, None))
    if current != last:  # A user zoom or pan replaces the last unpadded view.
        original = current
    x0, x1, y0, y1 = original
    dx, dy = x1 - x0, y1 - y0
    scale = max(abs(dx) / width, abs(dy) / height)
    xpad = (scale * width - abs(dx)) * (.5 if dx > 0 else -.5)
    ypad = (scale * height - abs(dy)) * (.5 if dy > 0 else -.5)
    ax.set_adjustable('datalim')
    bounds = (x0 - xpad, x1 + xpad, y0 - ypad, y1 + ypad)
    if bounds != current:
        ax.set_xlim(*bounds[:2], emit=False)
        ax.set_ylim(*bounds[2:], emit=False)
    ax._lele_map_limits = (original, (*ax.get_xlim(), *ax.get_ylim()))


def _extent(ax, renderer):
    # Only decorations belong to the margins. Data artists can lie arbitrarily
    # far outside the current view after a zoom.
    legend = ax.get_legend()
    extras = [legend] if legend is not None else []
    # Include visible peak/index labels, but ignore annotations whose anchor
    # has moved outside the plot when zooming in.
    for item in ax.texts:
        if isinstance(item, Annotation) and item.get_visible():
            anchor = item._get_position_xy(renderer)
            if ax.bbox.contains(*anchor):
                extras.append(item)
    if ax.name == '3d':
        # 3D axes project ticks and labels only during a draw.
        # Matplotlib estimates label offsets using the mean panel dimension.
        # Our projection scales by the shorter dimension.
        width, height = ax.bbox.size
        for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
            axis.labelpad = 10. + 15. * (max(width, height) / min(width, height) - 1.)
        with renderer._draw_disabled():
            ax.draw(renderer)
        extras.extend(a.label for a in (ax.xaxis, ax.yaxis, ax.zaxis))
    box = ax.get_tightbbox(renderer, call_axes_locator=False, bbox_extra_artists=extras)
    if box is None or not all(isfinite(v) for v in box.extents):
        box = ax.bbox
    return Bbox.from_extents(*(v / renderer.dpi for v in box.extents))


def _bar_rect(info, edge, w, h, gap):
    side = info['location']
    vertical = side in ('left', 'right')
    length = (h if vertical else w) * info['shrink']
    thickness = length / info['aspect']
    if vertical:
        x = edge.x1 + gap if side == 'right' else edge.x0 - gap - thickness
        return x, (h - length) / 2, thickness, length
    y = edge.y1 + gap if side == 'top' else edge.y0 - gap - thickness
    return (w - length) / 2, y, length, thickness


def _tracks(before, after, length, gap):
    """Return aligned panel origins, then the full span including edge padding."""
    offset = gap
    origins = []
    for a, b in zip(before, after):
        offset += a
        origins.append(offset)
        offset += length + b + gap
    return origins, offset


def layout_plot(figure):
    """Place each data box at its exact requested size, sharing twin axes."""
    if not figure.axes:
        return
    w, h = (v / MM for v in figure._lele_axes_mm)
    gap = 3.5 / MM
    # A tiny metric-only renderer avoids allocating a second full-size image.
    renderer = RendererAgg(1, 1, PREVIEW_DPI)
    figure.set_dpi(PREVIEW_DPI)
    cells, bars = {}, []
    for ax in figure.axes:
        info = getattr(ax, '_colorbar_info', None)
        if info:
            bars.append((ax, info))
            continue
        cells.setdefault(_cell(ax), []).append(ax)
        if ax.name == 'rectilinear' and ax.get_aspect() == 1.:
            _fit_map(ax, w, h)
        _set_rect(ax, (0, 0, w, h))
    if not cells:
        return
    rows = max(r for r, c in cells) + 1
    cols = max(c for r, c in cells) + 1
    rects, edges = {}, {}
    for cell, axes in cells.items():
        boxes = [Bbox.from_bounds(0, 0, w, h)]
        for ax in axes:
            rects[ax] = (cell, (0, 0, w, h))
            boxes.append(_extent(ax, renderer))
        edges[cell] = Bbox.union(boxes)

    for bar, info in bars:
        cell = _cell(info['parents'][0])
        rect = _bar_rect(info, edges[cell], w, h, gap)
        bar.set_axes_locator(None)
        bar.set_box_aspect(None)
        _set_rect(bar, rect)
        rects[bar] = cell, rect
        edges[cell] = Bbox.union([edges[cell], _extent(bar, renderer)])

    left, right = [0.] * cols, [0.] * cols
    bottom, top = [0.] * rows, [0.] * rows
    for (r, c), edge in edges.items():
        j = rows - 1 - r
        left[c] = max(left[c], -edge.x0)
        right[c] = max(right[c], edge.x1 - w)
        bottom[j] = max(bottom[j], -edge.y0)
        top[j] = max(top[j], edge.y1 - h)
    xs, page_w = _tracks(left, right, w, gap)
    ys, page_h = _tracks(bottom, top, h, gap)

    # Shared title and footer on work-function plots.
    inner_w = page_w
    offset = 0.
    for text, above in ((figure._suptitle, True), (figure._supxlabel, False)):
        if text is not None and text.get_visible():
            box = text.get_window_extent(renderer)
            page_w = max(page_w, box.width / renderer.dpi + 2 * gap)
            extra = box.height / renderer.dpi + gap
            page_h += extra
            if not above:
                offset += extra

    # Whole 150-dpi pixels give exact 300/600-dpi dimensions with no stretch.
    page_w, page_h = (ceil(v * PREVIEW_DPI) / PREVIEW_DPI for v in (page_w, page_h))
    dpi = min(PREVIEW_DPI, sqrt(_MAX_PREVIEW_PIXELS / (page_w * page_h)),
              30000 / max(page_w, page_h))
    figure.set_size_inches(page_w, page_h, forward=False)
    figure.set_dpi(dpi)
    # Snap only the origins. Otherwise wider tick text can shift a spine by a
    # fraction of a pixel, changing the rasterized box width by one pixel.
    xs = [round((x + (page_w - inner_w) / 2) * PREVIEW_DPI) / PREVIEW_DPI for x in xs]
    ys = [round((y + offset) * PREVIEW_DPI) / PREVIEW_DPI for y in ys]
    for ax, ((r, c), (x, y, width, height)) in rects.items():
        _set_rect(ax, (xs[c] + x, ys[rows - 1 - r] + y, width, height))
    if figure._suptitle is not None:
        figure._suptitle.set_position((.5, 1 - gap / page_h))
    if figure._supxlabel is not None:
        figure._supxlabel.set_position((.5, gap / page_h))
