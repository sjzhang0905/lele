"""Editable snapshots and lazy animation frames of the visible NEB composite."""
from collections import defaultdict
from copy import deepcopy

import numpy as np

from .atom_appearance import appearance, atom_is_drawn
from .core import Document, Frame, unit_cell_edges, visible_bonds
from .site_occupancy import site_species


class CaterpillarDisplay:
    def __init__(self, dialog):
        display = dialog.drawing.boundary_display
        self.base = display.frame if display is not None else dialog.drawing.frame
        self.tracks = dialog.track_drawing.source_frame
        self.kept = [i for i in range(len(self.base.symbols)) if atom_is_drawn(self.base, i)]
        mapping = {i: new for new, i in enumerate(self.kept)}
        bonds = (display.bonds if display is not None
                 else visible_bonds(self.base, dialog.options.bond_cutoff))
        self.bonds = frozenset((mapping[i], mapping[j]) for i, j in bonds if i in mapping and j in mapping)
        from .hydrogen_bonds import hydrogen_bond_links
        self.hbonds = {}
        if self.base.hbond_added or dialog.options.hydrogen_bonds:
            for link in hydrogen_bond_links(self.base, dialog.options.hydrogen_bonds):
                if not all(atom in mapping for atom in link.atoms):
                    continue
                delta = link.end - link.start - (self.base.positions[link.second] - self.base.positions[link.first])
                shift = (0, 0, 0)
                if any(self.base.pbc):
                    from .periodic_geometry import lattice_coordinates
                    shift = tuple(np.rint(lattice_coordinates(delta, self.base.cell, self.base.pbc)).astype(int))
                self.hbonds[mapping[link.first], mapping[link.second]] = shift
        self.records = self.tracks.info['neb_caterpillar_atoms']
        self.by_image = defaultdict(list)
        for record in self.records:
            self.by_image[record['image']].append(record)
        self.source_pbc = tuple(bool(v) for v in dialog.drawing.frame.pbc)
        self.count = len(dialog.path.frames)
        self.connect = dialog.path_lines.isChecked()
        if display is not None:
            edges = display.cell_lines
        elif any(self.base.pbc):
            origin = (dialog.drawing.display_translation
                      + np.asarray(self.base.info.get('cell_origin_fractional', (0, 0, 0))) @ self.base.cell)
            edges = [(p + origin, q + origin) for p, q in unit_cell_edges(self.base.cell, self.base.pbc)]
        else:
            edges = []
        self.edges = [[np.asarray(p).tolist(), np.asarray(q).tolist()] for p, q in edges]
        name = (f'CP2K-step-{dialog.path.band_step}-caterpillar'
                if dialog.path.program == 'CP2K' else 'NEB-caterpillar')
        self.path = dialog.path.output_path.with_name(name)
        self.options = deepcopy(dialog.options)
        self.options.boundary_enabled = False
        self.options.hydrogen_bonds = False

    def frame(self, image=None):
        records = self.records if image is None else self.by_image[image]
        rows = [record['index'] for record in records]
        atoms = [(self.base, i) for i in self.kept] + [(self.tracks, i) for i in rows]
        styles = {n: appearance(source, i) for n, (source, i) in enumerate(atoms)
                  if i in source.atom_appearance}
        info = dict(source_kind='neb_caterpillar_display', neb_display_only=True,
                    neb_reference_image=self.tracks.info['neb_reference_image'], neb_display_pbc=self.source_pbc,
                    neb_path_sources=self.tracks.info['neb_path_sources'], neb_cell_lines=self.edges)
        if any('site_occupancies' in source.info for source in (self.base, self.tracks)):
            info['site_occupancies'] = [site_species(source, i) for source, i in atoms]
        info['neb_caterpillar_atoms'] = [dict(record, index=len(self.kept) + n)
                                          for n, record in enumerate(records)]
        if image is None and self.connect:
            previous = {}
            guides = []
            for record in info['neb_caterpillar_atoms']:
                old = previous.get(record['source_atom'])
                if old is not None:
                    guides.append([old, record['index']])
                previous[record['source_atom']] = record['index']
            info['neb_path_guides'] = guides
        return Frame([source.symbols[i] for source, i in atoms],
                     np.concatenate((self.base.positions[self.kept], self.tracks.positions[rows])),
                     self.base.cell.copy(), info=info, atom_appearance=styles,
                     bond_snapshot=self.bonds, periodic_bond_snapshot=(), hbond_added=self.hbonds)

    def __len__(self):
        return self.count

    def __getitem__(self, i):
        if not 0 <= i < self.count:
            raise IndexError(i)
        return self.frame(i)

    def document(self, animation=False):
        return Document(self.path, 'NEB caterpillar', self if animation else [self.frame()])


def draw_guides(draw, frame):
    """Frame-local indices keep the lines attached as the atoms are moved."""
    pairs = [(i, j) for i, j in frame.info.get('neb_path_guides', ())
             if i < len(frame.symbols) and j < len(frame.symbols)]
    if pairs:
        draw._tube_segments([(frame.positions[i], frame.positions[j], '#546577') for i, j in pairs],
                            .015, .65, endpoints=[(i, j, 0., 1.) for i, j in pairs]).PickableOff()
    edges = frame.info.get('neb_cell_lines', ())
    if edges and draw.options.unit_cell:
        def point(p):
            return np.asarray(p) @ draw.display_rotation + draw.display_translation
        draw._tube_segments([(point(p), point(q), '#7D8CA4') for p, q in edges], .025).PickableOff()
