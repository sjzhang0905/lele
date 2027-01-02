"""Document-wide display edits with compact, coordinate-independent undo."""
from dataclasses import replace
from .edit_history import record_edit
from .atom_appearance import DEFAULT_APPEARANCE, appearance


def _targets(window):
    doc = window.doc
    result = [('frame', i, frame) for i, frame in enumerate(doc.frames)]
    result += [('reference', i, analysis.reference) for i, analysis in enumerate(doc.vibrations)
               ]
    result += [('preview', key, frame) for key, frame in window._vibration_references.items()
               if key[0] == window.current_doc]
    return result


def _snapshot(frame):
    return frame.atom_appearance.copy(), frame.image_appearance.copy()


def apply_appearance(window, indices, values, reset=False):
    """Canvas picks address (site, shift). Table selections address whole sites."""
    from .atom_indices import atom_mapping
    from .boundary_selection import appearance_images
    indices = set(indices)
    picks = appearance_images(window)
    local = picks and indices.issubset({p.index for p in picks})
    changes = []
    seen = set()
    for kind, key, frame in _targets(window):
        if id(frame) in seen:
            continue
        seen.add(id(frame))
        mapping = atom_mapping(window.frame, frame, allow_partial=True)
        if mapping is None:
            continue
        mapped = {i: int(mapping[i]) for i in indices
                  if 0 <= i < len(mapping) and mapping[i] is not None}
        base, images = _snapshot(frame)
        if local:
            if not any(frame.pbc):
                continue
            for pick in picks:
                if pick.index not in mapped:
                    continue
                i = mapped[pick.index]
                item = i, pick.shift
                inherited = appearance(frame, i)
                style = inherited if reset else replace(images.get(item, inherited), **values)
                if style == inherited:
                    images.pop(item, None)
                else:
                    images[item] = style
        else:
            sites = set(mapped.values())
            for i in sites:
                style = DEFAULT_APPEARANCE if reset else replace(appearance(frame, i), **values)
                if style == DEFAULT_APPEARANCE:
                    base.pop(i, None)
                else:
                    base[i] = style
            # Global changes replace just the edited fields in existing copies.
            for item, old in frame.image_appearance.items():
                if item[0] in sites:
                    style = DEFAULT_APPEARANCE if reset else replace(old, **values)
                    if style == base.get(item[0], DEFAULT_APPEARANCE):
                        images.pop(item)
                    else:
                        images[item] = style
        if base != frame.atom_appearance or images != frame.image_appearance:
            changes.append((kind, key, frame, base, images))
    if not changes:
        return False
    snapshot = [(kind, key, _snapshot(frame)) for kind, key, frame, _, _ in changes]
    record_edit(window, ('appearance', window.current_doc, window.frame_index, list(window.selection),
                         window._active_vibration, tuple(getattr(window, '_selected_atom_images', None) or ()), snapshot))
    for _, _, frame, base, images in changes:
        frame.atom_appearance, frame.image_appearance = base, images
    return True


def restore_appearance(window, document_index, snapshots):
    doc = window.documents[document_index]
    inverse = []
    for kind, key, styles in snapshots:
        if kind == 'frame':
            frame = doc.frames[key]
        elif kind == 'reference':
            frame = doc.vibrations[key].reference
        else:
            frame = window._vibration_references.get(key)
        if frame is not None:
            inverse.append((kind, key, _snapshot(frame)))
            frame.atom_appearance, frame.image_appearance = (d.copy() for d in styles)
    return inverse
