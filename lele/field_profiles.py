"""One-dimensional sections of the active scalar field in physical coordinates.

Grid sections average native samples. Arbitrary sections integrate the
interpolant over a single grid box. Both use the field's existing units.
This module has no GUI, plot or rendering dependencies.
"""
from dataclasses import dataclass
from itertools import product
import math
import numpy as np

from .output_text import check_load_cancelled, load_progress

MAX_LINE_SAMPLES = 100_001
MAX_PLANES = 1001
MAX_SUBDIVISIONS = 96
BLOCK_SAMPLES = 1_048_576


@dataclass(frozen=True)
class FieldProfile:
    distance: np.ndarray
    values: np.ndarray
    kind: str
    unit: str
    x_label: str
    title: str
    detail: str
    xyz: np.ndarray | None = None
    area: np.ndarray | None = None


def _basis(volume):
    basis = np.asarray(volume.voxel_vectors, dtype=float)
    if (not np.isfinite(volume.origin).all() or not np.isfinite(basis).all()
            or abs(np.linalg.det(basis)) < 1.e-15):
        raise ValueError('A finite, nonsingular field grid is required.')
    return basis


def _count(n, limit, name):
    if not isinstance(n, (int, np.integer)) or not 2 <= n <= limit:
        raise ValueError(f'{name} must be an integer from 2 to {limit}.')


def _vector(v):
    return '(' + ', '.join(f'{s:.6g}' if abs(s) > 1.e-14 else '0' for s in v) + ')'


def grid_families(volume, frame=None):
    """Use Cartesian or lattice names only when the source vectors agree."""
    basis = np.asarray(volume.voxel_vectors)
    norms = np.linalg.norm(basis, axis=1)
    aligned = np.abs(basis / np.maximum(norms[:, None], 1.e-15))
    letters = ''
    if np.allclose(aligned, np.eye(3), atol=1.e-7):
        letters = 'XYZ'
    elif frame is not None and np.allclose(np.array(volume.data.shape)[:, None]*basis, frame.cell):
        letters = 'abc'
    result = []
    for i in range(3):
        j, k = [d for d in range(3) if d != i]
        label = f'Grid {j+1}–{k+1} · step {i+1}'
        if letters:
            label += f' ({letters[j]}{letters[k]} / {letters[i]})'
        result.append(label)
    return result


