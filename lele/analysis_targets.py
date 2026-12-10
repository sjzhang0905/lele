"""Resolve targets in scientific results without depending on the desktop."""


def scan_sequence(results, index):
    for run in getattr(results, 'scans', ()):
        point = next((p for p in run.points if p.frame_index == index), None)
        if point is not None:
            indices = [p.frame_index for p in run.points if p.frame_index is not None
                       and p.converged == point.converged]
            title = 'converged endpoints' if point.converged else 'incomplete points'
            return indices, f'Scan {run.index + 1} · {title}'
    return None


def reference_mapping(reference, live, *, periodic=False, tolerance=1.e-8):
    """Map original atom numbers only while the corresponding geometry matches."""
    import numpy as np
    from .atom_indices import atom_mapping
    if live is None or reference.positions.shape != live.positions.shape:
        return None
    mapping = atom_mapping(reference, live)
    if mapping is None:
        return None
    if periodic and (tuple(reference.pbc) != tuple(live.pbc) or
                     not np.allclose(reference.cell, live.cell, rtol=0, atol=tolerance)):
        return None
    if not np.allclose(reference.positions, live.positions[list(mapping)], rtol=0, atol=tolerance):
        return None
    return mapping
