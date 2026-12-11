"""Band paths, occupation-based edge markers and viewport-aware picking."""
from dataclasses import dataclass
import numpy as np
from .band_analysis import reference

SPIN_COLORS = ('#196591', '#BD4934')
ACCENT = '#15577E'
INK = '#233749'


@dataclass(frozen=True)
class Style:
    zero: str = 'fermi'
    limits: tuple = (-4., 4.)
    spin: int | None = None
    colored: bool = True
    edges: bool = True
    ef_line: bool = True
    font: int = 10
    width: float = 1.15
    boost: float = 4.2
    legend: bool = False
    sigma: float = 0.


def displayed_energies(data, sigma):
    if sigma <= 0:
        return data.energies
    from scipy.ndimage import gaussian_filter1d
    spins, nk, bands = data.energies.shape
    segments = data.energies.reshape(spins, -1, data.path.per_segment, bands)
    values = gaussian_filter1d(segments, sigma, axis=2, mode='nearest')
    # Preserve the actual energies at symmetry points and either side of breaks.
    values[:, :, (0, -1), :] = segments[:, :, (0, -1), :]
    return values.reshape(spins, nk, bands)


def _edges(ax, data, gap, zero, font):
    p = (data.path.x[gap.v[1]],data.energies[gap.v]-zero)
    q = (data.path.x[gap.c[1]],data.energies[gap.c]-zero)
    ax.annotate('', xy=q, xytext=p, annotation_clip=True,
                arrowprops=dict(arrowstyle='->', lw=1.3, shrinkA=4, shrinkB=4, color=INK))
    for (x,y),shape,text,offset in [(p,'o','VBM',-10),(q,'s','CBM',10)]:
        ax.scatter(x,y,s=40, marker=shape, c='white', edgecolors=INK, linewidths=1.5,
                   clip_on=True, zorder=6)
        on_right = x/data.path.x[-1] > .86
        ax.annotate(text, xy=(x,y), xytext=(-6 if on_right else 6, offset),
                    textcoords='offset points', fontsize=font-1, fontweight='bold',
                    color=INK, ha='right' if on_right else 'left', va='center', zorder=7,
                    bbox=dict(boxstyle='round,pad=.15',fc='white', ec='none',alpha=.91))
    for x in {p[0],q[0]}:
        ax.axvline(x,color='#647587',ls=':',lw=.85,zorder=1)


def _tick_labels(path):
    labels, stagger = [], False
    for j,text in enumerate(path.labels):
        near = j and path.ticks[j]-path.ticks[j-1] < .06*path.x[-1]
        stagger = near and not stagger
        labels.append(('\n' if stagger else '') + text)
    return labels


