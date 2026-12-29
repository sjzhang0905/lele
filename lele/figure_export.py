"""Shared publication figure export: vectors first, configurable raster quality.

Import only from plotting windows: Matplotlib and Qt remain deferred at startup.
"""
from contextlib import ExitStack, contextmanager
from io import BytesIO
from pathlib import Path
import os
import tempfile

from .dialog_policy import QDialog, QFileDialog, QMessageBox
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT

from .png_export import MAX_CAPTURE_PIXELS, PngSettings

VECTOR_FORMATS = {'.svg', '.pdf'}
RASTER_FORMATS = {'.png', '.jpg', '.jpeg', '.tif', '.tiff'}
FILTERS = 'SVG vector (*.svg);;PDF vector (*.pdf);;PNG image (*.png);;JPEG image (*.jpg);;TIFF image (*.tif)'


def figure_output_path(filename, selected_filter='SVG vector (*.svg)'):
    """Honor an explicit supported suffix; otherwise append the selected one."""
    from .export_paths import image_export_path
    return image_export_path(filename, selected_filter, offered_filters=FILTERS, default='.svg')


def default_figure_path(parent, default_stem=None):
    if default_stem is not None:
        path = Path(default_stem)
        return path.with_suffix('.svg') if path.suffix.lower() in VECTOR_FORMATS | RASTER_FORMATS else path.with_name(path.name + '.svg')
    widget = parent
    while widget is not None:
        document = getattr(widget, 'document', None)
        path = getattr(document, 'path', None)
        if path is not None:
            source = Path(path)
            return source.with_name(source.stem + '_plot.svg')
        path = getattr(widget, 'source_path', None)
        if path is not None:
            source = Path(path)
            return source.with_name(source.stem + '_plot.svg')
        widget = widget.parent() if hasattr(widget, 'parent') else None
    return Path('lele_plot.svg')


@contextmanager
def _figure_background(figure, use_white):
    """Apply an opaque white page and plotting area only for this export."""
    from .render_options import WHITE_BACKGROUND
    with ExitStack() as restore:
        restore.callback(figure.canvas.draw_idle)
        if use_white:
            page = figure.patch
            restore.callback(page.set_visible, page.get_visible())
            restore.callback(page.set_alpha, page.get_alpha())
            page.set_visible(True)
            page.set_alpha(1.)
            for axis in figure.axes:
                patch = axis.patch
                color = patch.get_facecolor()
                if patch.get_visible() and color[3]:
                    restore.callback(patch.set_facecolor, color)
                    patch.set_facecolor(WHITE_BACKGROUND)
            yield dict(facecolor=WHITE_BACKGROUND, edgecolor=WHITE_BACKGROUND, transparent=False)
        else:
            yield dict(facecolor=figure.get_facecolor(), edgecolor=figure.get_edgecolor(), transparent=False)


@contextmanager
def _figure_size(figure, settings):
    old_size = figure.get_size_inches().copy()
    old_dpi = figure.dpi
    try:
        # Preserve font/line proportions while accommodating exact raster pixels.
        width = max(.1, float(old_size[0]))
        if hasattr(figure, '_lele_axes_mm'):
            # Never change the data box for raster output. Fractional pixels
            # from a custom resolution are handled by the final resample.
            scale = min(settings.width / width, settings.height / float(old_size[1]))
            yield scale * settings.supersample + 1.e-7
        else:
            figure.set_size_inches(width, width * settings.height / settings.width, forward=False)
            yield settings.width / width * settings.supersample
    finally:
        figure.set_size_inches(old_size, forward=False)
        figure.set_dpi(old_dpi)


