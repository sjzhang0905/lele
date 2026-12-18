"""Undoable Cartesian edits for sites in the current frame."""
DISPLACEMENT = .05  # Å per mobile selected atom


def displaced_positions(frame, indices, rng=None, *, distance=DISPLACEMENT):
    import numpy as np
    from .atom_constraints import constraint_rows
    if not np.isfinite(distance) or distance < 0:
        raise ValueError('Displacement must be a finite, non-negative length in Å.')
    rng = np.random.default_rng() if rng is None else rng
    positions = frame.positions.copy()
    rows = constraint_rows(frame.info)
    if rows is not None and len(rows) != len(positions):
        raise ValueError('Fixed-axis records do not match the atom count.')
    direct = frame.info.get('fixed_axes_basis',
             'direct' if 'vasp_fixed_axes' in frame.info else 'cartesian') == 'direct'
    directions = frame.cell if direct else np.eye(3)
    groups = {}
    for i in dict.fromkeys(indices):
        free = tuple(j for j in range(3) if rows is None or not rows[i][j])
        if free:
            groups.setdefault(free, []).append(i)
    for free, sites in groups.items():
        if len(free)==3:
            basis = np.eye(3)
        else:
            vectors = directions[list(free)]
            if np.linalg.matrix_rank(vectors) != len(free):
                raise ValueError('The free coordinate axes do not span independent directions.')
            basis, _ = np.linalg.qr(vectors.T)
        samples = rng.normal(size=(len(sites), len(free)))
        directions_cart = samples @ basis.T
        lengths = np.linalg.norm(directions_cart, axis=1)
        directions_cart[lengths==0] = basis[:,0]
        lengths[lengths==0] = 1.
        positions[sites] += distance * directions_cart / lengths[:,None]
    return positions


def apply(window, *, swap=None, distance=DISPLACEMENT):
    import numpy as np
    if not window._geometry_edit_allowed() or window.frame is None or not window.selection:
        return False
    frame = window.frame
    if swap is not None:
        a, b = swap
        if a == b or set(swap) != set(window.selection):
            return False
        positions = frame.positions.copy()
        positions[[a,b]] = frame.positions[[b,a]]
        message = f'Swapped positions of #{a+1} and #{b+1}.'
    else:
        try:
            positions = displaced_positions(frame, window.selection, distance=distance)
        except ValueError as exc:
            window.statusBar().showMessage(str(exc), 7000)
            return False
        count = np.count_nonzero(np.any(positions != frame.positions, axis=1))
        message = f'Random displacement · {count} atom(s) moved by {distance:g} Å.'
    if np.array_equal(positions, frame.positions):
        window.statusBar().showMessage('No movable coordinates in this selection.', 5000)
        return False
    window._pause_selection_playback()
    window._record_undo()
    frame.positions[:] = positions
    if swap is not None:
        # Ordinary edits can freeze the topology. A site exchange changes
        # neighbours and image offsets, including any incident manual bonds.
        frame.bond_snapshot = frame.periodic_bond_snapshot = None
        for overrides in (frame.bond_added, frame.bond_removed, frame.hbond_removed):
            overrides.difference_update([p for p in overrides if a in p or b in p])
        frame.hbond_added = {p: shift for p, shift in frame.hbond_added.items()
                             if a not in p and b not in p}
    window.doc.modified = True
    window._refresh_after_geometry_edit()
    window.statusBar().showMessage(message + ' Ctrl+Z to undo.', 6000)
    return True
