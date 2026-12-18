"""High-resolution PNG capture of the current scene, with reversible quality changes."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from math import ceil
from pathlib import Path
import os
import tempfile
from .backgrounds import Gradient, scene_background

MAX_OUTPUT_SIDE = 8192
MAX_CAPTURE_PIXELS = 128_000_000


@dataclass(frozen=True)
class PngSettings:
    width: int
    height: int
    supersample: int = 2
    cropped: bool = False
    white_background: bool = True

    def __post_init__(self):
        if any(isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= MAX_OUTPUT_SIDE
               for v in (self.width, self.height)):
            raise ValueError('PNG dimensions must be between 1 and 8192 pixels.')
        if self.supersample not in (1, 2):
            raise ValueError('Choose standard or smooth edges.')
        if not isinstance(self.cropped, bool):
            raise ValueError('Cropped must be enabled or disabled.')
        if not isinstance(self.white_background, bool):
            raise ValueError('White background must be enabled or disabled.')

    def capture_scale(self, source_size):
        width, height = source_size
        if width < 1 or height < 1:
            raise ValueError('The canvas has no renderable size.')
        scale = max(1, ceil(max(self.width / width, self.height / height) * self.supersample))
        if width * height * scale * scale > MAX_CAPTURE_PIXELS:
            raise ValueError('Choose a smaller PNG width or turn off Smooth edges.')
        return scale


def _objects(items):
    for item in items:
        if isinstance(item, (tuple, list)):
            yield from _objects(item)
        else:
            yield item


def _gradient_mask(image, gradient, tolerance):
    """Match VTK's pixel centers in bands to bound memory for large PNGs."""
    import numpy as np

    width, height = image.size
    transparent = 'A' in image.getbands() or 'transparency' in image.info
    first = np.asarray(gradient.first, dtype=np.float32)
    delta = np.asarray(gradient.end, dtype=np.float32) - first
    x = (np.arange(width, dtype=np.float32)[None, :] + .5) / width
    mask = np.empty((height, width), dtype=bool)
    for row in range(0, height, 128):
        stop = min(row+128, height)
        y = 1. - (np.arange(row, stop, dtype=np.float32)[:, None] + .5) / height
        fraction = np.minimum(1., gradient.fraction(x, y))
        expected = np.rint(first + fraction[..., None] * delta)
        with image.crop((0, row, width, stop)) as strip:
            values = np.asarray(strip.convert('RGBA' if transparent else 'RGB'))
            diff = np.abs(values[..., :3] - expected)
            if transparent:
                diff *= values[..., 3:] / np.float32(255.)
            mask[row:stop] = np.any(diff > tolerance, axis=2)
    return mask


def _solid_mask(image, background, tolerance):
    import numpy as np

    color = np.asarray(background, dtype=np.int16)
    if color.shape != (3,):
        raise ValueError('The image background needs three RGB components.')
    if 'A' in image.getbands() or 'transparency' in image.info:
        from PIL import Image
        with image.convert('RGBA') as rgba:
            composed = Image.new('RGB', image.size, tuple(map(int, color)))
            composed.paste(rgba, mask=rgba.getchannel('A'))
            values = np.asarray(composed, dtype=np.int16)
            composed.close()
    else:
        values = np.asarray(image.convert('RGB'), dtype=np.int16)
    return np.any(np.abs(values - color) > tolerance, axis=2)


def content_box(image, background, *, padding=None, tolerance=3):
    """Trim only empty margins; preserve labels, color bars, and all visible data.

    Return a padded (left, upper, right, lower) box, or None for a blank image.
    """
    import numpy as np

    match = _gradient_mask if isinstance(background, Gradient) else _solid_mask
    mask = match(image, background, tolerance)
    rows = np.flatnonzero(mask.any(axis=1))
    columns = np.flatnonzero(mask.any(axis=0))
    if not len(rows) or not len(columns):
        return None
    if padding is None:
        extent = min(columns[-1] - columns[0] + 1, rows[-1] - rows[0] + 1)
        padding = max(2, round(extent * .015))
    width, height = image.size
    box = (max(0, int(columns[0]) - padding), max(0, int(rows[0]) - padding),
           min(width, int(columns[-1]) + 1 + padding),
           min(height, int(rows[-1]) + 1 + padding))
    return box