def export_figure(path, figure, settings=None, *, raster_dpi=300):
    """Write atomically; SVG retains vector paths and editable text.

    Raster settings select exact output pixels and optional 2× supersampling.
    Smoothing changes rendering quality only, never the scientific data.
    """
    from matplotlib import rc_context
    from PIL import Image, ImageOps
    path = Path(path)
    if not path.suffix:
        path = figure_output_path(path)
    suffix = path.suffix.lower()
    if suffix not in VECTOR_FORMATS | RASTER_FORMATS:
        raise ValueError('Choose SVG, PDF, PNG, JPEG or TIFF.')
    if suffix in RASTER_FORMATS:
        if settings is None:
            raise ValueError('Raster export requires explicit resolution and smoothing settings.')
        if settings.width * settings.height * settings.supersample ** 2 > MAX_CAPTURE_PIXELS:
            raise ValueError('Choose a smaller image or turn off Smooth edges.')
    if hasattr(figure, '_lele_axes_mm'):
        from .plot_layout import layout_plot
        layout_plot(figure)
        if suffix in RASTER_FORMATS:
            raster_dpi = min(settings.width / figure.get_figwidth(),
                             settings.height / figure.get_figheight())
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix='.lele-figure-', suffix=suffix)
    os.close(descriptor)
    temporary = Path(name)
    try:
        white = settings is None or settings.white_background
        with (rc_context({'svg.fonttype': 'none', 'savefig.bbox': None}),
              _figure_background(figure, white) as background_args):
            if suffix in VECTOR_FORMATS:
                figure.savefig(temporary, format=suffix[1:], bbox_inches=None, **background_args)
            else:
                with _figure_size(figure, settings) as dpi, BytesIO() as buffer:
                    figure.savefig(buffer, format='png', dpi=dpi, bbox_inches=None, **background_args)
                    buffer.seek(0)
                    with Image.open(buffer) as source:
                        result = source.convert('RGB' if suffix in {'.jpg', '.jpeg'} else 'RGBA')
                    try:
                        background = ((255, 255, 255) if white else
                                      tuple(round(255 * v) for v in figure.get_facecolor()[:3]))
                        if result.size != (settings.width, settings.height):
                            size = (settings.width, settings.height)
                            if hasattr(figure, '_lele_axes_mm'):
                                resized = ImageOps.pad(result, size, Image.Resampling.LANCZOS, color=background)
                            else:
                                resized = result.resize(size, Image.Resampling.LANCZOS)
                            result.close()
                            result = resized
                        if settings.cropped:
                            from .png_export import crop_background
                            cropped = crop_background(result, background)
                            result.close()
                            result = cropped
                        fmt = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.tif': 'TIFF', '.tiff': 'TIFF'}[suffix]
                        extra = {'quality': 95, 'subsampling': 0} if fmt == 'JPEG' else {}
                        result.save(temporary, format=fmt, dpi=(raster_dpi, raster_dpi), **extra)
                    finally:
                        result.close()
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def save_figure_dialog(parent, figure, default_stem=None):
    """SVG-first file chooser, followed by quality controls for raster output."""
    path, selected_filter = QFileDialog.getSaveFileName(parent, 'Save plot',
        str(default_figure_path(parent, default_stem)), FILTERS, 'SVG vector (*.svg)')
    if not path:
        return None
    path = figure_output_path(path, selected_filter)
    settings = None
    if path.suffix.lower() in RASTER_FORMATS:
        from .png_dialog import PngExportDialog
        physical = hasattr(figure, '_lele_axes_mm')
        if physical:
            from .plot_layout import PREVIEW_DPI, layout_plot
            layout_plot(figure)
            width, height = (round(v * PREVIEW_DPI) for v in figure.get_size_inches())
        else:
            width, height = figure.canvas.get_width_height()
        dialog = PngExportDialog(parent, view_size=(width, height),
            title='Plot image quality', note='Choose output pixels and edge smoothing for this plot.',
            scene_image=False, plot_dpi=PREVIEW_DPI if physical else None,
            format_name={'.jpg': 'JPEG', '.jpeg': 'JPEG', '.tif': 'TIFF', '.tiff': 'TIFF'}.get(path.suffix.lower(), 'PNG'))
        dialog.smooth_check.setToolTip('Render twice as many pixels per side, then downsample with Lanczos. Data are unchanged.')
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        settings = dialog.settings()
    try:
        from .operations import ui_operation
        with ui_operation(parent, 'Exporting plot'):
            return export_figure(path, figure, settings)
    except Exception as exc:
        QMessageBox.warning(parent, 'Could not export plot', str(exc))
        return None


class FigureExportToolbar(NavigationToolbar2QT):
    """The usual plot controls, with the shared SVG-first Save action."""
    # Matplotlib's subplot-margin editor would conflict with physical sizes.
    toolitems = tuple(item for item in NavigationToolbar2QT.toolitems
                      if item[3] != 'configure_subplots')

    def __init__(self, canvas, parent, coordinates=True):
        super().__init__(canvas, parent, coordinates=coordinates)
        if hasattr(canvas, 'edit_size'):
            from PySide6.QtGui import QAction
            action = QAction('Plot…', self)
            action.setToolTip('Set the width and height inside the axes for each panel')
            action.triggered.connect(canvas.edit_size)
            self.insertAction(self.actions()[0], action)

    def save_figure(self, *args):
        return save_figure_dialog(self.parent(), self.canvas.figure)
