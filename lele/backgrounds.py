"""Background settings shared by the scene, legends and export. No backend imports."""
from dataclasses import dataclass
import re

DEFAULT_END = '#D6E3EF'
# Keep the UI labels separate from VTK's wrapped enum names (VTK 9.3+).
GRADIENT_MODES = {
    'Vertical': 'VTK_GRADIENT_VERTICAL',
    'Horizontal': 'VTK_GRADIENT_HORIZONTAL',
    'Radial': 'VTK_GRADIENT_RADIAL_VIEWPORT_FARTHEST_SIDE',
    'Glow': 'VTK_GRADIENT_RADIAL_VIEWPORT_FARTHEST_CORNER',
}
BACKGROUND_MODES = ('Solid', *GRADIENT_MODES)
BACKGROUND_PRESETS = {
    'Mist': ('Vertical', '#FFFFFF', DEFAULT_END),
    'Glacier': ('Glow', '#FFFFFF', '#A5C6DD'),
    'Linen': ('Horizontal', '#F8E6D2', '#FAFAF6'),
    'Sage': ('Radial', '#FCFFFC', '#B4CFC5'),
    'Dawn': ('Vertical', '#FFE3CF', '#B0CDE6'),
    'Lagoon': ('Horizontal', '#10334C', '#206E78'),
    'Graphite': ('Radial', '#596673', '#18212B'),
    'Midnight': ('Glow', '#2D5174', '#08111F'),
}


def validate_background(mode, first, end):
    if mode not in BACKGROUND_MODES:
        raise ValueError('Invalid background mode')
    for color in (first, end):
        if not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color):
            raise ValueError('Invalid background color')


def rgb(hex_color):
    c = hex_color.lstrip('#')
    return tuple(int(c[i:i+2], 16) / 255.0 for i in (0, 2, 4))


def random_background(options, *, kind='current', rng=None):
    """Pick display colors once. Keep both ends on the same side of mid-gray."""
    from colorsys import hls_to_rgb
    from random import SystemRandom

    if rng is None:
        rng = SystemRandom()
    if kind == 'current':
        mode = options.background_mode
    elif kind == 'solid':
        mode = 'Solid'
    elif kind == 'gradient':
        mode = rng.choice(tuple(GRADIENT_MODES))
    else:
        raise ValueError('Unknown background choice')

    def color(hue, lightness, saturation):
        channels = hls_to_rgb(hue % 1., lightness, saturation)
        return '#' + ''.join(f'{round(255 * value):02X}' for value in channels)

    # Favor pale colors for molecular figures. Vary hue and brightness together
    # so successive clicks remain distinct, including very desaturated colors.
    pale = rng.random() < .7
    hue = rng.random()
    lightness = rng.uniform(.82, .94) if pale else rng.uniform(.12, .26)
    saturation = rng.uniform(.22, .56)
    first = color(hue, lightness, saturation)
    if max(abs(a - b) for a, b in zip(rgb(first), rgb(options.background))) < .07:
        lightness += -.1 if pale else .1
        first = color(hue, lightness, saturation)
    if mode == 'Solid':
        return mode, first, options.background_end
    other_hue = hue + rng.uniform(-.15, .15)
    end = color(other_hue, rng.uniform(.63, .71) if pale else rng.uniform(.035, .08), saturation)
    if rng.random() < .5 and end.lower() != options.background.lower():
        first, end = end, first
    return mode, first, end


def apply_background(scene, options):
    """VTK draws the background in the existing viewport, with no extra actors."""
    scene.SetBackground(rgb(options.background))
    if options.background_mode == 'Solid':
        scene.GradientBackgroundOff()
        return
    scene.SetBackground2(rgb(options.background_end))
    scene.SetGradientMode(getattr(scene.GradientModes, GRADIENT_MODES[options.background_mode]))
    scene.GradientBackgroundOn()


@dataclass(frozen=True)
class Gradient:
    """Normalized viewport coordinates start at the bottom left. RGB is 0..255."""
    mode: str
    first: tuple
    end: tuple

    def fraction(self, x, y):
        # Also accepts broadcast arrays for cropped image export.
        if self.mode == 'Vertical':
            return y
        if self.mode == 'Horizontal':
            return x
        radius_squared = (2*x-1)**2 + (2*y-1)**2
        return (radius_squared * (.5 if self.mode == 'Glow' else 1.))**.5


def scene_background(scene):
    """Read the active background including any temporary print override."""
    if scene is None:
        return (255, 255, 255)
    first = tuple(round(255 * v) for v in scene.GetBackground())
    if not scene.GetGradientBackground():
        return first
    mode = next(name for name, enum in GRADIENT_MODES.items()
                if scene.GetGradientMode() == getattr(scene.GradientModes, enum))
    return Gradient(mode, first, tuple(round(255 * v) for v in scene.GetBackground2()))


def background_lightness(background, x, y):
    if not isinstance(background, Gradient):
        return sum(background) / 765.
    t = min(1., max(0., background.fraction(x, y)))
    return ((1.-t)*sum(background.first) + t*sum(background.end)) / 765.


def option_background(options, first=None):
    start = tuple(round(255*v) for v in rgb(first or options.background))
    mode = getattr(options, 'background_mode', 'Solid')
    if mode == 'Solid':
        return start
    return Gradient(mode, start, tuple(round(255*v) for v in rgb(options.background_end)))