def crop_background(image, background, *, padding=None, tolerance=3):
    box = content_box(image, background, padding=padding, tolerance=tolerance)
    return image.crop(box) if box else image.copy()


@contextmanager
def print_background(window, use_white):
    """Render on opaque white and restore the live canvas, including automatic legend text."""
    with ExitStack() as restore:
        if use_white:
            for scene in window.GetRenderers():
                if not scene.GetDraw():
                    continue
                if not scene.GetPreserveColorBuffer():
                    restore.callback(scene.SetBackground, *scene.GetBackground())
                    restore.callback(scene.SetBackgroundAlpha, scene.GetBackgroundAlpha())
                    restore.callback(scene.SetGradientBackground, scene.GetGradientBackground())
                    restore.callback(scene.SetTexturedBackground, scene.GetTexturedBackground())
                    scene.SetBackground(1., 1., 1.)
                    scene.SetBackgroundAlpha(1.)
                    scene.GradientBackgroundOff()
                    scene.TexturedBackgroundOff()
                for actor in scene.GetViewProps():
                    if actor.IsA('vtkScalarBarActor'):
                        texts = (actor.GetTitleTextProperty(), actor.GetLabelTextProperty())
                        color = (.1, .1, .1)
                    elif actor.GetObjectName() == 'lele-atom-legend-label':
                        texts = (actor.GetTextProperty(),)
                        color = (.10, .13, .18)
                    else:
                        continue
                    for text in texts:
                        restore.callback(text.SetColor, *text.GetColor())
                        text.SetColor(*color)
        yield


@contextmanager
def hidden_coordinate_axes(window, enabled):
    """Hide only LELE coordinate axes, then restore their exact visibility."""
    changed = []
    seen = set()

    def props(collection):
        for prop in collection:
            yield prop
            if prop.IsA('vtkPropAssembly'):
                yield from props(prop.GetParts())

    try:
        if enabled:
            for renderer in window.GetRenderers():
                for prop in props(renderer.GetViewProps()):
                    if id(prop) in seen:
                        continue
                    seen.add(id(prop))
                    if prop.GetObjectName() == 'lele-coordinate-axis':
                        changed.append((prop, prop.GetVisibility()))
                        prop.VisibilityOff()
        yield
    finally:
        for prop, visible in reversed(changed):
            prop.SetVisibility(visible)


@contextmanager
def smooth_meshes(items, enabled):
    """Increase sphere/tube/arrow tessellation for capture, then restore it."""
    changed = []
    seen = set()
    try:
        if enabled:
            for obj in _objects(items):
                if id(obj) in seen or not hasattr(obj, 'IsA'):
                    continue
                seen.add(id(obj))
                if obj.IsA('vtkSphereSource'):
                    values = [('ThetaResolution', obj.GetThetaResolution(), 64),
                              ('PhiResolution', obj.GetPhiResolution(), 48)]
                elif obj.IsA('vtkTubeFilter'):
                    values = [('NumberOfSides', obj.GetNumberOfSides(), 32)]
                elif obj.IsA('vtkArrowSource'):
                    values = [('TipResolution', obj.GetTipResolution(), 32),
                              ('ShaftResolution', obj.GetShaftResolution(), 32)]
                else:
                    continue
                changed.append((obj, values))
                for name, old, requested in values:
                    getattr(obj, 'Set' + name)(max(old, requested))
                obj.Update()
        yield
    finally:
        for obj, values in reversed(changed):
            for name, old, _ in values:
                getattr(obj, 'Set' + name)(old)
            obj.Update()


