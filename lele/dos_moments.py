"""Gaussian broadening and shell-resolved first moments for displayed DOS."""
import numpy as np


def broaden(energy, values, sigma, unit='grid'):
    """Use a Gaussian standard deviation in grid steps or eV with reflecting ends."""
    if not np.isfinite(sigma) or sigma < 0:
        raise ValueError('Gaussian σ must be finite and nonnegative.')
    if sigma == 0 or len(energy) < 2:
        return values
    from scipy.ndimage import gaussian_filter1d
    span = energy[-1] - energy[0]
    step = span / (len(energy)-1)
    width = sigma / step if unit == 'eV' else sigma
    grid = np.linspace(energy[0], energy[-1], len(energy))
    uniform = np.allclose(grid, energy, atol=step*.001, rtol=0)
    signal = values if uniform else np.interp(grid, energy, values)
    if width < 32:
        smooth = gaussian_filter1d(signal, width, mode='reflect') if width > .125 else signal
    else:
        from scipy.fft import dct, idct
        # A cosine expansion mirrors the spectrum at each end without allocating
        # a kernel whose length depends on sigma divided by the energy spacing.
        omega = np.arange(len(signal)) * (np.pi / len(signal))
        smooth = idct(dct(signal) * np.exp(-.5 * (width*omega)**2))
    return smooth if uniform else np.interp(energy, grid, smooth)


def shell_densities(curves, sigma, unit):
    """One positive charge density per source and visible shell, counting each site/orbital once."""
    selected = {}
    for curve in curves:
        if not curve.visible or not curve.atoms:
            continue
        terms = selected.setdefault(curve.source, {})
        for orbital in curve.orbitals:
            terms.setdefault(orbital, set()).update(curve.atoms)
    result = {}
    for source, terms in selected.items():
        data = source.data
        if source.mode in ('difference', 'mx', 'my', 'mz'):
            result[source] = {}
            continue
        channels = {'up': (0,), 'down': (1,)}.get(source.mode,
                    (0,1) if len(data.channels)==2 else (0,))
        shells = {}
        for orbital, sites in terms.items():
            shell = orbital[0]
            if shell not in shells:
                shells[shell] = np.zeros(len(data.energy))
            col = data.layout.orbitals.index(orbital)
            for site in sites:
                for channel in channels:
                    shells[shell] += data.projected[site,col,channel]
        result[source] = {shell:broaden(data.energy, density, sigma, unit) for shell,density in shells.items()}
    return result


def center(x, density, bounds):
    lo, hi = max(x[0], min(bounds)), min(x[-1], max(bounds))
    if lo >= hi:
        return None
    inner = slice(np.searchsorted(x, lo, side='right'), np.searchsorted(x, hi))
    grid = np.r_[lo, x[inner], hi]
    y = np.r_[np.interp(lo,x,density), density[inner], np.interp(hi,x,density)]
    dx = np.diff(grid)
    weight = .5 * np.dot(dx, y[:-1]+y[1:])
    if weight <= 0:
        return None
    # Integrate the same piecewise-linear curve shown on the axes.
    moment = np.dot(dx/6., y[:-1]*(2*grid[:-1]+grid[1:]) + y[1:]*(grid[:-1]+2*grid[1:]))
    return moment / weight


def describe_centers(densities, relative, bounds):
    lines = []
    for source, shells in densities.items():
        x = source.data.energy + source.offset(relative)
        values = []
        for shell in 'spdf':
            if shell in shells:
                value = center(x, shells[shell], bounds)
                values.append(f'{shell}  {value:+.3f}' if value is not None else f'{shell}  —')
        if not values:
            values.append('signed spin / magnetization view')
        prefix = source.name+'    ' if len(densities)>1 else ''
        lines.append(prefix+'    '.join(values))
    return 'Band centers (eV)    ' + ('    |    '.join(lines) if lines else 'Add visible projected DOS')

