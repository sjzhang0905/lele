"""Variable-cell VTST paths built from synchronized, printed ionic steps."""
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from ase.geometry import cell_to_cellpar

from .core import Document
from .output_text import check_load_cancelled, load_progress
from .result_availability import is_vasp_output
from .ssneb_sources import image_number, output_origin
from .vasp_neb import ENERGIES, same_source_geometry


@dataclass
class SolidBand:
    anchor: Path
    images: int                      # VASP IMAGES counts moving images only
    histories: dict                  # image -> {printed ionic step: Frame}
    files: dict
    steps: tuple
    notices: list

    @property
    def numbers(self):
        return tuple(sorted(self.histories))

    @property
    def missing(self):
        return sorted(set(range(self.images+2)).difference(self.histories))

    def at(self, number, step):
        history = self.histories[number]
        return history[max(history)] if number in (0, self.images+1) else history[step]

    def path_data(self, step, energy='TOTEN'):
        if step not in self.steps:
            raise ValueError('No common printed ionic step with that number.')
        key, label = ENERGIES[energy]
        numbers = self.numbers
        frames = [self.at(n, step) for n in numbers]
        values = np.array([f.info.get(key, np.nan) for f in frames])
        relative = values-values[0]
        cells = np.array([cell_to_cellpar(f.cell) for f in frames])
        volumes = np.array([abs(np.linalg.det(f.cell)) for f in frames])
        force = np.array([f.info.get('ssneb_perp_force', np.nan) for f in frames])
        # Adjacent endpoints usually print no generalized distance. The moving
        # neighbor supplies that segment. Never bridge an absent image.
        distance = [0.]
        for a,b,left,right in zip(numbers,numbers[1:],frames,frames[1:]):
            prev = right.info.get('ssneb_distances_angle')
            nxt = left.info.get('ssneb_distances_angle')
            length = prev[0] if prev else nxt[1] if nxt else np.nan
            if b != a+1 or length < 0 or (prev and nxt and not np.isclose(prev[0],nxt[1],atol=2e-5)):
                length = np.nan
            distance.append(distance[-1]+length)
        barriers = None
        if not self.missing and np.isfinite(values).all():
            peak = float(values.max())
            barriers = peak-values[0], peak-values[-1]
        return dict(numbers=numbers, frames=frames, energy=values, relative=relative, label=label,
                    cell=cells, volume=volumes, force=force, distance=np.asarray(distance), barriers=barriers)

    def document(self, step=None):
        step = self.steps[-1] if step is None else step
        frames = []
        for number in self.numbers:
            frame = self.at(number, step).clone()
            source_step = frame.info.get('vasp_ionic_step')
            frame.info.update(source_kind='vasp_ssneb', source_format='VASP SSNEB path',
                              ssneb_image=number, ssneb_step=step, ssneb_source=self.files[number],
                              structure_label=f'Image {number} · SSNEB step {step}')
            if source_step is not None:
                frame.info['ssneb_source_step'] = source_step
            frames.append(frame)
        note = f'SSNEB step {step}. ' + ' '.join(self.notices)
        return Document(self.anchor, 'VASP SSNEB path', frames, note=note, source_preview=note, ssneb=self)