@contextmanager
def frozen_overlays(window):
    """Render overlay snapshots without orientation-widget tile callbacks."""
    from vtkmodules.vtkRenderingCore import vtkCamera, vtkRenderer, vtkTextProperty

    def copy_prop(prop):
        duplicate = prop.NewInstance()
        if prop.IsA('vtkPropAssembly'):
            for field in ('Visibility', 'Pickable', 'UseBounds'):
                getattr(duplicate, 'Set' + field)(getattr(prop, 'Get' + field)())
            for part in prop.GetParts():
                if part.GetVisibility():
                    duplicate.AddPart(copy_prop(part))
        else:
            duplicate.ShallowCopy(prop)
        if hasattr(prop, 'GetTextProperty'):
            text = vtkTextProperty()
            text.ShallowCopy(prop.GetTextProperty())
            duplicate.SetTextProperty(text)
            duplicate.SetInput(prop.GetInput())
            if hasattr(prop, 'GetDisplayOffset'):
                duplicate.SetDisplayOffset(prop.GetDisplayOffset())
        return duplicate

    changed = []
    try:
        for original in list(window.GetRenderers()):
            if original.GetLayer() == 0 or not original.GetDraw():
                continue
            clone = vtkRenderer()
            clone.SetLayer(original.GetLayer())
            clone.SetViewport(original.GetViewport())
            clone.SetBackground(original.GetBackground())
            clone.SetPreserveColorBuffer(original.GetPreserveColorBuffer())
            clone.SetPreserveDepthBuffer(original.GetPreserveDepthBuffer())
            camera = vtkCamera()
            camera.DeepCopy(original.GetActiveCamera())
            clone.SetActiveCamera(camera)
            for prop in original.GetViewProps():
                # Billboard actors retain renderer-specific text geometry.
                # Use independent actors so capture cannot poison live caches.
                if prop.GetVisibility():
                    clone.AddViewProp(copy_prop(prop))
            for light in original.GetLights():
                clone.AddLight(light)
            changed.append((original, clone, original.GetViewport()))
            # Keep the widget's renderer attached: its native callbacks still
            # expect a window, but must not redraw/reframe the captured overlay.
            original.DrawOff()
            window.AddRenderer(clone)
        yield
    finally:
        for original, clone, viewport in reversed(changed):
            window.RemoveRenderer(clone)
            original.SetViewport(viewport)
            original.DrawOn()


@contextmanager
def scaled_world_text(actors, scale):
    """Refine 3D text rasters without changing their world-space transforms."""
    from vtkmodules.vtkCommonMath import vtkMatrix4x4
    saved = []
    try:
        for actor in actors:
            matrix = actor.GetUserMatrix()
            if matrix is None:
                continue
            prop = actor.GetTextProperty()
            size = prop.GetFontSize()
            requested = max(1, round(size * scale))
            factor = requested / size
            refined = vtkMatrix4x4()
            refined.DeepCopy(matrix)
            for row in range(3):
                for column in range(3):
                    refined.SetElement(row, column, matrix.GetElement(row, column) / factor)
            saved.append((actor, matrix, prop, size))
            prop.SetFontSize(requested)
            actor.SetUserMatrix(refined)
        yield
    finally:
        for actor, matrix, prop, size in reversed(saved):
            prop.SetFontSize(size)
            actor.SetUserMatrix(matrix)


@contextmanager
def scaled_annotations(window, scale):
    """Keep pixel-sized text and lines proportional in the tiled capture."""
    saved = []
    seen = set()
    world_text = []

    def props(collection):
        for prop in collection:
            yield prop
            if prop.IsA('vtkPropAssembly'):
                yield from props(prop.GetParts())

    try:
        for renderer in window.GetRenderers():
            if not renderer.GetDraw():
                continue
            for prop in props(renderer.GetViewProps()):
                if prop.IsA('vtkTextActor3D'):
                    world_text.append(prop)
                # VTK's 2-D text actors already account for the tile scale.
                # Billboard text in 3-D needs explicit pixel-size scaling.
                if prop.IsA('vtkBillboardTextActor3D'):
                    text = prop.GetTextProperty()
                    key = (id(text), 'FontSize')
                    if key not in seen:
                        seen.add(key)
                        size = text.GetFontSize()
                        saved.append((text, 'FontSize', size))
                        text.SetFontSize(size * scale)
                if prop.IsA('vtkActor2D') and hasattr(prop, 'GetMapper'):
                    mapper = prop.GetMapper()
                    if mapper and mapper.IsA('vtkLabeledDataMapper'):
                        text = mapper.GetLabelTextProperty()
                        key = (id(text), 'FontSize')
                        if key not in seen:
                            seen.add(key)
                            size = text.GetFontSize()
                            saved.append((text, 'FontSize', size))
                            text.SetFontSize(size * scale)
                if hasattr(prop, 'GetProperty'):
                    material = prop.GetProperty()
                    for name in ('LineWidth', 'PointSize'):
                        if not hasattr(material, 'Get' + name):
                            continue
                        key = (id(material), name)
                        if key not in seen:
                            seen.add(key)
                            value = getattr(material, 'Get' + name)()
                            saved.append((material, name, value))
                            getattr(material, 'Set' + name)(value * scale)
        with scaled_world_text(world_text, scale):
            yield
    finally:
        for obj, name, value in reversed(saved):
            getattr(obj, 'Set' + name)(value)


