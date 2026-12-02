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


def new_document_view(document, surface_layers=None):
    from .render_options import RenderOptions
    from .style_presets import DEFAULT_PRESET, snapshot
    options = RenderOptions()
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
    state = DocumentView(document, options, snapshot(options), DEFAULT_PRESET)
    from .element_rules import install_rules
    for frame in chain(document.frames, (a.reference for a in document.vibrations)):
        frame.info.setdefault('bond_model', options.bond_model)
        if 'element_pair_rules' not in frame.info:
            install_rules(frame, options.element_pair_rules, options.pair_rules_only)
    if surface_layers is not None:
        options.show_volume = True
        options.volume_signs = "Both"
        options.volume_surfaces = surface_layers
        options.lattice_planes = []
    return state


def change_bond_search(options, option, value, frames, report=None):
    """Update document connectivity and invalidate its derived graphs on an explicit edit."""
    from .render_options import RenderOptions
    old = getattr(options, option)
    if option == 'bond_model':
        options.bond_model = value
        options.bond_cutoff = RenderOptions().bond_cutoff if value == 'Chemcraft pair ranges' else 1.18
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
