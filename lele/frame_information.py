"""Build Results and footer text without a window, canvas or Qt dependency."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FrameInformation:
    text: str
    summary: str
    tooltip: str = ''
    contacts: int | None = None


def _results_only(doc, energy_index):
    from .result_availability import results_text
    text=results_text(doc)
    if doc.cell_reference:
        from .cell_reference import reference_labels
        text += '\n' + '\n'.join(reference_labels(doc.cell_reference))
    if energy_index is not None:
        from ase.units import Hartree
        from .energy_units import program_energy_unit
        step = doc.calculation_results.steps[energy_index]
        cycle = step.cycle if step.cycle is not None else energy_index+1
        if doc.calculation_results.program == 'VASP':
            from .vasp_results import energy_lines
            energy_text = '\n'.join(energy_lines(step.info))+'\n'
        elif program_energy_unit(doc.calculation_results.program) == 'eV':
            energy_text = f'Energy: {step.energy_ev:.9f} eV\n'
        else:
            energy_text = (f'Energy: {step.energy_ev/Hartree:.12f} Eh\n'
                           f'        {step.energy_ev:.9f} eV\n'
                           f'        {step.energy_ev*23.0605478306:.8f} kcal/mol\n')
        text = (f'Selected energy step: {cycle}\n'+energy_text+
                f'Source line: {step.source_line}\nNo structure for this energy record.\n\n' + text)
    return FrameInformation(text, 'No structure in this file')


def frame_information(doc, frame, frame_index=0, *, energy_index=None, vibration=None,
                      alignment=None, alignment_note='', contact_threshold=.6):
    if frame is None:
        return _results_only(doc, energy_index)
    footer = frame_summary(frame, contact_threshold=contact_threshold)
    text = frame_details(doc, frame, frame_index, vibration=vibration, alignment=alignment, alignment_note=alignment_note)
    return FrameInformation(text, footer.summary, footer.tooltip, footer.contacts)


def frame_details(doc, frame, frame_index=0, *, vibration=None, alignment=None, alignment_note=''):
    import numpy as np
    from .site_occupancy import composition, is_disordered
    from .deferred_analysis import pending
    lines = [f'File: {doc.path}', f'Reader: {doc.format_name}',
             ('View: frequency reference geometry' if vibration is not None
              else f'Frame: {frame_index + 1} of {len(doc.frames)}'),
             f'Atoms: {len(frame.symbols)}', f'Periodic flags: {frame.pbc}']
    if doc.cell_reference:
        from .cell_reference import reference_labels
        lines.extend(reference_labels(doc.cell_reference))
    if frame.info.get('source_kind') == 'cp2k_neb':
        info = frame.info
        lines.append(f'BAND step {info["cp2k_neb_step"]} · Replica {info["cp2k_neb_replica"]}')
        lines.append(f'Printed energy {info["cp2k_neb_energy_text"]} Ha · '
                     f'{Path(info["cp2k_neb_energy_source"]).name}, line {info["cp2k_neb_energy_line"]}')
    if pending(doc, 'nmr'):
        lines.append('NMR shielding · Open Analysis → Spectra → NMR spectrum / shielding table to read the data.')
    if pending(doc, 'multireference'):
        lines.append('Multireference results · Open ORCA multireference analysis in the files tree.')
    if doc.nmr_results:
        lines.append(f'NMR: {len(doc.nmr_results)} dataset(s) · Analysis → Spectra → NMR spectrum / shielding table')
    if is_disordered(frame):
        lines.append('Occupancy-weighted composition: '+composition(frame))
        lines.append('Fractional occupancies describe average sites; bonding uses the representative species, not a uniquely ordered microscopic configuration.')
    if frame.info.get('composition_edited'):
        lines.append('Elements / occupancies edited. Source calculation results refer to the original composition.')
    if frame.info.get('vacuum_adjustment'):
        data=frame.info['vacuum_adjustment'];lines.append(f'Last vacuum spacing: {data["gap"]:.6f} → {data["new_gap"]:.6f} Å (atomic-plane convention; Cartesian coordinates unchanged)')
    if doc.trajectory_link:
        if 'linked_step' in frame.info:
            step = frame.info.get('cp2k_reevaluation_output_step', frame.info['linked_step'])
            lines.append(f'Calculation step: {step}')
        if 'trajectory_frame' in frame.info:
            number = frame.info['trajectory_frame']
            step = frame.info.get('trajectory_step')
            counter = f' · i = {step}' if doc.format_name == 'CP2K output' and step is not None and step != number else ''
            lines.append(f'Position trajectory: {Path(doc.trajectory_link["path"]).name}, frame {number}{counter}')
        for key, label in (('time_fs', 'Time (fs)'), ('cp2k_md_temperature_K', 'Temperature (K)'),
                           ('cp2k_md_kinetic_hartree', 'Kinetic energy (Eh)'),
                           ('cp2k_md_conserved_hartree', 'Conserved quantity (Eh)'),
                           ('xtb_trajectory_gnorm', 'Trajectory gradient norm (Eh/bohr)')):
            if key in frame.info:
                lines.append(f'{label}: {frame.info[key]:.10g}')
    if frame.info.get('series_label'):lines.insert(2,'Result series: '+frame.info['series_label'])
    if frame.info.get('optimization_converged'):lines.append('Geometry optimization: converged')
    if doc.calculation_results is not None and doc.calculation_results.program == 'CP2K':
        from .cp2k_results import summary_lines
        job_index = frame.info.get('calculation_index', 0)
        if isinstance(job_index, int) and 0 <= job_index < len(doc.calculation_results.jobs):
            job = doc.calculation_results.jobs[job_index]
            lines.extend(['Source calculation (CP2K):',
                          'Task: ' + (' / '.join(sorted(job.tasks)) or 'Not printed'),
                          'Method: ' + (job.method or 'Not printed'),
                          'Basis: ' + (job.basis or 'Not printed'),
                          'Charge: ' + (str(job.charge) if job.charge is not None else 'Not printed'),
                          'Multiplicity: ' + (str(job.multiplicity) if job.multiplicity is not None else 'Not printed'),
                          'Termination: ' + (job.termination or 'Not printed')])
            lines.extend(summary_lines(doc.calculation_results, job.index))
            if job.scf_cycles is not None:
                lines.append(f'Last SCF cycles: {job.scf_cycles}')
    if doc.ssneb is not None and 'ssneb_image' in frame.info:
        lines.append(f'SSNEB image {frame.info["ssneb_image"]} · band step {frame.info["ssneb_step"]} · '
                     f'OUTCAR ionic step {frame.info.get("ssneb_source_step", "?")}')
        if 'vasp_free_energy_ev' in frame.info:
            lines.append(f'Free energy TOTEN: {frame.info["vasp_free_energy_ev"]:.9f} eV')
    if doc.multireference:
        lines.extend(f'{record.source.name} · {record.status}' for record in doc.multireference)
    if 'stage_index' in frame.info and doc.calculation_results is not None:
        stages=getattr(doc.calculation_results,'stages',[])
        stage_index=frame.info['stage_index']
        if isinstance(stage_index,int) and 0<=stage_index<len(stages):
            stage=stages[stage_index]
            lines.insert(2,'Stage: '+stage.name+' · '+stage.status)
    from .energy_units import display_energy
    energy,unit=display_energy(frame,doc.format_name)
    if energy is not None:
        if doc.calculation_results is not None and doc.calculation_results.program == 'VASP':
            lines.append(f'E0 (σ→0): {energy:.9f} {unit}')
        else:lines.append(f"Energy: {energy:.8f} {unit} ({frame.info.get('energy_source','reader result')})")
        if 'qe_total_energy_ry' in frame.info:lines.append(f'QE source total energy: {frame.info["qe_total_energy_ry"]:.10f} Ry')
    if frame.info.get('source_kind') in ('vasp_out', 'vasp_xdatcar'):
        if 'vasp_nelect' in frame.info:
            label = 'Printed electron count' if 'vasp_nelect_initial' in frame.info or frame.info.get('vasp_lcep') else 'Valence electrons (NELECT)'
            lines.append(f'{label}: {frame.info["vasp_nelect"]:.10g}')
        from .vasp_electrochemistry import frame_lines
        lines.extend(frame_lines(frame.info))
    supercell = frame.info.get('supercell')
    if supercell is not None:
        repeats = ' × '.join(str(n) for n in supercell['repeats'])
        lines.append(f'Supercell: {repeats} from {supercell["source_atoms"]} source atoms')
        lines.append(frame.info['energy_note'])
    cell_volume = abs(float(np.linalg.det(frame.cell)))
    if cell_volume > 1e-10:
        lines.append('Unit cell (Å):')
        lines.extend('  ' + '  '.join(f'{v:12.6f}' for v in a) for a in frame.cell)
        if frame.info.get('cell_from_reference') or frame.info.get('trajectory_cell'):
            from ase.geometry import cell_to_cellpar
            a, b, c, alpha, beta, gamma = cell_to_cellpar(frame.cell)
            lines.append(f'a, b, c (Å): {a:.6f}  {b:.6f}  {c:.6f}')
            lines.append(f'α, β, γ (°): {alpha:.5f}  {beta:.5f}  {gamma:.5f}')
        if any(frame.pbc):
            lines.append(f'Cell volume: {cell_volume:.6f} Å³')
    if doc.volume is not None:
        lines.append(f'Volumetric grid: {doc.volume.data.shape}')
    if doc.vibrations:
        lines.append(f'Frequency calculations: {len(doc.vibrations)}')
        for n, analysis in enumerate(doc.vibrations, 1):
            lines.append(f'  {n}: '+(analysis.purpose+' · ' if analysis.purpose else '')+f'{len(analysis.modes)} modes, '
                         f'{sum(m.imaginary for m in analysis.modes)} imaginary')
            if analysis.note:
                lines.append(analysis.note)
    if vibration is not None:
        _, analysis_index, mode_index = vibration
        mode = doc.vibrations[analysis_index].modes[mode_index]
        lines.append(f'\nSelected mode: {mode.number} · {mode.frequency_cm1:.4f} cm⁻¹'
                     + (' (imaginary)' if mode.imaginary else ''))
        for name, value, unit in [('IR intensity', mode.ir_intensity, mode.ir_intensity_unit),
                                  ('Raman activity', mode.raman_activity, 'Å⁴/amu'),
                                  ('Reduced mass', mode.reduced_mass, 'amu'),
                                  ('Force constant', mode.force_constant, 'mDyne/Å')]:
            if value is not None:
                lines.append(f'{name}: {value:.4f} {unit}')
        lines.append('Coordinates, measurements and structure exports use the frequency reference geometry. '
                     'Animation amplitude and speed are visual controls, not molecular dynamics.')
    plane = frame.info.get('plane_alignment')
    if plane is not None:
        lines.append('\nLast plane alignment: r_new = r_old @ R.T + translation')
        lines.extend('  ' + '  '.join(f'{v: .9f}' for v in row)
                     for row in plane['rotation'])
        lines.append('Translation (Å): ' + ', '.join(f'{v:.9f}' for v in plane['translation']))
    reorientation=frame.info.get('coordinate_reorientation')
    if reorientation is not None:
        lines.append('\nLast coordinate reorientation: r_new = (r_old + image_shift @ cell_old) @ Q + t')
        lines.append('Q (row vectors; cell_new = cell_old @ Q):')
        lines.extend('  '+' '.join(f'{v: .12f}' for v in row) for row in reorientation['row_rotation'])
        lines.append('Translation (Å): '+', '.join(f'{v:.12f}' for v in reorientation['translation']))
    if 'charge_assignment' in frame.info:
        from .atomic_charges import charge_description
        lines.append(charge_description(frame))
    if doc.note:
        lines.append('\nReader note: ' + doc.note)
    if alignment is not None:
        spec = alignment
        lines.append(f'\nDisplay alignment: reference frame {spec.reference_index+1}, {len(spec.indices)} fitting atoms. '
                     'Coordinates and structure exports retain the source frame.')
        if alignment_note:
            lines.append(alignment_note)
    if doc.modified:
        lines.append('\nThis document has unsaved edits.')
    lines.append('\nAvailable geometry and energies are read from the file; Gaussian/ORCA harmonic modes '
                 'include printed frequencies, intensities and Cartesian displacements. '
                 'Spectra are broadened simulations from printed data, not new electronic calculations.')
    return '\n'.join(lines)


def frame_summary(frame, *, contact_threshold=.6, include_contacts=True):
    from .site_occupancy import composition
    from .chemical_analysis import electron_parity
    from .periodic_geometry import short_contacts
    formula = composition(frame)
    if not any(frame.pbc):
        formula = 'Formula ' + formula
    parity = electron_parity(frame)
    summary = (
        f'Atoms {len(frame.symbols)}  |  '
        f'{formula}  |  '
        f'electrons {parity.split()[0].lower()}  |')
    tooltip = (
        f'Electron parity: {parity}\nComposition and counts refer to the active source geometry.')
    count = short_contacts(frame, contact_threshold)[0] if include_contacts else None
    return FrameInformation('', summary, tooltip, count)
