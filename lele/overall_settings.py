"""Portable display values used as defaults when a new document is opened."""
from copy import deepcopy
import json
import math
from types import SimpleNamespace

from .lighting import light_settings

from .render_options import MIN_ISOVALUE, RenderOptions
from .style_presets import snapshot, validate_preset


NUMBERS = {
    'volume_iso': (MIN_ISOVALUE, 1e12), 'volume_negative_iso': (MIN_ISOVALUE, 1e12),
    'volume_opacity': (0, 1), 'volume_negative_opacity': (0, 1),
    'volume_line_width': (.1, 100), 'axes_length': (.01, 10000),
    'label_font_size': (1, 250), 'field_legend_font_size': (1, 250),
    'field_legend_x': (0, 1), 'field_legend_y': (0, 1),
}
CHOICES = {'volume_signs': ('Positive', 'Negative', 'Both', 'None'),
           'volume_representation': ('Surface', 'Wireframe', 'Points'),
           'axes_basis': ('Auto', 'XYZ', 'abc'), 'axes_position': ('Corner', 'Origin', 'Off')}
FLAGS = ('bond_lengths', 'volume_independent_opacity', 'volume_independent_negative', 'volume_smooth_normals',
         'labels', 'label_bold', 'label_font', 'hydrogen_bonds', 'unit_cell', 'show_volume')
COLORS = ('volume_positive_color', 'volume_negative_color', 'label_color')


def valid_number(value, limits):
    return type(value) in (int, float) and math.isfinite(value) and limits[0] <= value <= limits[1]


def geometry_kind(frame):
    return 'periodic' if frame is not None and any(frame.pbc) else 'isolated'


def read_defaults(path):
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
        if isinstance(value, dict) and value.get('version') == 1:
            return value
    except (ValueError, OSError):
        pass
    return {}


def capture(options, frame, previous, document=None):
    result = deepcopy(previous)
    result.update(version=1, style=snapshot(options))
    result['lighting'] = dict(zip(('light_enabled', 'light_intensities', 'light_positions'), light_settings(options)))
    result['view'] = {name: getattr(options, name) for name in (*NUMBERS, *CHOICES, *FLAGS, *COLORS)}
    if frame is not None:
        result[geometry_kind(frame)] = {'cutoff': options.bond_cutoff, 'model': options.bond_model}
    if options.volume_surfaces:
        from .field_mapping import esp_surface
        for layer in options.volume_surfaces:
            density = esp_surface(document, layer)
            if density is not None:
                result['esp'] = {k: layer[k] for k in ('value', 'opacity') if k in layer}
                result['esp']['density_unit'] = density.unit
                break
    return result


def apply_defaults(options, frame, settings):
    import re
    view = settings.get('view', {})
    factory = RenderOptions()
    if 'style' in settings:
        try:
            for key, value in validate_preset(settings['style']).items():
                setattr(options, key, deepcopy(value))
        except (TypeError, ValueError):
            pass
    if isinstance(view, dict):
        for key, value in view.items():
            valid = (key in NUMBERS and valid_number(value, NUMBERS[key])
                     or key in CHOICES and value in CHOICES[key]
                     or key in FLAGS and type(value) is type(getattr(factory, key))
                     or key in COLORS and isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value))
            if valid:
                setattr(options, key, value)
    lights = settings.get('lighting')
    if isinstance(lights, dict):
        try:
            rig = light_settings(SimpleNamespace(**lights))
        except (TypeError, ValueError):
            pass
        else:
            options.light_enabled, options.light_intensities, options.light_positions = rig
    bond = settings.get(geometry_kind(frame), {})
    if isinstance(bond, dict) and valid_number(bond.get('cutoff'), (.1, 5.)) and bond.get('model') in (
            'Chemcraft pair ranges', 'Covalent radii'):
        options.bond_cutoff, options.bond_model = bond['cutoff'], bond['model']


def saved_esp(settings, key, unit=None):
    values = settings.get('esp', {})
    value = values.get(key) if isinstance(values, dict) else None
    limits = (0, 1) if key == 'opacity' else (MIN_ISOVALUE, 1e12)
    if not valid_number(value, limits):
        return None
    stored_unit = values.get('density_unit')
    if key == 'value' and unit and stored_unit and stored_unit != unit:
        from .field_arithmetic import unit_spec
        try:
            old, scale, _ = unit_spec(stored_unit)
            new, destination, _ = unit_spec(unit)
        except ValueError:
            return None
        return value * scale / destination if old == new == 'density' else None
    return value


def location(window):
    return window._style_storage_path().with_name('overall_settings.json')


def save(window, *, reset=False):
    from PySide6.QtCore import QIODevice, QLockFile, QSaveFile
    from .dialog_policy import QMessageBox
    path = location(window)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(path) + '.lock')
        if not lock.tryLock(1000):
            raise OSError('Another window is updating display defaults.')
        try:
            if reset:
                path.unlink(missing_ok=True)
            else:
                settings = capture(window.render_options, window.frame, read_defaults(path), window.doc)
                data = json.dumps(settings, ensure_ascii=False, indent=2, allow_nan=False).encode('utf-8')
                output = QSaveFile(str(path))
                if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
                    raise OSError(output.errorString())
        finally:
            lock.unlock()
    except (ValueError, OSError) as error:
        QMessageBox.warning(window, 'Overall settings', str(error))
        return False
    msg = 'Factory defaults restored' if reset else 'Display defaults saved'
    window.statusBar().showMessage(msg + ' for newly opened structures.', 6500)
    return True