def build_ssneb_path(documents, *, use_path_numbers=True):
    """Build only from the checked documents' in-memory, printed OUTCAR frames."""
    documents = tuple(documents)
    if len(documents) < 2:
        raise ValueError('Select at least two loaded OUTCAR files for the SSNEB path.')
    histories, names, counts = {}, {}, set()
    notices = []
    template = None
    report = load_progress('Matching loaded SSNEB images', len(documents))
    origins = set()
    for order, document in enumerate(documents):
        check_load_cancelled()
        report(order)
        name = output_origin(document)
        if not is_vasp_output(document):
            raise ValueError(f'{name}: select a loaded VASP OUTCAR with structures.')
        if name in origins:
            raise ValueError(f'Each OUTCAR may occur only once in an SSNEB path: {name}')
        origins.add(name)
        number = image_number(name) if use_path_numbers else order
        if number is None:
            raise ValueError(f'{name}: no image number in the file or folder name. '
                             'Arrange the checked rows in path order and choose “Checked order, starting at 0”.')
        if number in histories:
            raise ValueError(f'Duplicate SSNEB image {number}: {names[number]} and {name}. '
                             'Check one file per image or assign image numbers by checked order.')
        results = document.calculation_results
        if len(getattr(results, 'jobs', ())) > 1:
            raise ValueError(f'{name}: select one uninterrupted run per image.')
        printed = {step.source_line: step.geometry for step in getattr(results, 'steps', ())
                   if step.geometry is not None}
        records = {}
        for frame in document.frames:
            check_load_cancelled()
            info = frame.info
            if 'vasp_ionic_step' not in info and ('vasp_free_energy_ev' in info or frame.energy_ev is not None):
                raise ValueError(f'{name}: missing printed ionic step. Reimport the original OUTCAR.')
            if not any(key in info for key, _ in ENERGIES.values()):
                continue
            original = printed.get(info.get('source_line'))
            invalid_energy = 'vasp_energy_sigma0_ev' in info and frame.energy_ev is None
            if (invalid_energy or (original is None and document.modified)
                    or (original is not None and not same_source_geometry(frame, original))):
                raise ValueError(f'{name}: the printed energy cannot be verified for this geometry. Reload the OUTCAR.')
            if (not all(frame.pbc) or not np.isfinite(frame.positions).all()
                    or not np.isfinite(frame.cell).all() or abs(np.linalg.det(frame.cell)) < 1.e-12):
                raise ValueError(f'{name}: a complete periodic cell is required.')
            if template is None:
                template = frame.symbols
            if template != frame.symbols:
                raise ValueError(f'{name}: atom count, element or atom order differs between images.')
            if info.get('vasp_images', 0) > 0:
                counts.add(int(info['vasp_images']))
            step = info['vasp_ionic_step']
            if records and step <= next(reversed(records)):
                raise ValueError(f'{name}: repeated or restarted ionic step {step}.')
            snapshot = frame.clone()
            snapshot.info = deepcopy(info)
            records[step] = snapshot
        if not records:
            raise ValueError(f'{name}: no complete ionic geometry with a printed energy.')
        histories[number] = records
        names[number] = name
    report(len(documents))
    if len(counts) != 1:
        raise ValueError('One consistent positive VASP IMAGES setting is needed to identify both endpoints.')
    count, = counts
    if any(n > count+1 for n in histories):
        raise ValueError('An image number exceeds IMAGES + 1.')
    moving = [h for n,h in histories.items() if 1 <= n <= count]
    if not moving or not all(any(f.info.get('vasp_lnebcell') or 'ssneb_distances_angle' in f.info
                                 for f in h.values()) for h in moving):
        raise ValueError('The interior OUTCAR files do not identify a variable-cell VTST band (LNEBCELL / NEBCELL).')
    common = set.intersection(*(set(h) for h in moving))
    if not common:
        raise ValueError('No shared, complete ionic step across the available moving images.')
    first = documents[0].path
    parent = first.parent.parent if first.name.upper() == 'OUTCAR' and first.parent.name.isdecimal() else first.parent
    band = SolidBand(parent/'SSNEB', count, histories, names, tuple(sorted(common)), notices)
    if band.missing:
        notices.append('Incomplete path. Missing '+', '.join(f'image {n}' for n in band.missing)+
                       f' (endpoints 0 and {count+1}). Full-path barriers unavailable.')
    if any(len(h) != len(common) for h in moving):
        notices.append('Only ionic steps common to all supplied moving images are shown.')
    if any(n in histories for n in (0,count+1)):
        notices.append('Each supplied endpoint uses its last complete geometry and energy at every band step.')
    return band

