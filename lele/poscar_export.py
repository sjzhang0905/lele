"""Build POSCAR species blocks and the matching coordinate order."""
from itertools import groupby


def grouped_poscar_frame(frame, *, merge_same_elements=True, grouping=None):
    """Group original rows as requested, then append runs of newly added atoms.

    Called after occupancy projection. The source IDs survive pastes, index
    edits, deletion and project reload. Earlier frames without IDs consist
    entirely of original atoms.
    """
    from .atom_indices import reorder_atoms, source_order

    original = []
    added = []
    identities = source_order(frame)
    if len(identities) != len(frame.symbols):
        raise ValueError('Atom identities do not match the coordinates for POSCAR export.')
    for index, identity in enumerate(identities):
        if isinstance(identity, str) and identity.startswith(('added:', 'replica:')):
            added.append(index)
        else:
            original.append(index)
    if grouping is None:
        grouping = 'all' if merge_same_elements else 'adjacent'
    elif grouping not in ('all', 'adjacent', 'input'):
        raise ValueError(f'Unknown POSCAR grouping: {grouping}')

    groups = []
    if grouping == 'input' and 'poscar_groups' in frame.info:
        from .poscar_labels import block_ids
        membership = block_ids(frame.info, frame.symbols)
        # Stable sorting preserves current row order within each input type.
        original.sort(key=membership.__getitem__)
        if 'poscar_block_ids' not in frame.info and not added:
            groups.extend(frame.info['poscar_groups'])
        else:
            for (_, symbol), run in groupby(original, key=lambda i: (membership[i], frame.symbols[i])):
                groups.append((symbol, sum(1 for _ in run)))
    else:
        if grouping == 'all':
            by_symbol = {}
            for index in original:
                by_symbol.setdefault(frame.symbols[index], []).append(index)
            original = [index for indices in by_symbol.values() for index in indices]
        groups.extend((symbol, sum(1 for _ in run))
                      for symbol, run in groupby(original, key=frame.symbols.__getitem__))

    # A newly placed site never joins the final original species block.
    groups.extend((symbol, sum(1 for _ in run))
                  for symbol, run in groupby(added, key=frame.symbols.__getitem__))
    order = original + added
    exported = frame.clone()
    exported.info.pop('poscar_groups', None)
    exported.info.pop('poscar_block_ids', None)
    if any(old != new for new, old in enumerate(order)):
        reorder_atoms(exported, order)
    exported.info['poscar_groups'] = groups
    return exported