def grid_average(volume, axis=2, *, along_vector=False):
    """Mean of every native plane. Do not pad or count periodic end planes twice."""
    basis = _basis(volume)
    if axis not in range(3):
        raise ValueError('Choose grid axis 1, 2 or 3.')
    other = tuple(i for i in range(3) if i != axis)
    normal = np.cross(*basis[list(other)])
    normal /= np.linalg.norm(normal)
    if normal @ basis[axis] < 0:
        normal *= -1
    step = float(np.linalg.norm(basis[axis]) if along_vector else normal @ basis[axis])
    data = volume.data
    count = data.shape[axis]
    _count(count, 1_000_000, 'Number of grid planes')
    sums = np.zeros(count, dtype=np.float64)
    # Read contiguous slabs, also for Fortran-ordered VASP grids. Float64
    # accumulators preserve small signed signals without casting the volume.
    slow = int(np.argmax(np.abs(data.strides)))
    slab = max(1, BLOCK_SAMPLES // (data.size // data.shape[slow]))
    report = load_progress('Averaging native field planes', data.shape[slow])
    for start in range(0, data.shape[slow], slab):
        check_load_cancelled()
        stop = min(start + slab, data.shape[slow])
        region = [slice(None)] * 3
        region[slow] = slice(start, stop)
        sums[region[axis]] += data[tuple(region)].sum(axis=other, dtype=np.float64)
        report(stop)
    if not np.isfinite(sums).all():
        raise ValueError('The grid contains non-finite values.')
    values = sums / (data.size // count)
    distance = np.arange(count, dtype=float) * step
    label = (f'Distance along grid vector {axis+1} (Å)' if along_vector
             else 'Perpendicular distance from first plane (Å)')
    title = f'Grid planes {other[0]+1}–{other[1]+1}'
    detail = (f'{data.size // count:,} native samples per plane. Normal {_vector(normal)}. '
              f'Grid origin {_vector(volume.origin)} Å. Step {step:.6g} Å.')
    if volume.periodic:
        detail += f' Period {count * step:.6g} Å. The first layer is counted once.'
    return FieldProfile(distance, values, 'plane_mean', volume.unit, label, title, detail)


def _triangle_centroids(n):
    """Local coordinates of the n² equal-area subtriangle centroids."""
    i, j = np.indices((n, n))
    points = np.column_stack((i.ravel(), j.ravel()))
    total = points.sum(axis=1)
    return np.concatenate(((points[total < n] + 1/3) / n,
                           (points[total < n-1] + 2/3) / n))


def parallel_average(volume, normal, center=None, *, planes=121, subdivisions=24):
    """Estimate section means in one grid box, moving along a Cartesian normal.

    The intersection of each plane with the box is a convex polygon.
    Triangulate it and integrate the trilinear field using centroid quadrature.
    The integration region follows the exact edges and varies with position.
    """
    from .crystal_planes import plane_polygon
    from .field_mapping import sample_field
    from .plane_field import plane_axes
    _count(planes, MAX_PLANES, 'Number of planes')
    _count(subdivisions, MAX_SUBDIVISIONS, 'Triangle subdivisions')
    _, _, normal = plane_axes(normal)
    basis = _basis(volume)
    span = np.array(volume.data.shape) - (0 if volume.periodic else 1)
    edges = span[:, None] * basis
    origin = volume.origin
    reference = origin if center is None else np.asarray(center, dtype=float)
    if reference.shape != (3,) or not np.isfinite(reference).all():
        raise ValueError('A finite plane center is required.')
    corners = np.array(list(product((0., 1.), repeat=3))) @ edges + origin
    offsets = (corners - reference) @ normal
    lo, hi = offsets.min(), offsets.max()
    # At the extreme offsets a section can shrink to a single edge or point.
    distance = lo + (np.arange(planes) + .5) * ((hi - lo) / planes)
    if center is not None and len(plane_polygon(edges, normal, reference, translation=origin)) >= 3:
        # Include the actual fit even when it falls between sampled planes.
        closest = int(np.argmin(abs(distance)))
        if abs(distance[closest]) < 1.e-8:
            distance[closest] = 0.
        else:
            distance = np.sort(np.append(distance, 0.))
            planes += 1
    uv = _triangle_centroids(subdivisions)
    values, areas = np.empty(planes), np.empty(planes)
    report = load_progress('Integrating parallel field sections', planes)
    for k, d in enumerate(distance):
        check_load_cancelled()
        polygon = plane_polygon(edges, normal, reference + d*normal, translation=origin)
        if len(polygon) < 3:
            raise ValueError('A section has no resolvable area inside the field box.')
        a = polygon[0]
        sides = np.stack((polygon[1:-1] - a, polygon[2:] - a), axis=1)
        weights = .5 * np.linalg.norm(np.cross(sides[:, 0], sides[:, 1]), axis=1)
        points = (uv @ sides + a).reshape(-1, 3)
        samples = sample_field(volume, points, progress_label=None)
        if not np.isfinite(samples).all() or not weights.sum() > 0:
            raise ValueError('Invalid geometry or non-finite values inside the field section.')
        areas[k] = weights.sum()
        values[k] = weights @ samples.reshape(len(weights), -1).mean(axis=1) / areas[k]
        report(k+1)
    x_label = ('Normal distance from grid origin (Å)' if center is None
               else 'Signed distance from fitted plane (Å)')
    detail = (f'Normal {_vector(normal)}. Zero at {_vector(reference)} Å. '
              f'Area-weighted estimate in one field box, evaluated at slab midpoints. '
              f'Trilinear field, {subdivisions**2} samples per triangle. '
              'Increase the subdivisions to check convergence.')
    if center is not None:
        if np.any(distance == 0):
            detail += f' Mean at the fitted plane {values[distance == 0][0]:.6g}.'
        else:
            detail += ' The fit itself has no section of nonzero area in this box.'
    return FieldProfile(distance, values, 'section_mean', volume.unit, x_label,
                        'Parallel sections', detail, area=areas)


def atom_line(volume, frame, first, last, *, samples=401, shortest=False):
    """Include both picked images and keep the source origin and voxel basis."""
    from .boundary_selection import AtomImage, image_label
    from .field_mapping import sample_field
    from .periodic_geometry import minimum_image, periodic_basis
    _basis(volume)
    _count(samples, MAX_LINE_SAMPLES, 'Line samples')
    for endpoint in (first, last):
        if (not 0 <= endpoint.index < len(frame.symbols)
                or any(s and not p for s, p in zip(endpoint.shift, frame.pbc))):
            raise ValueError('Invalid atom index or periodic image.')
    start = first.position(frame)
    end = last.position(frame)
    if shortest:
        if periodic_basis(frame) is None:
            raise ValueError('The structure has no valid periodic lattice.')
        _, shift = minimum_image(end - start, frame)
        last = AtomImage(last.index, tuple(int(s+t) for s, t in zip(last.shift, shift)))
        end = last.position(frame)
    length = float(np.linalg.norm(end - start))
    if not math.isfinite(length) or length < 1.e-10:
        raise ValueError('Choose two distinct atom positions.')
    points = np.linspace(start, end, samples)
    values = sample_field(volume, points, progress_label='Sampling the atom-to-atom line')
    finite = np.isfinite(values)
    if not finite.any():
        raise ValueError('The line has no finite samples inside this field.')
    values[~finite] = np.nan
    name1, name2 = image_label(frame, first), image_label(frame, last)
    detail = (f'{name1} {_vector(start)} Å to {name2} {_vector(end)} Å. '
              f'Length {length:.6g} Å. Trilinear interpolation including both endpoints.')
    if volume.periodic:
        detail += ' Samples wrap at the grid boundaries.'
    if not finite.all():
        detail += f' {samples-int(finite.sum())} uncovered or non-finite samples left blank.'
    return FieldProfile(np.linspace(0., length, samples), values, 'value', volume.unit,
                        f'Distance from {name1} (Å)', f'{name1} → {name2}', detail, xyz=points)


def export_profile_csv(profile, filename):
    """Write one row per sample with physical units, preserving gaps and precision."""
    import csv
    import os
    from pathlib import Path
    from tempfile import NamedTemporaryFile
    target = Path(filename)
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', newline='', encoding='utf-8-sig', dir=target.parent,
                                suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.writer(stream)
            extra = ['x_A', 'y_A', 'z_A'] if profile.xyz is not None else []
            if profile.area is not None:
                extra.append('area_A2')
            writer.writerow(['distance_A', profile.kind, 'unit', *extra])
            report = load_progress('Exporting field profile', len(profile.values))
            for i, (x, value) in enumerate(zip(profile.distance, profile.values)):
                if i % 1024 == 0:
                    check_load_cancelled()
                    report(i)
                row = [x, value if np.isfinite(value) else '', profile.unit or 'source-file units']
                if profile.xyz is not None:
                    row.extend(profile.xyz[i])
                if profile.area is not None:
                    row.append(profile.area[i])
                writer.writerow(row)
        check_load_cancelled()
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
