"""Figure construction from DOS curves. No desktop or source-file side effects."""
from dataclasses import dataclass
from .dos_curves import F_NAMES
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
    fill: bool = False
    legend: bool = True
    fermi: bool = True
    font: int = 10
    width: float = .8
    xlim: tuple | None = None
    ylim: tuple | None = None
    sigma: float = 1.
    sigma_unit: str = 'grid'
    full_range: bool = False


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


def _band_extent(distance, height, reach, pad):
    """Scan outwards from EF on one side. All distances are in eV."""
    peak = height.max(initial=0.)
    if not peak:
        return pad
    # A large, isolated semicore peak should not set the threshold at EF.
    local = height[distance <= reach].max(initial=0.)
    threshold = .001 * (local if local > 1.e-5 * peak else peak)
    indices = np.flatnonzero(height > threshold)
    active = distance[indices]
    if not active.size:
        return pad
    # Include the nearest band even for gaps wider than the initial window.
    reach = max(reach, active[0] + 1.)
    # Adjacent samples on a coarse grid cannot establish an empty interval.
    gaps = np.flatnonzero((np.diff(indices) > 1) & (np.diff(active) > 1.) & (active[1:] > reach))
    end = active[gaps[0]] if gaps.size else active[-1]
    if end <= reach + 4.:
        # Leave breathing room without exposing the next isolated peak.
        if gaps.size:
            pad = min(pad, .5 * (active[gaps[0]+1] - end))
        return end + pad
    # A continuous spectrum has no natural break. End in a nearby valley.
    candidates = np.flatnonzero((distance >= reach) & (distance <= reach + 4.))
    if candidates.size:
        return distance[candidates[height[candidates].argmin()]]
    return end + pad


def _tdos_window(curve, x, options):
    ef = curve.source.data.fermi + curve.source.offset(options.relative)
    full = (x[0], x[-1])
    if not x[0] <= ef <= x[-1] or len(x) < 5:
        return full
    step = (x[-1] - x[0]) / (len(x)-1)
    if step > 1.:
        return full
    height = np.maximum.reduce([np.abs(y) for _, y in curve.tracks()])
    if not height.any():
        return full
    sigma = options.sigma * step if options.sigma_unit == 'grid' else options.sigma
    pad = max(.5, 2 * step, 3 * sigma)
    left = x.searchsorted(ef, side='right')
    right = x.searchsorted(ef)
    low = _band_extent(ef - x[:left][::-1], height[:left][::-1], 6., pad)
    high = _band_extent(x[right:] - ef, height[right:], 4., pad)
    return max(x[0], ef - low), min(x[-1], ef + high)


def energy_limits(panels, energy, options):
    """Fit each visible total on its own shifted grid, then share the union."""
    if options.xlim is not None:
        return options.xlim
    full = min(x[0] for x in energy.values()), max(x[-1] for x in energy.values())
    if options.full_range:
        return full
    totals = {c.source: c for panel in panels for c in panel if not c.atoms}
    if not totals:
        return full
    windows = [_tdos_window(totals[s], x, options) if s in totals else (x[0], x[-1])
               for s, x in energy.items()]
    low, high = min(w[0] for w in windows), max(w[1] for w in windows)
    # Keep the view stable when adding projections, unless a selected orbital
    # would look empty solely because its weight lies outside the TDOS view.
    for panel in panels:
        for c in panel:
            if not c.atoms:
                continue
            x = energy[c.source]
            if low <= x[0] and high >= x[-1]:
                continue
            a, b = x.searchsorted(low), x.searchsorted(high, side='right')
            for _, y in c.tracks():
                if np.max(np.abs(y[a:b]), initial=0.) < .001 * np.max(np.abs(y)):
                    return full
    return low, high


def _legend(ax, lines, names, curves, font, targets):
    """Keep long, multi-component f legends out of the data rectangle."""
    from .plot_layout import MM
    size = getattr(ax.figure, '_lele_axes_mm', None)
    width = size[0] / MM if size else ax.figure.get_figwidth()
    if len(lines) > 1 and any(k in F_NAMES for c in curves for k in c.orbitals):
        from matplotlib.font_manager import FontProperties
        from matplotlib.textpath import TextToPath
        style = FontProperties(size=font)
        measure = TextToPath().get_text_width_height_descent
        column = max(measure(name, style, False)[0] for name in names) + 3.3 * font
        cols = min(len(lines), max(1, int((width * 72 - 6 * font) / column)))
        legend = ax.legend(lines, names, loc='lower center', bbox_to_anchor=(.5, 1.),
                           ncols=cols, frameon=False, columnspacing=1., borderaxespad=.2,
                           handlelength=1.6, handletextpad=.5, borderpad=.15, fontsize=font)
    else:
        cols = min(len(lines), max(1, int(width*8 / (max(map(len, names)) + 5))))
        legend = ax.legend(lines, names, loc='upper right', ncols=cols, frameon=True,
                           framealpha=.80, columnspacing=1.1, borderaxespad=.2,
                           handlelength=1.6, fontsize=font)
        legend.set_in_layout(False)
    for c, handle, text in zip(curves, legend.get_lines(), legend.get_texts()):
        text.set_parse_math(False)
        for item in (handle, text):
            item.set_picker(True)
            targets[item] = c


def reflow_legends(figure, targets):
    """Rewrap legends on width changes without resetting zoom or data."""
    for ax in figure.axes:
        legend = ax.get_legend()
        if legend is None:
            continue
        texts, lines = legend.get_texts(), legend.get_lines()
        if not texts or texts[0] not in targets:
            continue
        curves = [targets.pop(t) for t in texts]
        for line in lines:
            targets.pop(line)
        _legend(ax, lines, [t.get_text() for t in texts], curves, texts[0].get_fontsize(), targets)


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
    xlim = energy_limits(panels, energy, options)
    axes = figure.subplots(len(panels), 1, sharex=True, sharey=options.share_y, squeeze=False)[:, 0]
    labels = {'mirror': '', 'sum': 'sum', 'difference': 'difference',
              'up': 'up', 'down': 'down', 'density': '', 'mx': 'mx', 'my': 'my', 'mz': 'mz'}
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
            _legend(ax, lines, names, curves, options.font, targets)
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
