"""Fixed-cell NEB geometry, sampled energies and migration display shared by readers."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

from .core import Frame
from .output_text import check_load_cancelled, load_progress
from .periodic_geometry import valid_periodic_cell


@dataclass(frozen=True)
class NebPath:
    frames: tuple
    sources: tuple
    frame_indices: tuple
    energies: np.ndarray
    relative_energies: np.ndarray
    distances: np.ndarray
    positions: np.ndarray
    energy_label: str
    energy_kind: str
    program: str = 'VASP'
    band_step: int | None = None
    anchor: str = ''

    @property
    def image_base(self):
        return 1 if self.program == 'CP2K' else 0

    @property
    def image_name(self):
        return 'Replica' if self.program == 'CP2K' else 'Image'

    @property
    def output_path(self):
        return Path(self.anchor or self.sources[0])

    def owns_selection(self, document):
        if document is None or not document.frames:
            return False
        same_source = str(document.path) in self.sources or str(document.path) == self.anchor
        return same_source and document.frames[0].symbols == self.frames[0].symbols

    @property
    def forward_barrier(self):
        """Highest sampled image minus the first image, in eV."""
        return float(self.energies.max() - self.energies[0])

    @property
    def reverse_barrier(self):
        """Highest sampled image minus the last image, in eV."""
        return float(self.energies.max() - self.energies[-1])


def path_from_frames(frames, sources, frame_indices, values, label, energy, *,
                     program='VASP', band_step=None, anchor=''):
    """Build a minimum-image 3N path from already snapshotted, matched images."""
    if not len(frames) == len(sources) == len(frame_indices) == len(values) or len(frames) < 2:
        raise ValueError('Each NEB image needs a matching geometry and energy.')
    if not np.isfinite(values).all():
        raise ValueError('NEB energies must be finite.')
    for image, frame in enumerate(frames):
        number = f'Replica {image + 1}' if program == 'CP2K' else f'Image {image}'
        prefix = f'{number} ({Path(sources[image]).name})'
        if image:
            first = frames[0]
            if first.symbols != frame.symbols:
                raise ValueError(prefix + ': atom count, elements or atom order differs from the first image.')
            if tuple(first.pbc) != tuple(frame.pbc):
                raise ValueError(prefix + ': periodic boundary conditions differ from the first image.')
            if not np.allclose(first.cell, frame.cell, atol=2.e-5, rtol=0):
                raise ValueError(prefix + ': cell vectors differ. This viewer requires a fixed-cell NEB path.')
        if not np.isfinite(frame.positions).all() or not np.isfinite(frame.cell).all():
            raise ValueError(prefix + ': non-finite coordinates or cell vectors.')
        if any(frame.pbc) and not valid_periodic_cell(frame.cell, frame.pbc):
            raise ValueError(prefix + ': the periodic cell is singular.')
    raw = np.asarray([frame.positions for frame in frames])
    positions = raw.copy()
    distances = np.zeros(len(frames), dtype=float)
    for image in range(1, len(frames)):
        check_load_cancelled()
        delta = raw[image] - raw[image-1]
        if any(frames[0].pbc):
            from ase.geometry import find_mic
            # Three-dimensional cells use vectorized MIC, which also handles reduced
            # and non-reduced skew cells (fractional rounding does not).
            if all(frames[0].pbc):
                delta, _ = find_mic(delta, frames[0].cell, pbc=frames[0].pbc)
            else:
                from .periodic_geometry import minimum_image
                delta = np.asarray([minimum_image(d, frames[0])[0] for d in delta])
        positions[image] = positions[image-1] + delta
        distances[image] = distances[image-1] + np.linalg.norm(delta)
    energies = np.asarray(values, dtype=float)
    relative = energies - energies[0]
    for array in (energies, relative, distances, positions):
        array.setflags(write=False)
    return NebPath(tuple(frames), tuple(sources), tuple(frame_indices), energies,
                       relative, distances, positions, label, energy, program, band_step, anchor)


def parse_atom_indices(text, natoms, *, base=1):
    """Parse explicit-base atoms/ranges, preserving order and removing duplicates."""
    if base not in (0, 1):
        raise ValueError("Atom numbering base must be 0 or 1.")
    text = str(text).strip().replace('，', ',').replace('；', ';')
    if not text:
        raise ValueError('Enter migrating atom numbers, such as 1, 2, 5-8.')
    text = re.sub(r'\s*-\s*', '-', text)
    indices = []
    for token in re.split(r'[,;\s]+', text):
        if not token:
            continue
        match = re.fullmatch(r'(\d+)(?:-(\d+))?', token)
        if match is None:
            raise ValueError('Use atom numbers and ascending ranges, such as 1, 2, 5-8.')
        first = int(match[1]);last = int(match[2] or first)
        if not base <= first <= last < natoms + base:
            raise ValueError(f'Atom numbers must be between {base} and {natoms + base - 1}; ranges must ascend.')
        indices.extend(range(first - base, last - base + 1))
    if not indices:
        raise ValueError('Select at least one migrating atom.')
    return tuple(dict.fromkeys(indices))


def suggested_atom_indices(path):
    """The single atom with the largest summed adjacent path displacement."""
    movement = np.linalg.norm(np.diff(path.positions, axis=0), axis=2).sum(axis=0)
    return (int(np.argmax(movement)),)


def caterpillar_frame(path, indices, reference=0, *, bond_cutoff=1.):
    """Reference substrate once, plus each chosen atom at every path image.

    Moving-atom copies have no bonds. Only bonds internal to the unchanged
    reference substrate survive, preventing bonds between different images.
    The output is a display composite, not a physical calculation structure.
    Disable Boundary replication when displaying this frame.
    """
    from copy import deepcopy
    from .core import freeze_bonds
    from .site_occupancy import subset_info
    if not isinstance(reference, (int, np.integer)) or not 0 <= reference < len(path.frames):
        raise ValueError('Reference image is outside the NEB path.')
    indices = tuple(dict.fromkeys(indices))
    natoms = len(path.frames[0].symbols)
    if not indices or any(not isinstance(i, (int, np.integer)) or not 0 <= i < natoms for i in indices):
        raise ValueError('Choose valid migrating atom indices.')
    selected = set(indices)
    keep = [i for i in range(natoms) if i not in selected]
    source = deepcopy(path.frames[reference]);freeze_bonds(source, bond_cutoff)
    source_indices = keep + list(indices) * len(path.frames)
    shift = source.positions - path.positions[reference]
    track_positions = (path.positions[:, indices, :] + shift[list(indices)][None, :, :]).reshape(-1, 3)
    positions = np.concatenate((source.positions[keep], track_positions))
    mapping = {old: new for new, old in enumerate(keep)}
    bonds = frozenset((mapping[i], mapping[j]) for i, j in source.bond_snapshot
                      if i in mapping and j in mapping and (i, j) not in source.bond_removed)
    periodic = tuple((mapping[i], mapping[j], shift) for i, j, shift in (source.periodic_bond_snapshot or ())
                     if i in mapping and j in mapping and (i, j) not in source.bond_removed)
    records = [{'index': len(keep) + image * len(indices) + n,
                'source_atom': int(atom), 'image': image}
               for image in range(len(path.frames)) for n, atom in enumerate(indices)]
    # Keep only per-site physical display metadata; copied energies, input
    # provenance, fragments and constraints do not describe this composite.
    info = subset_info({key: source.info[key] for key in ('site_occupancies', 'cif_row_order')
                        if key in source.info}, source_indices)
    info.update(source_kind='neb_caterpillar_display', neb_caterpillar_atoms=records,
                neb_reference_image=int(reference), neb_source_indices=list(map(int, source_indices)),
                neb_path_sources=list(path.sources), neb_display_only=True)
    styles = {new: source.atom_appearance[old] for new, old in enumerate(source_indices)
              if old in source.atom_appearance}
    return Frame([source.symbols[i] for i in source_indices], positions, source.cell.copy(),
                 tuple(source.pbc), info=info, bond_snapshot=bonds,
                 periodic_bond_snapshot=periodic, atom_appearance=styles)


def export_path_csv(path, filename):
    """Atomically export the exact sampled energies and their source provenance."""
    import csv
    import os
    import tempfile
    destination = Path(filename);temporary = None
    try:
        report = load_progress(f'Exporting {path.program} NEB path', len(path.frames))
        cp2k = path.program == 'CP2K'
        with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8-sig',
                                         dir=destination.parent, prefix='.'+destination.name+'.',
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name);writer = csv.writer(stream)
            extra = ['band_step', 'energy_Ha', 'energy_source', 'energy_line'] if cp2k else []
            writer.writerow([path.image_name.lower(), 'path_distance_A', 'energy_eV', 'relative_energy_eV',
                             'energy_convention', 'source', 'source_frame_1based', 'source_line'] + extra)
            for i, frame in enumerate(path.frames):
                check_load_cancelled();report(i)
                extra = ([path.band_step, frame.info['cp2k_neb_energy_text'],
                          frame.info['cp2k_neb_energy_source'], frame.info['cp2k_neb_energy_line']]
                         if cp2k else [])
                writer.writerow([i + path.image_base, float(path.distances[i]), float(path.energies[i]),
                                 float(path.relative_energies[i]), path.energy_label, path.sources[i],
                                 path.frame_indices[i] + 1, frame.info.get('source_line', '')] + extra)
            stream.flush();os.fsync(stream.fileno())
        check_load_cancelled();os.replace(temporary, destination);temporary = None
    finally:
        if temporary is not None:
            try:temporary.unlink()
            except FileNotFoundError:pass