def draw_bands(figure, data, gap, style, weights=None, selection_note='', state=None, *, ax=None):
    from matplotlib import colormaps
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    from matplotlib.colors import to_rgba

    zero,title = reference(data,gap,style.zero)
    low, high = style.limits
    if not np.isfinite([low, high]).all() or low >= high:
        raise ValueError('Energy minimum must be lower than the maximum.')
    if ax is None:
        figure.clear()
        ax = figure.add_subplot()
    else:
        ax.clear()
    path, size = data.path, style.font
    pad = .009 * path.x[-1]
    ax.set_xlim(-pad,path.x[-1]+pad)
    ax.set_ylim(low,high)
    ax.set_xticks(path.ticks, _tick_labels(path))
    ax.set_xlabel('k path',fontsize=size+1)
    ax.set_ylabel(title, fontsize=size+1)
    ax.tick_params(labelsize=size)
    for spine in ax.spines.values():
        spine.set_color('#758392')
    ax.xaxis.grid(True,color='#D7DEE5',lw=.72)
    ax.set_axisbelow(True)
    if style.ef_line and data.fermi is not None:
        ax.axhline(data.fermi-zero, color='#596979', ls='--', lw=.9, zorder=2.8)
    channels = range(len(data.spins)) if style.spin is None else (style.spin,)
    displayed = displayed_energies(data, style.sigma)
    ax._lele_band_energies = displayed
    nb = data.energies.shape[2]
    palette = colormaps['tab20']
    for sp in channels:
        spin_color = SPIN_COLORS[sp]
        colors = np.array([palette((2*b+b//10)%20) if style.colored and len(channels)==1
                           else to_rgba(spin_color) for b in range(nb)])
        # A separate polyline for each run, including repeated points. Keep
        # the original x coordinates on the two sides of a discontinuity.
        e = (displayed[sp]-zero).T
        pts = np.stack([np.broadcast_to(path.x, e.shape), e], axis=-1)
        lines = pts.reshape(-1, path.per_segment,2)
        color = ('#B6C0C9' if weights is not None else
                 np.repeat(colors,len(path.names),axis=0))
        base = .66*style.width if weights is not None else style.width
        ax.add_collection(LineCollection(lines, colors=color, linewidths=base,
                                         linestyle='dashed' if sp and len(channels)>1 else 'solid',
                                         zorder=1.8))
        if weights is not None:
            starts = path.starts
            w = weights[sp].T
            width = .5 * (w[:,starts] + w[:,starts+1])
            # Avoid millions of invisible per-segment paths on large inputs.
            visible = ((np.minimum(e[:,starts],e[:,starts+1]) <= high)
                       & (np.maximum(e[:,starts],e[:,starts+1]) >= low))
            bands, step = np.nonzero((width > 0) & visible)
            k = starts[step]
            if len(k):
                strokes = np.stack((pts[bands,k],pts[bands,k+1]),axis=1)
                amount = width[bands,step]
                # Fade weak contributions into the unprojected background.
                rgba = colors[bands]
                rgba[:,:3] = .72 + (rgba[:,:3]-.72)*np.minimum(1,amount[:,None]*5)
                # Draw dominant contributions last, including at exact overlaps.
                order = np.argsort(amount,kind='stable')
                ax.add_collection(LineCollection(strokes[order],colors=rgba[order],
                                  linewidths=base+style.boost*amount[order],
                                  capstyle='round', zorder=2.4))
    captions = []
    if style.edges:
        captions.append(gap.label(path))
        if gap.v is not None:
            _edges(ax,data,gap,zero,size)
    if selection_note:
        captions.append(selection_note)
    if captions and style.legend:
        annotation = ax.text(.015, .985, '\n'.join(captions), transform=ax.transAxes,
                color=INK, fontsize=size-1, va='top', bbox=dict(fc='white', ec='none', alpha=.9))
        annotation.set_in_layout(False)
    if style.legend and len(data.spins)==2:
        handles = [Line2D([], [], lw=2, color=SPIN_COLORS[s] if len(channels)>1
                          or not style.colored else INK, label=data.spins[s]) for s in channels]
        ax.legend(handles=handles,ncols=len(handles),loc='upper right',fontsize=size).set_in_layout(False)
    if state is not None and state[0] in channels:
        spin, _, band = state
        selected = np.column_stack((path.x, displayed[spin,:,band]-zero))
        chosen = LineCollection(selected.reshape(-1, path.per_segment, 2), colors='#B37300',
                                linewidths=style.width + 1, zorder=3, gid='picked-band')
        ax.add_collection(chosen)
        ax.scatter(path.x[state[1]],displayed[state]-zero,marker='o',s=104,
                   edgecolors='#122F44',facecolors='#FFCF42',zorder=8,linewidths=1.65)
    return ax


def nearest_states(ax, data, zero, x, y, spin=None, radius=7.):
    """Pick actual line segments by screen distance and snap to a sampled endpoint."""
    energies = getattr(ax, '_lele_band_energies', data.energies)
    starts = data.path.starts
    xp = ax.transData.transform(np.column_stack((data.path.x,np.zeros(len(data.path.x)))))[:,0]
    ends = starts+1
    valid = ((np.minimum(xp[starts],xp[ends]) <= x+radius) &
             (np.maximum(xp[starts],xp[ends]) >= x-radius))
    hits = []
    for s in range(len(data.spins)) if spin is None else (spin,):
        for k in starts[valid]:
            e = energies[s,k:k+2,:]-zero
            yy = ax.transData.transform(np.column_stack([np.zeros(e.size),e.ravel()]))[:,1].reshape(e.shape)
            dx,dy = xp[k+1]-xp[k], yy[1]-yy[0]
            f = np.clip(((x-xp[k])*dx + (y-yy[0])*dy)/(dx*dx+dy*dy),0,1)
            d2 = (x-xp[k]-dx*f)**2 + (y-yy[0]-dy*f)**2
            for b in np.flatnonzero(d2 <= radius**2):
                point = int(k+(f[b] > .5))
                hits.append((d2[b], int(s), point, int(b)))
    # Keep alternatives at band crossings and on both sides of A|L, but
    # collapse duplicate hits on a common endpoint or adjacent line segment.
    closest, seen = [], set()
    for _,s,k,b in sorted(hits):
        branch = np.searchsorted(data.path.breaks,k,side='right')
        key = (s,b,branch)
        if key not in seen:
            seen.add(key)
            closest.append((s,k,b))
    return closest
