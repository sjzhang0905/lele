"""Dual-axis plots of signed COHP and its integral. Independent of the desktop."""
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .cohp_curves import make_curve, projection_text

RED, BLUE = '#C63238', '#146AAA'
PAGE_SIZE = 3


@dataclass(frozen=True)
class Options:
    sigma: float = .5
    limits: tuple | None = None
    integrated: bool = True
    font: int = 10
    width: float = 1.45


def smooth(data, sigma):
    radius = int(3 * sigma)
    if radius < 1:
        return data
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-.5 * (x / sigma) ** 2)
    kernel /= kernel.sum()
    # Replicate edge values so a nonzero integrated tail does not drop to zero.
    return np.convolve(np.pad(data, radius, mode='edge'), kernel, mode='valid')


def draw_cohp(figure, energy, curves, options, empty='Select bonds to plot'):
    from matplotlib.ticker import MaxNLocator

    figure.clear()
    if not curves:
        figure.text(.5, .5, empty, color='#445369', ha='center', va='center', wrap=True)
        return
    lo, hi = options.limits or (energy[0], energy[-1])
    if not np.isfinite([lo, hi]).all() or lo >= hi or hi <= energy[0] or lo >= energy[-1]:
        raise ValueError('Choose an increasing energy range overlapping the data.')
    font = options.font
    # Use common limits across the panels on this page. Include neighbours so
    # zooming between adjacent energy samples still shows the connecting line.
    left = max(0, np.searchsorted(energy, lo) - 1)
    right = min(len(energy), np.searchsorted(energy, hi) + 1)
    axes = figure.subplots(1, len(curves), sharey=True, squeeze=False)[0]
    twins = []
    for j, (ax, curve) in enumerate(zip(axes, curves)):
        ax.set_ylim(lo, hi)
        ax.axhline(0., color='#6A7783', ls='--', lw=.85)
        ax.axvline(0., color='#84909B', ls='--', lw=.75)
        ax.set_axisbelow(True)
        ax.tick_params(axis='y', labelsize=font-1)
        if j == 0:
            ax.set_ylabel(r'$E-E_{\mathrm{F}}$ (eV)', fontsize=font+1)
        heading = curve.title
        if curve.pairs is not None:
            heading += '\n' + projection_text(curve.pairs)
        heading += f'\n−ICOHP(E$_{{\\rm F}}$)  {curve.ef:.5f} eV'
        facing = ax
        configs = [(ax, 'bottom', RED, '−COHP')]
        if options.integrated:
            facing = ax.twiny()
            twins.append(facing)
            configs.append((facing, 'top', BLUE, '−ICOHP (eV)'))
            ax.spines['top'].set_visible(False)
            facing.spines['bottom'].set_visible(False)
        for col, (side, edge, colour, name) in enumerate(configs):
            side.plot(smooth(curve.values[:, col], options.sigma), energy,
                      color=colour, lw=options.width, label=name)
            side.set_xlabel(name, color=colour, fontsize=font+1)
            side.spines[edge].set_color(colour)
            side.tick_params(axis='x', labelsize=font-1, colors=colour)
            side.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        if not hasattr(figure, '_lele_axes_mm'):
            ax.set_box_aspect(1.72)
        facing.set_title(heading, fontsize=font, color='#22344A', pad=10)
    for group in (axes, twins):
        if not len(group):
            continue
        subset = [a.lines[-1].get_xdata()[left:right] for a in group]
        a, b = min(0., *(v.min() for v in subset)), max(0., *(v.max() for v in subset))
        margin = .07 * (b - a) if b > a else .1
        for side in group:
            side.set_xlim(a - margin, b + margin)


def individual_svgs(folder, data, indices, pairs, options, size_mm=None):
    """One SVG per selected bond, never overwrite a prior export."""
    from matplotlib.figure import Figure
    from .figure_export import export_figure
    from .plot_layout import PORTRAIT_MM, configure_plot
    from .output_text import load_progress

    ids = tuple(dict.fromkeys(indices))
    folder = Path(folder)
    paths = [folder / f'COHP_bond_{data.bonds[i].number}.svg' for i in ids]
    if any(p.exists() for p in paths):
        raise ValueError('Some target SVGs already exist. Choose another folder.')
    report = load_progress('Exporting individual COHP plots', len(ids))
    with TemporaryDirectory(dir=folder) as tmp:
        fig = Figure(facecolor='white')
        configure_plot(fig, size_mm or PORTRAIT_MM)
        for n, (i, path) in enumerate(zip(ids, paths)):
            curve = make_curve(data, (i,), pairs)
            draw_cohp(fig, data.energy, [curve], options)
            export_figure(Path(tmp) / path.name, fig)
            report(n+1)
        for path in paths:
            with path.open('xb') as out:
                out.write((Path(tmp) / path.name).read_bytes())
    return paths
