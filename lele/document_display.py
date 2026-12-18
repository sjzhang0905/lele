"""Per-document display defaults and connectivity changes, independent of the GUI."""
from dataclasses import dataclass, field
from itertools import chain


@dataclass
class DocumentView:
    document: object
    options: object
    custom_style: dict
    preset: str
    camera: object = None
    frame_index: int = 0
    field_orbital: tuple | None = None
    selection: tuple = ()
    selected_annotation: int | None = None
    controls: dict = field(default_factory=dict)
    location: object = None
    cohp: object = None  # Session-local curves, excluded from projects and edit snapshots.
    bands: object = None
    dos: object = None
    bond_order_tables: dict = field(default_factory=dict)
    state_source: object = None  # weak reference, saved as a project-local document index
    saved_state: bool = False
    update_view_depth: bool = False


def chemcraft_cutoff(frame):
    return .83 if frame is not None and any(frame.pbc) else .93


def new_document_view(document, surface_layers=None, *, defaults=None):
    from .render_options import RenderOptions
    from .style_presets import DEFAULT_PRESET, snapshot
    from .overall_settings import apply_defaults, saved_esp
    from .style_presets import CUSTOM_KEY
    frame = document.frames[0] if document.frames else None
    options = RenderOptions(bond_cutoff=chemcraft_cutoff(frame))
    defaults = defaults or {}
    apply_defaults(options, frame, defaults)
    if document.cell_reference:
        options.boundary_preserve_origin = False
    if (document.format_name in ('XCrySDen XSF', 'VASP CHGCAR', 'VASP CHG')
            and document.volume is not None):
        from .field_mapping import suggested_isovalue
        from .render_options import MIN_ISOVALUE
        data = document.volume.data
        low, high = float(data.min()), float(data.max())
        level = options.volume_iso
        if low < high and not (low < level < high or low < -level < high):
            options.volume_iso = max(MIN_ISOVALUE, abs(suggested_isovalue([low, high], level)))
    state = DocumentView(document, options, snapshot(options), CUSTOM_KEY if defaults.get('style') else DEFAULT_PRESET)
    from .element_rules import install_rules
    for frame in chain(document.frames, (a.reference for a in document.vibrations)):
        frame.info.setdefault('bond_model', options.bond_model)
        if 'element_pair_rules' not in frame.info:
            install_rules(frame, options.element_pair_rules, options.pair_rules_only)
    if surface_layers is not None:
        options.show_volume = True
        options.volume_signs = "Both"
        options.volume_surfaces = [dict(layer) for layer in surface_layers]
        opacity = saved_esp(defaults, 'opacity')
        if opacity is not None:
            from .field_mapping import esp_surface
            for layer in options.volume_surfaces:
                if esp_surface(document, layer) is not None:
                    layer['opacity'] = opacity
        options.lattice_planes = []
    return state


def change_bond_search(options, option, value, frames, report=None):
    """Update document connectivity and invalidate its derived graphs on an explicit edit."""
    old = getattr(options, option)
    if option == 'bond_model':
        options.bond_model = value
        options.bond_cutoff = chemcraft_cutoff(next(iter(frames), None)) if value == 'Chemcraft pair ranges' else 1.18
    elif option == 'bond_cutoff':
        options.bond_cutoff = value
    else:
        raise ValueError(f'Unknown bond search option: {option}')
    if option == 'bond_cutoff' and value == old:
        return False
    for index, frame in enumerate(frames):
        frame.info['bond_model'] = options.bond_model
        frame.bond_snapshot = frame.periodic_bond_snapshot = None
        if report is not None and index % 256 == 0:
            report(index, len(frames))
    return True