def export_png(path, window, settings, *, mesh_items=(), progress=None):
    """Capture the live scene in tiles, smooth to exact pixels, and save atomically."""
    from PIL import Image
    from vtkmodules.vtkRenderingCore import vtkCamera, vtkWindowToImageFilter
    from vtkmodules.util.numpy_support import vtk_to_numpy

    scale = settings.capture_scale(window.GetSize())
    from .export_paths import image_export_path
    path = image_export_path(path, 'PNG (*.png)')
    tile_scale = window.GetTileScale()
    tile_viewport = window.GetTileViewport()
    cameras = []
    renderers = window.GetRenderers()
    renderers.InitTraversal()
    for _ in range(renderers.GetNumberOfItems()):
        renderer = renderers.GetNextItem()
        camera = renderer.GetActiveCamera()
        saved = vtkCamera()
        saved.DeepCopy(camera)
        cameras.append((camera, saved))

    def report(label, value=0., total=1.):
        if progress is not None:
            progress(label, value, total)

    temporary = None
    image = None
    try:
        with (print_background(window, settings.white_background),
              smooth_meshes(mesh_items, settings.supersample > 1),
              hidden_coordinate_axes(window, settings.cropped),
              frozen_overlays(window), scaled_annotations(window, scale)):
            report('Rendering high-resolution PNG')
            capture = vtkWindowToImageFilter()
            capture.SetInput(window)
            capture.ShouldRerenderOn()
            capture.SetInputBufferTypeToRGB()
            capture.SetScale(scale)
            # Overlapping VTK tiles can introduce dark scanlines on a blank
            # background. Capture contiguous tiles and downsample the result.
            capture.FixBoundaryOff()
            capture.ReadFrontBufferOff()
            capture.AddObserver('ProgressEvent', lambda obj, _: report('Rendering PNG', obj.GetProgress()))
            capture.Update()
            if capture.GetErrorCode():
                raise RuntimeError('The renderer could not capture the PNG image.')
            data = capture.GetOutput()
            width, height, _ = data.GetDimensions()
            if width < 1 or height < 1 or data.GetPointData().GetScalars() is None:
                raise RuntimeError('The renderer returned an empty image.')
            pixels = vtk_to_numpy(data.GetPointData().GetScalars()).reshape(height, width, 3)
            image = Image.fromarray(pixels[::-1].copy())
            if image.size != (settings.width, settings.height):
                report('Smoothing PNG edges')
                resized = image.resize((settings.width, settings.height), Image.Resampling.LANCZOS)
                image.close()
                image = resized
            if settings.cropped:
                primary = next((r for r in window.GetRenderers() if r.GetLayer() == 0), None)
                background = scene_background(primary)
                cropped = crop_background(image, background)
                image.close()
                image = cropped
            report('Writing PNG')
            descriptor, name = tempfile.mkstemp(dir=path.parent, prefix='.lele-png-', suffix='.tmp')
            os.close(descriptor)
            temporary = Path(name)
            image.save(temporary, format='PNG', dpi=(300, 300))
            os.replace(temporary, path)
            report('PNG saved', 1.)
    finally:
        if image is not None:
            image.close()
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        for camera, saved in cameras:
            camera.DeepCopy(saved)
            camera.Modified()
        window.SetTileScale(tile_scale)
        window.SetTileViewport(tile_viewport)
        window.Render()
    return path
