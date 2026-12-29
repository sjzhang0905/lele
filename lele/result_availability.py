"""Independent geometry, energy and curve availability for loaded documents."""
from math import isfinite


def finite(value):
    return value is not None and isfinite(value)


def has_calculation_data(results):
    return bool(results is not None and (results.orbitals or
        (results.program == 'VASP' and results.steps) or
        (results.program == 'CP2K' and results.jobs) or
        any(finite(s.energy_ev) for s in results.steps) or
        any(finite(j.energy_ev) or j.frequency_count for j in results.jobs)))


def dimer_only(document):
    stages = getattr(getattr(document, 'calculation_results', None), 'stages', ())
    return bool(stages) and all(stage.kind == 'vtst_dimer' for stage in stages)


def has_curve_data(document):
    if document is None:return False
    from .deferred_analysis import pending
    if pending(document, 'forces'):
        return True
    if any(finite(f.energy_ev) for f in document.frames):return True
    results=document.calculation_results
    if results is None or results.program!='xTB':
        if any(finite(f.info.get('cartesian_'+key+'_ev_ang')) for f in document.frames for key in ('max_force','rms_force')):return True
    if results is None:return False
    if any(finite(s.energy_ev) for s in results.steps):return True
    if any(s.kind == 'vtst_dimer' for s in results.stages) and results.steps:return True
    if results.program=='xTB' and document.trajectory_link:
        return any(finite(s.optimizer_gradient_norm) or
                   (s.geometry is not None and finite(s.geometry.info.get('xtb_trajectory_gnorm')))
                   for s in results.steps)
    if results.program=='CP2K' and any(s.kind=='md' for s in results.stages):
        if any(any(key in s.info for key in ('cp2k_md_temperature_K','cp2k_md_conserved_hartree',
                                                'cp2k_md_kinetic_hartree')) for s in results.steps):
            return True
    return results.program!='xTB' and any(finite(pair[0]) for s in results.steps for pair in s.convergence.values())


def results_text(document):
    from ase.units import Hartree
    from .energy_units import program_energy_unit
    lines=[f'File: {document.path.name}',f'Reader: {document.format_name}',
           ('Structure: not present for the selected energy record.' if document.frames else
            'Structure: not present in this file.')]
    results=document.calculation_results
    if results is not None:
        count=sum(finite(s.energy_ev) for s in results.steps)
        if document.format_name == 'VTST dimer DIMCAR':
            rotations = sum(len(s.info['vtst_rotations']) for s in results.steps)
            summaries = sum('vtst_final_centre' in s.info for s in results.steps)
            lines.append(f'Translation steps: {len(results.steps)} · Rotation records: {rotations} · Final centre records: {summaries}')
        else:
            lines.append(f'Energy records: {count}')
        for job in results.jobs:
            lines.extend(['',f'Job {job.index+1}'+(' · '+job.method if job.method else '')])
            if finite(job.energy_ev):
                if program_energy_unit(results.program) == 'eV':
                    lines.append(f'{"E0 (σ→0)" if results.program=="VASP" else "Total energy"}: {job.energy_ev:.9f} eV')
                else:
                    lines.append(f'Total energy: {job.energy_ev/Hartree:.12f} Eh')
                    lines.append(f'              {job.energy_ev*23.0605478306:.8f} kcal/mol')
            lines.append('Run status: '+job.termination)
            if results.program == 'CP2K':
                if job.charge is not None:lines.append(f'Charge: {job.charge}')
                if job.multiplicity is not None:lines.append(f'Multiplicity: {job.multiplicity}')
                from .cp2k_results import summary_lines
                lines.extend(summary_lines(results,job.index))
                if job.scf_cycles is not None:lines.append(f'Last inner SCF cycles: {job.scf_cycles}')
        if results.program == 'VASP' and not count:
            lines.append('E0 (σ→0): not printed in the available ionic records.')
        for row in getattr(results, 'frequency_records', []):
            prefix=(f'q {row["q_index"]} {row["qpoint"]} · ' if 'qpoint' in row else '')
            lines.append(prefix+f'Mode {row["number"]}: {row["frequency_cm1"]:.6f} cm⁻¹'+
                         (' · imaginary' if row['frequency_cm1'] < 0 else ''))
        for stage in results.stages:lines.append(stage.name+': '+stage.status)
        if results.orbitals:lines.append(f'Orbital / gap results: {len(results.orbitals)}')
    from .deferred_analysis import pending
    for key, label in (('dipole', 'Dipoles'), ('transitions', 'Excited states'), ('soc', 'Spin–orbit coupling'),
                       ('orbitals', 'Orbital energies'), ('nmr', 'NMR shielding'),
                       ('vectors', 'Normal mode vectors'), ('multireference', 'Multireference results')):
        if pending(document, key):
            lines.append(label + ' · available on demand in Analysis')
    if document.electronic_spectra:
        lines.append(f'Electronic spectra: {len(document.electronic_spectra)} · printed transitions: '+
                     str(sum(len(s.transitions) for s in document.electronic_spectra)))
    for record in document.multireference:
        lines.append(f'{record.source.name} · {record.status}')
    if document.multireference:
        lines.append('Data → ORCA multireference analysis')
    if document.note:lines+=['',document.note]
    if document.nmr_results:
        lines.append(f'NMR: {len(document.nmr_results)} dataset(s) · Analysis → Spectra → NMR spectrum / shielding table')
        lines.extend(f'  {r.program}: {r.label} · {len(r.nuclei)} printed nuclei' for r in document.nmr_results)
    return '\n'.join(lines)


def can_simulate_stm(document):
    """Require PARCHG provenance recorded by the VASP reader.

    Inspecting a filename alone could accept a converted CUBE or a document
    renamed after loading another scalar field. Projects preserve format_name.
    """
    return bool(document is not None and document.frames and document.volumes
                and document.format_name == 'VASP PARCHG')


def association_role(document):
    if document.format_name == 'CP2K NEB path':
        return None
    results = document.calculation_results
    if results is not None and results.program in ('CP2K', 'xTB'):
        if document.format_name in ('CP2K output', 'xTB output'):
            if any(s.kind in ('optimization', 'md') for s in results.stages):
                return 'output'
        if document.format_name in ('CP2K XYZ trajectory', 'xTB optimization trajectory'):
            return 'trajectory'
    if document.frames and document.path.suffix.lower() in ('.xyz', '.extxyz'):
        return 'trajectory'
    return None


def accepts_cell_reference(document):
    role = association_role(document)
    return (role == 'output' and document.format_name == 'CP2K output'
            or role == 'trajectory' and document.format_name != 'xTB optimization trajectory')


def is_vasp_output(document):
    if not getattr(document, 'frames', None):
        return False
    results = getattr(document, 'calculation_results', None)
    # XDATCAR and scalar grids have structures but are not energy-bearing
    # output images. A result-only OSZICAR likewise cannot supply a geometry.
    kind = str(document.frames[-1].info.get('source_kind', ''))
    if kind:
        return kind == 'vasp_out'
    return getattr(results, 'program', '') == 'VASP'
