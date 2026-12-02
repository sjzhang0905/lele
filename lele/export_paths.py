"""Consistent filename suffixes and POSCAR prefixes for structure exports."""
from pathlib import Path


def structure_export_path(path, target):
    path = Path(path)
    if target in ('poscar-direct', 'poscar-cartesian'):
        name = path.name
        return path.with_name('POSCAR' + (name[6:] if name.upper().startswith('POSCAR') else name))
    suffix = {'gjf': '.gjf', 'xyz': '.xyz', 'cif': '.cif'}.get(target)
    if suffix is not None and path.suffix.lower() != suffix:
        return Path(str(path) + suffix)
    return path


_IMAGE_TYPES = {'.png', '.svg', '.pdf', '.gif', '.jpg', '.jpeg', '.tif', '.tiff'}


def image_export_path(filename, selected_filter, *, offered_filters=None, default=None):
    """Resolve image suffixes against the chooser's formats before checking for an overwrite."""
    import re
    path = Path(filename)
    def extensions(filters):
        return [ext.lower() for ext in re.findall(r'\*(\.[\w]+)', filters)]
    selected = extensions(selected_filter)
    if not selected or not all(ext in _IMAGE_TYPES for ext in selected):
        if default is None:
            return path
        selected = [default]
    allowed = extensions(offered_filters) if offered_filters else selected
    for first, second in (('.jpg', '.jpeg'), ('.tif', '.tiff')):
        if first in allowed or second in allowed:
            allowed = [*allowed, first, second]
    if path.suffix.lower() in allowed:
        return path
    return path.with_name(path.name.rstrip('.') + selected[0])
