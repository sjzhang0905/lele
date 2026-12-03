"""Shared color scales for Matplotlib and VTK slices. Safe to import at startup."""
from functools import lru_cache

# Names are also saved in projects. Color ordering runs from low to high.
BGR = 'VESTA B-G-R'
RGB = 'VESTA R-G-B'
DIVERGING = ('Blue-white-red', 'Red-white-blue')
_BUILTIN = {'Blue-white-red': 'RdBu_r', 'Viridis': 'viridis', 'Red-white-blue': 'RdBu',
            'Cividis': 'cividis', 'Plasma': 'plasma', 'Inferno': 'inferno',
            'Magma': 'magma', 'Grayscale': 'gray'}
FIELD_PALETTES = ('Auto', 'Blue-white-red', 'Viridis', BGR, RGB, 'Red-white-blue',
                  'Cividis', 'Plasma', 'Inferno', 'Magma', 'Grayscale')
PALETTE_HINT = ('Colors run from low to high. VESTA B-G-R has blue at the minimum, '
                'green at the midpoint and red at the maximum. R-G-B reverses the scale.')


@lru_cache(maxsize=len(FIELD_PALETTES))
def slice_colormap(name):
    from matplotlib import colormaps
    from matplotlib.colors import LinearSegmentedColormap
    if name in (BGR, RGB):
        # VESTA manual §12.1.6. Green is the range midpoint, even for
        # asymmetric limits. Include cyan and yellow between the primaries.
        stops = ['#0000ff', '#00ffff', '#00ff00', '#ffff00', '#ff0000']
        return LinearSegmentedColormap.from_list(name, stops if name == BGR else stops[::-1], N=257)
    return colormaps[_BUILTIN[name]]


def slice_norm(name, limits):
    from matplotlib.colors import Normalize, TwoSlopeNorm
    lo, hi = limits
    if name in DIVERGING and lo < 0 < hi:
        return TwoSlopeNorm(vcenter=0., vmin=lo, vmax=hi)
    return Normalize(lo, hi, clip=True)
