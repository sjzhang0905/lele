"""Display complete translated unit cells without changing the source structure."""
from dataclasses import dataclass
from itertools import product
import math
import numpy as np
from .core import Frame, unit_cell_edges
from .periodic_geometry import full_cell, lattice_coordinates, normalized_positions, periodic_basis, periodic_bonds
from .lattice_tiles import ordered_range

MAX_DISPLAY_ATOMS=50_000
MAX_CANDIDATE_TILES=4096
FACE_TOLERANCE=1.e-8

class BoundaryRangeError(ValueError):
    """A display range cannot be used with this frame."""


class BoundaryLimitError(BoundaryRangeError):
    """The requested periodic display exceeds the supported replica budget."""


@dataclass
class BoundaryView:
    frame: Frame
    source_indices: np.ndarray
    shifts: np.ndarray
    bonds: list
    cell_lines: list
    tiles: tuple

    def transformed(self, rotation, translation):
        """Apply one display rigid transform to atoms, cell and every edge."""
        display = self.frame.clone()
        display.positions = self.frame.positions @ rotation + translation
        display.cell = self.frame.cell @ rotation
        lines = [(p @ rotation + translation, q @ rotation + translation) for p, q in self.cell_lines]
        return BoundaryView(display, self.source_indices, self.shifts, self.bonds, lines, self.tiles)


