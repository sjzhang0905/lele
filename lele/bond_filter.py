"""Reject nearly collinear long automatic edges shielded by two shorter bonds."""
import numpy as np


def default_pair_mask(symbols, limits, first, second, vectors):
    """Evaluate ordinary pair radii in bulk, retaining scalar rounding at cutoffs."""
    species = {symbol: i for i, symbol in enumerate(set(symbols))}
    codes = np.asarray([species[s] for s in symbols], dtype=np.intp)
    radii = np.empty((len(species), len(species)))
    for (a, b), radius in limits.items():
        i, j = species[a], species[b]
        radii[i, j] = radii[j, i] = radius
    upper = radii[codes[first], codes[second]]
    distances = np.linalg.norm(vectors, axis=1)
    # BLAS dot and a row reduction can disagree by a few ulps. Preserve
    # both the exclusive 0.2 Å bound and inclusive pair-dependent upper bound.
    close = (np.abs(distances - .2) < 1.e-12) | (np.abs(distances - upper) < 1.e-12 * np.maximum(1., upper))
    for index in np.flatnonzero(close):
        distances[index] = np.linalg.norm(vectors[index])
    return (distances > .2) & (distances <= upper)


def _similar_lengths(positions, edges, lattice):
    """Prove that no directed first leg can pass the 0.85 length test."""
    first, second, shifts = zip(*edges)
    p = positions[np.asarray(first)]
    q = positions[np.asarray(second)]
    offsets = np.asarray(shifts) @ lattice
    forward = np.linalg.norm((q + offsets) - p, axis=1)
    backward = np.linalg.norm((p - offsets) - q, axis=1)
    # Allow ample slack for the different reduction order of batched norms.
    return np.minimum(forward.min(), backward.min()) > .851 * forward.max()


def prune_occluded(positions, edges, cell=None):
    positions = np.asarray(positions, dtype=float)
    zero = (0, 0, 0)
    lattice = np.zeros((3, 3)) if cell is None else np.asarray(cell)
    if (isinstance(edges, (list, set)) and 128 <= len(edges) <= 150000
            and _similar_lengths(positions, edges, lattice)):
        return sorted(edges)
    images = {}

    def image(site, shift):
        if shift == zero:
            return positions[site]
        key = (site, shift)
        if key not in images:
            images[key] = positions[site] + np.asarray(shift) @ lattice
        return images[key]

    # Adjacent triangles share edges. Store directed lengths once, retaining
    # the original Cartesian image for strict comparisons at the thresholds.
    neighbors = {}
    directed = {}
    candidates = []
    for a, b, shift in edges:
        shift = tuple(shift)
        reverse = tuple(-v for v in shift)
        q = image(b, shift)
        back = image(a, reverse)
        length = float(np.linalg.norm(q - positions[a]))
        reverse_length = length if shift == zero else float(np.linalg.norm(back - positions[b]))
        neighbors.setdefault(a, []).append((b, shift, q, length))
        neighbors.setdefault(b, []).append((a, reverse, back, reverse_length))
        directed[a, b, shift] = length
        directed[b, a, reverse] = reverse_length
        candidates.append((a, b, shift, q, length))

    result = []
    for a, b, shift, q, length in candidates:
        limit = .85 * length
        sx, sy, sz = shift
        for k, tile, middle, left in neighbors[a]:
            if not .2 < left < limit:
                continue
            remaining = (sx-tile[0], sy-tile[1], sz-tile[2])
            right = directed.get((k, b, remaining))
            if right is None:
                continue
            if tile != zero:
                # Subtract the actual images to keep the historical rounding
                # in skew cells and for coordinates far from the origin.
                right = float(np.linalg.norm(q - middle))
            if .2 < right < limit and left + right < 1.08 * length:
                break
        else:
            result.append((a, b, shift))
    return sorted(result)
