"""Read-only NEB paths assembled from final, printed VASP output frames.

An image is a complete output document, not an ionic iteration within a file.
No energy convention is inferred or mixed. Atom identities follow the source
atom sequence; images must have the same sequence and fixed periodic cell.
"""
from pathlib import Path
import re

import numpy as np

# Keep the public VASP API while sharing path geometry and exports with CP2K.
from .neb_path import (NebPath as VaspNebPath, path_from_frames, caterpillar_frame,
                       parse_atom_indices, suggested_atom_indices, export_path_csv)
from .output_text import check_load_cancelled, load_progress


ENERGIES = {
    'E0': ('vasp_energy_sigma0_ev', 'E0 (σ→0)'),
    'TOTEN': ('vasp_free_energy_ev', 'Free energy TOTEN'),
}


def is_vasp_output(document):
    if not getattr(document, 'frames', None):
        return False
    results = getattr(document, 'calculation_results', None)
    # XDATCAR and scalar grids have structures but are not energy-bearing
    # output images. A result-only OSZICAR likewise cannot supply a geometry.
    kind = str(document.frames[-1].info.get('source_kind', ''))
    if kind:
        return kind == 'vasp_out'
    return getattr(results, 'program', '') == 'VASP'


def natural_path_key(document_or_path):
    value = str(getattr(document_or_path, 'path', document_or_path)).replace('\\', '/').casefold()
    return tuple((1, int(part)) if part.isdigit() else (0, part)
                 for part in re.split(r'(\d+)', value))


def _geometry_matches_source(document, frame, index):
    """Prevent retained raw metadata from reviving an edited geometry's energy."""
    results = getattr(document, 'calculation_results', None)
    if getattr(results, 'program', '') != 'VASP':
        return None
    source_line = frame.info.get('source_line')
    candidates = [s for s in getattr(results, 'steps', ())
                  if getattr(s, 'geometry', None) is not None
                  and (getattr(s, 'frame_index', None) == index
                       or (source_line is not None and getattr(s, 'source_line', None) == source_line))]
    if not candidates:
        return None
    for step in candidates:
        original = step.geometry
        if (original.symbols == frame.symbols and tuple(original.pbc) == tuple(frame.pbc)
                and np.allclose(original.cell, frame.cell, atol=2.e-5, rtol=0)
                and np.allclose(original.positions, frame.positions, atol=2.e-5, rtol=0)):
            return True
    return False


def build_neb_path(documents, energy='E0'):
    """Snapshot the supplied order, using each document's last ionic geometry.

    Distances accumulate the Cartesian 3N displacement norm (Å), with each
    atom's adjacent displacement reduced to its minimum periodic image. This
    assumes neighboring NEB images move each atom by the shortest image and
    cannot recover an intentionally longer jump from endpoint coordinates.
    """
    from copy import deepcopy
    if energy not in ENERGIES:
        raise ValueError('Choose E0 or TOTEN; energy conventions cannot be mixed.')
    documents = tuple(documents)
    if len(documents) < 2:
        raise ValueError('Select at least two VASP output files, including the path endpoints.')
    if len({id(d) for d in documents}) != len(documents):
        raise ValueError('Each loaded output file can occur only once in a NEB path.')
    key, label = ENERGIES[energy]
    frames, sources, values, frame_indices = [], [], [], []
    report = load_progress('Preparing VASP NEB images', len(documents))
    for image, document in enumerate(documents):
        check_load_cancelled();report(image)
        source = str(document.path)
        prefix = f'Image {image} ({Path(source).name})'
        if not is_vasp_output(document):
            raise ValueError(prefix + ': select a VASP output with atomic coordinates.')
        frame = document.frames[-1]
        if not frame.symbols:
            raise ValueError(prefix + ': the final frame has no atoms.')
        value = frame.info.get(key)
        if value is None or not np.isfinite(value):
            raise ValueError(prefix + f': the final geometry has no printed {label}. All images must use the same energy convention.')
        source_match = _geometry_matches_source(document, frame, len(document.frames) - 1)
        if source_match is False:
            raise ValueError(prefix + ': its final geometry has been edited. Reload the original output before building a NEB path.')
        # Saving/deleting a named fragment changes document metadata, not its
        # physical geometry. Permit it when the retained output record proves
        # the geometry is unchanged; reject an unprovable modified snapshot.
        if source_match is None and getattr(document, 'modified', False):
            raise ValueError(prefix + ': this modified output has no unchanged source geometry to verify. Reload the original output.')
        # E0 cleared by an edit stays invalid even if its printed metadata is
        # still present. With TOTEN-only outputs, an absent E0 is legitimate.
        stale_e0 = 'vasp_energy_sigma0_ev' in frame.info and frame.energy_ev is None
        if stale_e0:
            raise ValueError(prefix + ': the final-frame energy was invalidated by editing. Reload the original output.')
        frames.append(deepcopy(frame));sources.append(source)
        values.append(float(value));frame_indices.append(len(document.frames) - 1)
    report(len(documents))
    return path_from_frames(frames, sources, frame_indices, values, label, energy)