def boundary_view(frame,bounds,cutoff=1.0,*,preserve_origin=False):
    """Display whole replicas or clip to fractional lattice bounds, including faces.

    Integer ranges repeat entire cells. The displayed frame retains the original
    cell vectors; it is not a larger computational supercell. Copies keep their
    source atom IDs for picking and appearance controls.
    preserve_origin retains raw source coordinates, zero-first tile ordering,
    and a saved shifted cell box; the default keeps the legacy wrapped API.
    """
    values=np.asarray(bounds,float)
    if values.shape!=(3,2) or not np.isfinite(values).all() or np.any(values[:,1]<=values[:,0]):
        raise BoundaryRangeError('Each maximum must be greater than its minimum.')
    limits=values.copy()
    cell=periodic_basis(frame)
    if cell is None:raise BoundaryRangeError('Boundary needs a valid periodic unit cell.')
    outline_axes = range(3)
    if not full_cell(cell):
        active = np.asarray(frame.pbc, dtype=bool)
        limits[~active] = (0, 1)
        outline_axes = np.flatnonzero(active)
    partial = bool(np.any(limits != np.rint(limits)))
    spans = [(math.floor(lo),math.ceil(hi)) for lo,hi in limits]
    count=math.prod(hi-lo for lo,hi in spans)
    if count>MAX_CANDIDATE_TILES:raise BoundaryLimitError('Boundary covers too many cells.')
    ranges=[ordered_range(lo,hi) if preserve_origin else range(lo,hi) for lo,hi in spans]
    n=len(frame.symbols)
    if not partial and count*n>MAX_DISPLAY_ATOMS:raise BoundaryLimitError('Boundary exceeds 50,000 display atoms.')
    tiles=tuple(product(*ranges))
    phonon=frame.info.get('_qe_phonon_preview')
    graph_frame=frame
    if phonon is not None:
        graph_frame=frame.clone();graph_frame.positions=np.asarray(phonon['reference_positions']).copy()
    base,floors=normalized_positions(graph_frame)
    origin = np.zeros(3)
    if preserve_origin:
        base = graph_frame.positions.copy()
        origin = np.asarray(frame.info.get('cell_origin_fractional',(0.,0.,0.)),dtype=float) @ cell
    # Full-cell copies keep their historical ordering. Only boundary atoms
    # receive additional images on the inclusive outer display faces.
    sources=[] if partial else list(np.tile(np.arange(n,dtype=int),count))
    shifts=[] if partial else [tile for tile in tiles for _ in range(n)]
    image_map={} if partial else {(i,tile):k*n+i for k,tile in enumerate(tiles) for i in range(n)}
    fractional = lattice_coordinates(base - origin, cell, frame.pbc)
    # Complete tiles are already present. Only atoms on a periodic face
    # require a Cartesian product of additional image choices.
    if partial:
        candidates = range(n)
    else:
        on_face = (np.abs(fractional) <= FACE_TOLERANCE) | (np.abs(fractional-1) <= FACE_TOLERANCE)
        candidates = np.flatnonzero((on_face & np.asarray(frame.pbc)).any(axis=1)).tolist()
    for i in candidates:
        choices=[]
        for axis,(lo,hi) in enumerate(limits):
            frac = fractional[i,axis]
            if partial and axis in outline_axes:
                lower = math.ceil(lo-frac-FACE_TOLERANCE)
                upper = math.floor(hi-frac+FACE_TOLERANCE)
                if not frame.pbc[axis]:
                    lower=max(lower,math.floor(lo));upper=min(upper,math.ceil(hi)-1)
                values=range(lower,upper+1)
            else:
                values=list(range(int(lo),int(hi)))
                if frame.pbc[axis]:
                    if abs(frac)<=FACE_TOLERANCE:values.append(int(hi))
                    elif abs(frac-1)<=FACE_TOLERANCE:values.insert(0,int(lo)-1)
            choices.append(values)
        for tile in product(*choices):
            if (i,tile) in image_map:continue
            if len(sources)>=MAX_DISPLAY_ATOMS:
                raise BoundaryLimitError('Boundary including face images exceeds 50,000 display atoms.')
            image_map[i,tile]=len(sources);sources.append(i);shifts.append(tile)
    sources=np.asarray(sources,dtype=int)
    shifts=np.asarray(shifts,dtype=int).reshape(-1,3)
    positions=base[sources]+shifts@cell
    if phonon is not None:
        from .qe_phonons import phonon_offsets
        state={**phonon,'real':np.asarray(phonon['real'])[sources],
               'imaginary':np.asarray(phonon['imaginary'])[sources]}
        positions+=phonon_offsets(state,shifts if preserve_origin else shifts-floors[sources])
    source_images={}
    for (source,tile),index in image_map.items():
        source_images.setdefault(source,[]).append((tile,index))
    periodic_edges=periodic_bonds(graph_frame,cutoff)
    edges=set()
    for a,b,shift in periodic_edges:
        if preserve_origin:shift=np.asarray(shift)+floors[a]-floors[b]
        sx, sy, sz = shift
        for (x, y, z), index in source_images.get(a, ()):
            other=image_map.get((b, (x+sx, y+sy, z+sz)))
            if other is not None:
                pair=tuple(sorted((index,other)))
                if pair[0]!=pair[1]:edges.add(pair)
    styles={i:frame.atom_appearance[source] for i,source in enumerate(sources) if source in frame.atom_appearance}
    # image_map is keyed by displayed tile. For legacy wrapped displays a
    # source outside the primary cell needs its original integer offset back.
    for (i, shift), style in frame.image_appearance.items():
        tile = shift if preserve_origin else tuple(np.asarray(shift) + floors[i])
        display_index = image_map.get((i, tile))
        if display_index is not None:
            styles[display_index] = style
    from .site_occupancy import subset_info
    display=Frame([frame.symbols[i] for i in sources],positions,
                  frame.cell.copy(),(False,False,False),info=subset_info(frame.info,sources),atom_appearance=styles)
    from .hydrogen_bonds import repeat_hydrogen_bonds
    repeat_hydrogen_bonds(frame, display, tiles, image_map=image_map,wrap=not preserve_origin)
    # Keep each edge one original cell-vector long. Deduplicate shared edges
    # in lattice coordinates, so skew cells retain all internal boundaries.
    grid_edges=set()
    for tile in tiles:
        for axis in outline_axes:
            other = [k for k in outline_axes if k != axis]
            for increments in product((0, 1), repeat=len(other)):
                p = [max(float(t),float(lo)) for t,(lo,hi) in zip(tile,limits)]
                for k, increment in zip(other, increments):
                    if increment:p[k]=min(tile[k]+1,limits[k,1])
                q=p.copy();q[axis]=min(tile[axis]+1,limits[axis,1])
                grid_edges.add((tuple(p),tuple(q)))
    lines=[(np.asarray(p)@cell+origin,np.asarray(q)@cell+origin) for p,q in sorted(grid_edges)]
    if len(tiles) == 1 and not partial:
        offset = np.asarray(tiles[0]) @ cell + origin
        lines = [(p + offset, q + offset) for p, q in unit_cell_edges(cell, frame.pbc)]
    return BoundaryView(display,sources,shifts.reshape(-1,3),sorted(edges),lines,tiles)
