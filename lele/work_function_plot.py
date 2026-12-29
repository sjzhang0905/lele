"""Draw an annotated planar potential without pyplot or global style changes."""
import numpy as np

CURVE = '#126386'
VACUUM = '#ac571d'
FERMI = '#79509d'
INK = '#20334a'


def plot_potential(figure, result, *, smoothed=False, title='', ylim=None, fontsize=13, width=1.65, sigma=0.):
    """A missing Fermi energy produces a potential preview only."""
    x, vacuum, fermi = result.distance, result.vacuum, result.fermi
    y = result.smooth if smoothed else result.raw
    if ylim is not None and (not np.isfinite(ylim).all() or ylim[0] >= ylim[1]):
        raise ValueError('The Y limits must increase and be finite.')

    figure.clear()
    if not hasattr(figure, '_lele_axes_mm'):
        figure.set_layout_engine('constrained', w_pad=.15, h_pad=.12)
    figure.set_facecolor('white')
    ax = figure.add_subplot(facecolor='white')
    if title:
        figure.suptitle(title, color=INK, weight='semibold', fontsize=fontsize*1.1, parse_math=False)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#dce5ea', linewidth=.75)
    ax.spines[['top', 'right']].set_visible(False)
    ax.spines[['bottom', 'left']].set_color('#8392a2')
    ax.tick_params(colors=INK, labelsize=.84*fontsize, pad=5, direction='out')
    from .curve_style import gaussian_samples
    ax.plot(x, gaussian_samples(y, sigma), color=CURVE, lw=width, zorder=3,
            label=('Smoothed' if smoothed else 'Planar mean') if fermi is None else None)
    ax.axhline(vacuum, color=VACUUM, ls='--', lw=1.2, zorder=4,
               label=rf'$E_{{\rm vac}}$ ≈ {vacuum:.3f} eV')
    if fermi is not None:
        ax.axhline(fermi, color=FERMI, ls=':', lw=1.5, zorder=4,
                   label=rf'$E_{{\rm F}}$ = {fermi:.3f} eV')
    if ylim is None:
        levels = [y.min(), y.max(), vacuum] + ([] if fermi is None else [fermi])
        bottom, top = min(levels), max(levels)
        pad = .10 * (top-bottom if top > bottom else 1.)
        ylim = bottom-pad, top+pad
    ax.set(xlim=(x[0], x[-1]), ylim=ylim)
    ax.set_xlabel('Distance (Å)', color=INK, fontsize=fontsize, labelpad=6)
    ax.set_ylabel('Smoothed potential (eV)' if smoothed else 'Planar potential (eV)',
                  color=INK, fontsize=fontsize, labelpad=6)

    indices = np.flatnonzero(result.selected)
    xa, xb = x[indices[[0, -1]]]
    if result.method == 'Top 5%' or xa == xb:
        # Fallback points need not be contiguous.
        ax.plot(x[indices], y[indices], '.', color=VACUUM, ms=5, zorder=5)
    else:
        ax.axvspan(xa, xb, color='#f8dca5', alpha=.45, lw=0, zorder=0)
    notes = [result.region]
    if fermi is None:
        notes.append(r'No $E_{\rm F}$')
    else:
        sign = '≈' if result.warnings else '='
        value = f'Φ {sign} {result.phi:.3f} eV'
        if (ylim[0] <= min(vacuum, fermi) and max(vacuum, fermi) <= ylim[1]
                and abs(vacuum-fermi) > .055*(ylim[1]-ylim[0])):
            span = x[-1] - x[0]
            arrow = float(np.clip(x[indices[len(indices)//2]], x[0]+.03*span, x[-1]-.03*span))
            ax.annotate('', (arrow, vacuum), (arrow, fermi),
                        arrowprops=dict(arrowstyle='<->', lw=1.4, color=INK,
                                        shrinkA=1, shrinkB=1), zorder=6)
            # A short arrow label keeps the curve visible even on narrow
            # canvases. Put the numerical value in the figure caption.
            right = arrow < x[0] + .8*span
            ax.annotate('Φ', (arrow, (vacuum+fermi)*.5), (6 if right else -6, 0),
                        textcoords='offset points', ha='left' if right else 'right',
                        va='center', weight='medium', fontsize=.93*fontsize, color=INK,
                        bbox=dict(fc='white', ec='none', alpha=.9, pad=2), zorder=7)
        notes.insert(0, value)
    if result.warnings:
        notes.append(result.warnings[0].replace('Potential is not flat', 'Nonflat potential'))
    figure.supxlabel('  ·  '.join(notes), fontsize=.78*fontsize, weight='medium',
                     color=VACUUM if result.warnings else '#43566c')
    ax.legend(loc='lower center', bbox_to_anchor=(.5, 1.0), ncol=2,
              fontsize=.8*fontsize, frameon=False, labelcolor=INK, columnspacing=1.25)
    return ax
