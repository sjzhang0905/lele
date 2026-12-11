"""Printed CP-VASP and VASPsol records belonging to one ionic geometry."""
import re

from .calculation_results import NUMBER

FLAGS = ('LCEP', 'LSOL', 'LSOLOFF')
PARAMETERS = ('TARGETMU', 'NESCHEME', 'NEADJUST', 'FERMICONVERGE', 'EB_K', 'LAMBDA_D_K', 'TAU')
_FLAG = re.compile(r'\b(' + '|'.join(FLAGS) + r')\s*=\s*\.?(TRUE|FALSE|T|F)\b', re.I)
_PARAMETERS = re.compile(r'\b(' + '|'.join(PARAMETERS) + r')\s*=\s*(' + NUMBER + ')', re.I)
_RECORD = re.compile(r'^\s*(number of electron\s+|Solvation\s+Ediel_sol\s*=\s*|E-fermi\s*:\s*|Fermi energy:\s*)(' + NUMBER + ')', re.I)
MD = re.compile(r'^\s*(kinetic energy EKIN|total energy\s+ETOTAL)\s*=\s*(' + NUMBER + ')', re.I)
TEMP = re.compile(r'temperature\s+(' + NUMBER + r')\s*K', re.I)


def add_settings(line, tags):
    for key, value in _FLAG.findall(line):
        tags[key.upper()] = value.upper().startswith('T')
    for key, value in _PARAMETERS.findall(line):
        tags[key.upper()] = float(value.upper().replace('D', 'E'))


def settings(tags):
    if not (tags.get('LSOL') or tags.get('LCEP')):
        return {}
    return {'vasp_' + key.lower(): tags[key] for key in (*FLAGS, *PARAMETERS) if key in tags}


def electronic_record(line, info):
    match = _RECORD.match(line)
    if not match:
        return
    name = match[1].strip().lower()
    value = float(match[2].upper().replace('D', 'E'))
    if name.startswith('number'):
        info['vasp_nelect'] = value
    elif name.startswith('solvation'):
        info['vasp_ediel_sol_ev'] = value
    elif name.startswith('e-fermi'):
        info.setdefault('vasp_fermi_records_ev', []).append(value)
    else:
        records = info.get('vasp_fermi_records_ev')
        # The same E-fermi is printed again per spin with extra digits.
        if records and abs(value - records[-1]) <= .000051:
            records[-1] = value


def frame_lines(info):
    if not (info.get('vasp_lcep') or info.get('vasp_lsol')):
        return []
    models = []
    if info.get('vasp_lsol'):
        models.append('VASPsol')
    if info.get('vasp_lcep'):
        scheme = info.get('vasp_nescheme')
        models.append('constant potential' + (f' (NESCHEME={scheme:g})' if scheme is not None else ''))
    lines = ['Calculation: ' + ' · '.join(models)]
    if 'vasp_nelect_initial' in info:
        lines.append(f'Input NELECT: {info["vasp_nelect_initial"]:.9g}')
    if 'vasp_targetmu' in info:
        lines.append(f'Target chemical potential (TARGETMU): {info["vasp_targetmu"]:.9g} eV')
    if records := info.get('vasp_fermi_records_ev'):
        lines.append('Printed E-fermi (in order, eV): ' + ', '.join(f'{v:.7g}' for v in records))
    for key, label in (('vasp_ediel_sol_ev', 'Last printed Ediel_sol (eV)'),
                       ('vasp_md_temperature_k', 'Ionic temperature (K)'),
                       ('vasp_md_kinetic_ev', 'Ionic kinetic energy (eV)'),
                       ('vasp_md_total_ev', 'Thermostat-system ETOTAL (eV)')):
        if key in info:
            lines.append(f'{label}: {info[key]:.9g}')
    return lines
