"""Figure construction from DOS curves. No desktop or source-file side effects."""
from dataclasses import dataclass
from .dos_moments import broaden

import numpy as np


COLORS = ('#236AA0', '#D05B30', '#11847D', '#8256AC', '#AE3869', '#998015',
          '#3F8DAC', '#676342', '#556ABD', '#C54747')
TOTAL_COLOR = '#384458'
MAX_PANELS = 12


@dataclass(frozen=True)
class PlotOptions:
    layout: str = 'panels'
    relative: bool = True
    share_y: bool = False
    fill: bool = True
    legend: bool = True
    fermi: bool = True
    font: int = 10
    width: float = 1.3
    xlim: tuple | None = None
    ylim: tuple | None = None
    sigma: float = 1.
    sigma_unit: str = 'grid'


def panel_groups(curves, layout):
    groups = {}
    for j, curve in enumerate(curves):
        if not curve.visible:
            continue
        k = curve.panel if layout == 'panels' else (j if layout == 'single' else 1)
        groups.setdefault(k, []).append(curve)
    if len(groups) > MAX_PANELS:
        raise ValueError(f'Use at most {MAX_PANELS} panels. Hide some curves or group them by panel.')
    return [groups[k] for k in sorted(groups)]


def draw_dos(figure, panels, options):
    """Return artist → curve mappings for clicks in the nonmodal window."""
    from matplotlib.ticker import MaxNLocator
    figure.clear()
    targets = {}
    if not panels:
        figure.text(.5, .5, 'No visible curves', ha='center', va='center', color=TOTAL_COLOR)
        return targets
    sources = {c.source for panel in panels for c in panel}
    energy = {s: s.data.energy + s.offset(options.relative) for s in sources}
    xlim = options.xlim or (min(x[0] for x in energy.values()), max(x[-1] for x in energy.values()))
    axes = figure.subplots(len(panels), 1, sharex=True, sharey=options.share_y, squeeze=False)[:, 0]
    labels = {'mirror': '↑ / ↓', 'sum': '↑ + ↓', 'difference': '↑ − ↓',
              'up': '↑', 'down': '↓', 'density': '', 'mx': 'mx', 'my': 'my', 'mz': 'mz'}
    bounds = []
    for ax, curves in zip(axes, panels):
        low = high = 0.
        bipolar = False
        used_fermi = set()
        lines, names = [], []
        ax.set_facecolor('white')
        for j, c in enumerate(curves):
            x, mode = energy[c.source], c.source.mode
            tracks = c.tracks()
            two = len(tracks) == 2
            if not two:
                mode = tracks[0][0]
            bipolar |= two or mode in ('difference', 'mx', 'my', 'mz')
            color = c.color or COLORS[j % len(COLORS)]
            name = ((c.source.name + ' · ') if len(sources) > 1 else '') + c.label
            if c.mean and not all(v.mean for v in curves):
                name += ' / atom'
            if labels[mode]:
                name += '  ' + labels[mode]
            names.append(name)
            local = (x >= xlim[0]) & (x <= xlim[1])
            for k, (_, y) in enumerate(tracks):
                y = broaden(c.source.data.energy, y, options.sigma, options.sigma_unit)
                vals = y[local]
                if vals.size:
                    low, high = min(low, vals.min()), max(high, vals.max())
                edge = np.interp(xlim, x, y, left=0., right=0.)
                low, high = min(low, edge.min()), max(high, edge.max())
                line, = ax.plot(x, y, color=color, linewidth=options.width, picker=4)
                targets[line] = c
                if k == 0:
                    lines.append(line)
                if options.fill:
                    ax.fill_between(x, 0., y, color=color, alpha=.15, linewidth=0, zorder=1)
            ef = c.source.data.fermi + c.source.offset(options.relative)
            if options.fermi and round(ef, 8) not in used_fermi:
                used_fermi.add(round(ef, 8))
                ax.axvline(ef, color='#707783', linestyle='--', linewidth=.9, zorder=1)
        ax.axhline(0, color='#78818b', linewidth=.65, zorder=1)
        if bipolar:
            high = 1.09 * (max(abs(low), abs(high)) or 1.)
            low = -high
        else:
            low *= 1.09
            high = high * 1.09 or (1. if low == 0. else 0.)
        bounds.append((low, high))
        title = 'PDOS' if all(c.atoms for c in curves) else 'DOS'
        unit = 'states/eV/atom' if all(c.mean for c in curves) else 'states/eV'
        ax.set_ylabel(f'{title} ({unit})', fontsize=options.font)
        ax.tick_params(direction='in', top=True, right=True, labelsize=options.font)
        if len(axes) > 2:
            ax.yaxis.set_major_locator(MaxNLocator(5))
        if options.legend:
            cols = min(len(lines), max(1, int(figure.get_figwidth()*8 / (max(map(len, names)) + 5))))
            legend = ax.legend(lines, names, loc='upper right',
                               ncols=cols, frameon=True, framealpha=.80, columnspacing=1.1, borderaxespad=.2,
                               handlelength=1.6, fontsize=options.font)
            legend.set_in_layout(False)
            for c, handle, text in zip(curves, legend.get_lines(), legend.get_texts()):
                text.set_parse_math(False)
                for item in (handle, text):
                    item.set_picker(True)
                    targets[item] = c
    shared = min(b[0] for b in bounds), max(b[1] for b in bounds)
    for ax, b in zip(axes, bounds):
        ax.set_ylim(options.ylim or (shared if options.share_y else b))
    axes[-1].set_xlim(xlim)
    axis = r'$E - E_{\rm F}$' if options.relative else r'$E$'
    if any(src.shift for src in sources):
        axis += ' + shift'
    axes[-1].set_xlabel(axis + ' (eV)', fontsize=options.font)
    figure.align_ylabels(axes)
    return targets
