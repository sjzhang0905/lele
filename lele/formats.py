#!/usr/bin/env python3
"""Integration with the user's ChemStructConverter 1.1.0 structure readers.

Native readers retain calculation records and trajectories independently.
Additional ASE-supported multi-image formats use unrestricted iteration;
unsupported legacy formats may still provide only their final geometry.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np

from .core import Document, Frame, Volume
from .poscar_labels import read_poscar_groups
from .result_availability import has_calculation_data
from . import legacy_converter as legacy

# iread(index=':') supports these formats reliably enough for a first pass.
# The original converter only reads the last configuration.
TRAJECTORY_KINDS = {
    'xyz', 'vasp_out', 'gaussian_out', 'orca_out', 'nwchem_out',
    'qe_out', 'ase_generic',
}
MAX_FRAMES = None  # No application frame-count limit.
from .grid_memory import AUTO
MAX_VOLUME_POINTS = AUTO
BOHR_ANG = 0.529177210903


def _with_output_vibrations(document, kind, *, features=None):
    if features is not None and 'vibrations' not in features:
        return document
    if kind == 'gaussian_out':
        from .gaussian_vibrations import read_gaussian_vibrations
        document.vibrations, note = read_gaussian_vibrations(document.path, index_only=features is not None)
        document.note = ' '.join(filter(None, (document.note, note)))
    elif kind == 'orca_out':
        from .orca_results import read_orca_results
        from .orca_vibrations import read_orca_vibrations
        if document.calculation_results is None:
            document.calculation_results = read_orca_results(document.path)
        document.vibrations, note = read_orca_vibrations(document.path, document.calculation_results, index_only=features is not None)
        document.note = ' '.join(filter(None, (document.note, note)))
    return document


def _frame_from_ase(atoms):
    energy = None
    # The SinglePointCalculator attached by ASE is the only supported energy
    # source here; we intentionally do not trigger a new quantum calculation.
    calc = getattr(atoms, 'calc', None)
    if calc is not None and 'energy' in getattr(calc, 'results', {}):
        try:
            energy = float(calc.results['energy'])
        except (TypeError, ValueError):
            pass
    info = {str(k): str(v)[:180] for k, v in atoms.info.items()
            if isinstance(v, (str, int, float, bool))}
    from .site_occupancy import from_ase
    info.update(from_ase(atoms))
    from .vasp_constraints import read_fixed_axes
    flags=read_fixed_axes(atoms)
    if flags is not None:info['vasp_fixed_axes']=flags
    from .atom_constraints import from_ase_constraints
    info.update(from_ase_constraints(atoms))
    if calc is not None and 'forces' in getattr(calc, 'results', {}):
        forces=np.asarray(calc.results['forces'],float)
        if forces.size and np.isfinite(forces).all():
            info['cartesian_max_force_ev_ang']=float(np.abs(forces).max())
            info['cartesian_rms_force_ev_ang']=float(np.sqrt(np.mean(forces**2)))
    return Frame(symbols=atoms.get_chemical_symbols(),
                 positions=atoms.get_positions().copy(),
                 cell=atoms.cell.array.copy(),
                 pbc=tuple(bool(x) for x in atoms.pbc),
                 energy_ev=energy, info=info)


def _with_poscar_groups(frame: Frame, path: Path) -> Frame:
    groups = read_poscar_groups(path, frame.symbols)
    if groups is not None:
        frame.info['poscar_groups'] = groups
    from .output_text import open_output_text
    with open_output_text(path) as stream:
        header = [next(stream, '') for _ in range(6)]
        factors = header[1].split('!', 1)[0].split()
        frame.info['poscar_scale'] = float(factors[0]) if len(factors) == 1 else None
        if not header[-1].split('!', 1)[0].split()[0].isdigit():
            next(stream, '')  # VASP 5/6 species counts
        if next(stream, '').lstrip().lower().startswith('s'):
            next(stream, '')  # Direct / Cartesian
            flags = [next(stream, '').upper().split()[3:6] for _ in frame.symbols]
            if all(len(row) == 3 and all(flag in ('T', 'F') for flag in row) for row in flags):
                rows = [[flag == 'F' for flag in row] for row in flags]
                frame.info.update(vasp_fixed_axes=rows, fixed_axes=rows, fixed_axes_basis='direct',
                                  fixed_axes_source='VASP Selective Dynamics (F=fixed)')
    return frame


def _cube_grid(path: Path) -> Volume:
    """Use the same normalized CUBE geometry and units as the atom reader."""
    from .cube_input import read_cube_file
    result=read_cube_file(path,max_points=MAX_VOLUME_POINTS)
    return Volume(result['data'],result['origin'],result['spacing'],
                  periodic=result.get('periodic',False))


def _read_source(filename, max_frames):
    path = Path(filename).expanduser().resolve()
    if path.suffix.lower() == '.gbw':
        raise ValueError('GBW is no longer supported. Open an ORCA output, Molden file or CUBE instead.')
    if path.suffix.lower() == '.xsf':
        from .xsf_input import read_xsf_document
        return read_xsf_document(path, max_points=MAX_VOLUME_POINTS, max_frames=max_frames), 'ase_generic'
    from .vasp_volume_detection import is_vasp_volume, named_vasp_volume_kind
    # A complete geometry with an empty tail cannot also contain a grid.
    # All ambiguous headers, names, velocities and trailing grids still use
    # the full detector, even when the user renamed a CHGCAR to POSCAR.
    if ((path.name.upper() in ('POSCAR', 'CONTCAR') or path.suffix.lower() in ('.vasp', '.poscar'))
            and not named_vasp_volume_kind(path)):
        from .poscar_input import simple_poscar
        try:
            frame = simple_poscar(path)
        except (ValueError, OverflowError):
            frame = None
        if frame is not None:
            detection = legacy.detect_format(path, check_volume=False)
            if detection.kind == 'vasp_in':
                return Document(path, detection.label, [frame]), detection.kind
    if is_vasp_volume(path):
        from .volumetric_input import read_vasp_volume_document
        document = read_vasp_volume_document(path, max_points=MAX_VOLUME_POINTS)
        if named_vasp_volume_kind(path) is None:
            document.note += (' VASP grid identified from file contents; interpreted as CHGCAR charge data. '
                              'For potential or ELF grids retain LOCPOT or ELFCAR in the filename to select their native units.')
        return document, 'vasp_volume'
    if path.suffix.lower() in ('.cube', '.cub'):
        from .volumetric_input import read_cube_document
        return read_cube_document(path, max_points=MAX_VOLUME_POINTS), 'ase_generic'
    if path.name.endswith('.finalensemble.xyz'):
        from .orca_goat import read_goat_ensembles
        ensembles=read_goat_ensembles(path)
        frames=[]
        for ei,e in enumerate(ensembles):
            for c in e.conformers:
                if c.reference is not None:
                    c.reference.info.update(goat_ensemble=ei,goat_conformer=c.number,series_key=f'goat:{ei}',series_label=f'GOAT ensemble {ei+1}')
                    frames.append(c.reference)
        if not frames:raise ValueError('No complete conformer coordinates in ensemble XYZ')
        return Document(path,'ORCA GOAT ensemble',frames), 'orca_out'
    if path.name.endswith(('.NEB.log','.interp','.interp.final','_MEP_trj.xyz','_MEP_ALL_trj.xyz')):
        from .orca_neb import companion_prefix,read_xyz_records
        prefix=companion_prefix(path,[])
        xyz=Path(str(prefix)+'_MEP_trj.xyz')
        if not xyz.exists():xyz=Path(str(prefix)+'_MEP_ALL_trj.xyz')
        records=read_xyz_records(xyz) if xyz.exists() else []
        if not records:raise ValueError('Open the main NEB output, or place the MEP XYZ beside this NEB results file.')
        if path.name.endswith('_MEP_ALL_trj.xyz') and not Path(str(prefix)+'.NEB.log').exists() and not Path(str(prefix)+'.interp').exists() and not Path(str(prefix)+'_MEP_trj.xyz').exists():
            return Document(path,'XYZ NEB records (image count unavailable)',records,note='Place the main output/NEB.log beside this file to identify images and iterations.'), 'xyz'
        return Document(path,'ORCA NEB results',[records[0]]), 'orca_out'
    detection = legacy.detect_format(path, check_volume=False)
    return _read_detected(path, detection, max_frames), detection.kind


def _read_detected(path, detection, max_frames):
    from .deferred_analysis import view_import, register
    preview = view_import.get()
    kind = detection.kind
    note = ''
    volume = None

    if kind in ('gaussian_in', 'orca_in'):
        from .cartesian_input import simple_molecule
        frame = simple_molecule(path, kind)
        if frame is not None:
            doc = Document(path, detection.label, [frame])
            doc._constraints_loaded = True
            return doc
    if kind == 'orca_in':
        from .orca_multireference_files import read_multireference_input
        parsed = read_multireference_input(path)
        if parsed is not None:
            return parsed
    if kind == 'vasp_in':
        from .poscar_input import simple_poscar
        frame = simple_poscar(path)
        if frame is not None:
            return Document(path, detection.label, [frame])

    if kind == 'gaussian_fchk':
        from .fchk_input import read_fchk
        return read_fchk(path)
    if kind in ('molden', 'molden_vib'):
        from .molden_input import read_molden
        return read_molden(path, index_only=preview)

    if kind == 'vasp_volume':
        from .volumetric_input import read_vasp_volume_document
        return read_vasp_volume_document(path, max_points=MAX_VOLUME_POINTS)

    if kind == 'vasp_wavecar':
        from .binary_wavefunctions import read_wavecar
        return read_wavecar(path)

    if kind in ('qe_in','qe_out'):
        from .qe_results import read_qe_input,read_qe_output
        results=read_qe_input(path) if kind=='qe_in' else read_qe_output(path)
        return Document(path,detection.label,results.frames(max_frames),calculation_results=results,note=results.note)
    if kind in ('qe_phonon','qe_modes'):
        from .qe_phonons import read_qe_phonons
        if kind=='qe_modes' and path.suffix.lower()=='.eig':
            raise ValueError('Open normalized QE .modes displacements; .eig mass-weighted eigenvectors are a different representation.')
        return read_qe_phonons(path, stdout=kind=='qe_phonon', index_only=preview)

    if kind in ('cp2k_in','cp2k_out','cp2k_xyz'):
        from .cp2k_results import read_cp2k_output,read_cp2k_xyz
        from .cp2k_input import read_cp2k_input
        if kind=='cp2k_in':results,frames=read_cp2k_input(path)
        elif kind=='cp2k_xyz':
            from .trajectory_storage import trajectory_store
            with trajectory_store(path) as store:
                results=read_cp2k_xyz(path,max_frames, store=store)
                store.finish()
                frames=results.frames(max_frames, store=store)
        else:
            tables = set() if view_import.get() else None
            results = read_cp2k_output(path, deferred=tables)
            frames = results.frames(max_frames)
            if tables and not frames:
                # A property-only file has no structural view to open first.
                results = read_cp2k_output(path)
                tables.clear()
        if max_frames is not None and len(frames)>max_frames:raise ValueError(f'Trajectory exceeds {max_frames} frames')
        doc = Document(path,detection.label,frames,note=results.note,calculation_results=results,
                       electronic_spectra=results.spectra,dipoles=results.dipoles)
        if kind == 'cp2k_out' and tables:
            register(doc, kind, tables)
        return doc

    if kind == 'vtst_dimcar':
        from .vtst_dimer import read_dimcar
        results = read_dimcar(path)
        return Document(path, detection.label, [], note=results.note, calculation_results=results)
    if kind == 'vtst_mode':
        from .vtst_dimer import read_mode
        return read_mode(path)

    if kind in ('vasp_out', 'vasp_xdatcar', 'vasp_oszicar'):
        from .vasp_results import read_vasp_results, read_xdatcar, read_oszicar
        nmr_records = []
        if kind == 'vasp_xdatcar':
            from .trajectory_storage import trajectory_store
            with trajectory_store(path) as store:
                results = read_xdatcar(path, max_frames, store=store)
                store.finish()
                frames = results.frames(max_frames, store=store)
        else:
            tables = set() if preview and kind == 'vasp_out' else None
            results = (read_oszicar(path) if kind == 'vasp_oszicar' else
                       read_vasp_results(path, nmr_records=nmr_records, deferred=tables))
            frames = results.frames(max_frames)
            if tables and not frames:
                results = read_vasp_results(path, nmr_records=nmr_records)
                frames = results.frames(max_frames)
                tables.clear()
        note = results.note
        if not frames:
            note += ' Results loaded independently; no complete, identified structure was printed in this file.'
        label = ('VASP VTST dimer OUTCAR' if any(stage.kind == 'vtst_dimer' for stage in results.stages)
                 else detection.label)
        doc = Document(path, label, frames, note=note,
                       calculation_results=results, vibrations=results.vibrations)
        if kind == 'vasp_out' and tables:
            register(doc, kind, tables)
        if nmr_records:
            from .nmr_input import link_nmr_results
            doc.nmr_results = link_nmr_results(path, nmr_records, doc)
        return doc

    if kind in ('xtb_out','xtb_trj'):
        from .xtb_results import read_xtb_results
        results=read_xtb_results(path,trajectory=kind=='xtb_trj',index_only=preview)
        frames=results.frames(max_frames)
        if not frames and preview and results.orbitals:
            results = read_xtb_results(path, trajectory=kind=='xtb_trj')
            frames = results.frames(max_frames)
        note=results.note
        if not frames:
            note+=' Results loaded independently; no coordinate records were printed in this file.'
        doc = Document(path,detection.label,frames,note=note,calculation_results=results)
        if frames and any(hasattr(s, '_xtb_tables') for s in results.orbitals):
            register(doc, kind, {'orbitals'})
        return doc

    if kind in ('gaussian_out','orca_out'):
        from .calculation_results import read_calculation_results
        results=read_calculation_results(path,kind,index_only=preview)
        frames=results.frames(max_frames)
        if preview and not frames and results.orbitals:
            results = read_calculation_results(path,kind)
            frames = results.frames(max_frames)
        if not frames and kind=='orca_out':
            from .orca_goat import read_goat_ensembles
            ensembles=read_goat_ensembles(path)
            for ei,e in enumerate(ensembles):
                for c in e.conformers:
                    if c.reference is not None:
                        c.reference.info.update(goat_ensemble=ei,goat_conformer=c.number,series_key=f'goat:{ei}',series_label=f'GOAT ensemble {ei+1}')
                        frames=[c.reference];break
                if frames:break
            if ensembles and not frames:
                frames=[Frame([],np.empty((0,3)),info={'missing_geometry':True})]
                note='Analysis-only ensemble: no printed or companion geometry was found.'
        features = None
        if preview and frames and not results.periodic_geometry_seen:
            from .deferred_analysis import scan_headers
            features = scan_headers(path, kind)
        multireference = []
        if kind == 'orca_out' and features is None:
            from .orca_multireference import read_multireference_log
            multireference = read_multireference_log(path, results.jobs)
        if (frames or multireference) and not results.periodic_geometry_seen:
            doc = Document(path, detection.label, frames, note=note,
                           calculation_results=results, multireference=multireference)
            if features is not None:
                doc._output_features = features
                if any(not s.channels for s in results.orbitals):
                    features.add('orbitals')
            return _with_output_vibrations(doc, kind, features=features)

    if kind == 'siesta_out':
        from .siesta_trajectory import load_siesta_history
        frames, note, results = load_siesta_history(path, max_frames, include_results=True)
        if frames or has_calculation_data(results):
            return Document(path, detection.label, frames, note=note, calculation_results=results)
        # Retain the converter fallback when the output has no printed steps.

    if path.suffix.lower() == '.ani':
        from .siesta_trajectory import load_siesta_history
        frames, note, results = load_siesta_history(path, max_frames, include_results=True)
        if frames:
            return Document(path, 'SIESTA ANI trajectory', frames, note=note, calculation_results=results)

    if kind=='nwchem_out':
        from .nwchem_trajectory import read_nwchem_frames
        return Document(path,detection.label,read_nwchem_frames(path,max_frames))

    # CUBE readers return the atomic configuration; separately recover 3D grid.
    if path.suffix.lower() in ('.cube', '.cub'):
        atoms, detection = legacy.read_structure(path, detection)
        try:
            volume = _cube_grid(path)
        except Exception as ex:
            from .output_text import LoadCancelled
            if isinstance(ex,LoadCancelled):raise
            note = f'Atomic structure loaded; volumetric field unavailable: {ex}'
        return Document(path, detection.label, [_frame_from_ase(atoms)], volume, note)

    # Some ASE multi-image formats use a fixed explicit format identifier.
    # For all non-trajectory formats, keep the exact legacy parser behaviour.
    if kind in TRAJECTORY_KINDS:
        if kind == 'xyz':
            from .trajectory_io import read_plain_xyz, NotPlainXYZ, FrameLimitExceeded
            try:
                frames = read_plain_xyz(path, max_frames)
                if frames:
                    return Document(path, detection.label, frames)
            except FrameLimitExceeded:
                raise
            except (NotPlainXYZ, ValueError):
                pass  # Full ASE semantics for metadata, columns or unusual XYZ.
        ase_format = {
            'xyz': 'extxyz', 'vasp_out': 'vasp-out',
            'gaussian_out': 'gaussian-out', 'orca_out': 'orca-output',
            'nwchem_out': 'nwchem-out', 'qe_out': 'espresso-out',
        }.get(kind, detection.ase_format)
        opts = {'format': ase_format} if ase_format else {}
        if kind == 'qe_out':
            opts['results_required'] = False
        frames = []
        from ase.io import iread
        from .output_text import load_progress
        report=load_progress('ASE: reading '+detection.label)
        try:
            for atoms in iread(str(path), index=':', **opts):
                from .output_text import check_load_cancelled
                check_load_cancelled()
                if max_frames is not None and len(frames) == max_frames:
                    from .trajectory_io import FrameLimitExceeded
                    raise FrameLimitExceeded(f'Trajectory exceeds {max_frames} frames')
                frames.append(_frame_from_ase(atoms))
                report(len(frames))
        except Exception as ex:
            from .trajectory_io import FrameLimitExceeded
            from .output_text import LoadCancelled
            if isinstance(ex, (FrameLimitExceeded, LoadCancelled)):
                raise
            # If a reader provides only the final structure, preserve that
            # existing converter feature rather than rejecting the file.
            final_atoms, detection = legacy.read_structure(path, detection)
            frames = [_frame_from_ase(final_atoms)]
            note = f'Only last geometry loaded (multi-frame reader: {str(ex)[:150]})'
        if frames:
            if ase_format == 'vasp-xml':
                from .poscar_labels import vasprun_groups
                groups = vasprun_groups(path)
                expected = [symbol for symbol, count in groups for _ in range(count)] if (
                    groups and all(count >= 0 for _, count in groups) and
                    sum(count for _, count in groups) == len(frames[0].symbols)) else []
                for frame in frames:
                    if expected and frame.symbols == expected:
                        frame.info['poscar_groups'] = list(groups)
            return _with_output_vibrations(Document(path, detection.label, frames, volume, note), kind)

    if kind=='cif':
        from .simple_cif import simple_cif_frame
        frame = simple_cif_frame(path)
        if frame is not None:
            return Document(path, detection.label, [frame])
        from .cif_input import read_cif_atoms
        atoms=read_cif_atoms(path)
    else:atoms, detection = legacy.read_structure(path, detection)
    frame = _frame_from_ase(atoms)
    if kind == 'vasp_in':
        frame = _with_poscar_groups(frame, path)
    return _with_output_vibrations(Document(path, detection.label, [frame], volume,
                    'Final structure only (legacy parser).' if kind.endswith('_out') else ''), kind)


def load_document(filename: str | Path, max_frames: int | None = MAX_FRAMES, *, cancelled=None, progress=None) -> Document:
    if Path(filename).suffix.lower() == '.gbw':
        raise ValueError('GBW is no longer supported. Open an ORCA output, Molden file or CUBE instead.')
    from .output_text import output_read_session, check_load_cancelled
    with output_read_session(cancelled,progress):
        document = _load_complete_document(filename, max_frames)
        check_load_cancelled()
        return document


def _load_complete_document(filename, max_frames):
    path=Path(filename).expanduser().resolve()
    if path.name.lower().endswith('.property.txt'):
        from .orca_multireference_files import read_property
        document = read_property(path)
        if document is not None:
            return document
    if path.name.lower().endswith('.lft.inp'):
        from .orca_multireference_files import read_multireference_input
        document = read_multireference_input(path)
        if document is not None:
            return document
    if path.suffix.lower() == '.zip':
        from .cp2k_neb import read_cp2k_neb
        return read_cp2k_neb(path, max_images=max_frames).document()
    special = None
    if path.suffix.lower() in ('.out', '.log', '.data', '.txt'):
        from .nmr_input import standalone_nmr_kind, read_nmr_results
        special = standalone_nmr_kind(path)
    if special:
        nmr=read_nmr_results(path,'nmr_output')
        if not nmr:raise ValueError('NMR output detected, but no complete finite shielding results were printed.')
        return Document(path,special,[],nmr_results=nmr,note='NMR results only; no complete reference structure is inferred.')
    try:
        document, kind = _read_source(path, max_frames)
    except (ValueError, legacy.ConversionError) as exc:
        from .trajectory_io import FrameLimitExceeded
        if isinstance(exc, FrameLimitExceeded):
            raise
        detection = legacy.detect_format(path)
        kind = detection.kind
        from .nmr_input import read_nmr_results
        nmr = read_nmr_results(path, kind)
        if nmr:
            document = Document(path, kind, [], nmr_results=nmr)
        elif kind in ('gaussian_out', 'orca_out'):
            # The geometry readers have already tried their normal fallbacks.
            # Accept printed properties without inferring a reference frame.
            from .calculation_results import read_calculation_results
            from .gaussian_properties import read_gaussian_properties, read_orca_properties
            results = read_calculation_results(path, kind)
            if results.frames(max_frames):
                raise
            dipoles, spectra = (read_gaussian_properties(path) if kind == 'gaussian_out'
                                else read_orca_properties(path, results))
            if not dipoles and not any(s.transitions for s in spectra):
                raise
            document = Document(path, detection.label, [], calculation_results=results,
                dipoles=dipoles, electronic_spectra=spectra,
                note='Printed electronic properties only. No complete reference structure was loaded.')
        else:
            raise
    if document.format_name.startswith('ORCA') and kind not in ('orca_in', 'molden'):
        kind='orca_out'
    for frame in document.frames:
        frame.info['source_kind'] = kind
        frame.info['source_format'] = document.format_name
        if frame.energy_ev is not None and not np.isfinite(frame.energy_ev):frame.energy_ev = None
    from .deferred_analysis import schedule, register, view_import
    features = getattr(document, '_output_features', None)
    deferred = schedule(document, kind)
    if any(getattr(a, '_vectors_pending', False) for a in document.vibrations):
        register(document, kind, {'vectors'})
    if not deferred and kind == 'gaussian_out' and not (document.dipoles or document.electronic_spectra):
        from .gaussian_properties import read_gaussian_properties
        document.dipoles, document.electronic_spectra = read_gaussian_properties(document.path)
    for analysis in document.vibrations:
        analysis.reference.info['source_kind']=kind
    if document.calculation_results is None:
        from .calculation_results import read_calculation_results
        document.calculation_results=read_calculation_results(document.path,kind)
    if kind == 'orca_out':
        if not deferred and not (document.dipoles or document.electronic_spectra):
            from .gaussian_properties import read_orca_properties
            document.dipoles,document.electronic_spectra=read_orca_properties(document.path,document.calculation_results)
        from .orca_neb import attach_neb
        from .orca_goat import attach_goat
        if document.format_name=='ORCA NEB results':document.frames.clear()
        if features is None or 'neb' in features:
            attach_neb(document)
        if features is None or 'goat' in features:
            attach_goat(document)
        if not deferred:
            from .orca_soc import read_soc
            document.soc_results=read_soc(document.path)
        for frame in document.frames:
            frame.info.setdefault('source_kind',kind)
            frame.info.setdefault('source_format',document.format_name)
    if kind in ('gaussian_out', 'orca_out', 'cp2k_out', 'qe_out', 'nwchem_out', 'nmr_output') and not document.nmr_results:
        from .nmr_input import read_nmr_results, has_nmr_header
        if not view_import.get() or not document.frames:
            document.nmr_results = read_nmr_results(document.path, kind, document)
        elif features is None and has_nmr_header(document.path, kind):
            register(document, kind, {'nmr'})
    if hasattr(document, '_output_features'):
        del document._output_features
    from .atom_constraints import attach_document_constraints
    if getattr(document, '_constraints_loaded', False):
        del document._constraints_loaded
    elif kind != 'cp2k_in':
        attach_document_constraints(document, kind)
    return document


def export_frame(frame: Frame, filename: str | Path, target: str, box_size: float = 30.0, *, occupancy_policy='error', merge_same_elements=False, grouping=None):
    """Write one structure; optional POSCAR grouping never changes the source.

    For POSCAR, merge all original atoms of each element or only adjacent
    equal elements. New atoms always follow in their own consecutive runs.
    """
    from ase import Atoms

    if target not in legacy.TARGETS.values():
        raise ValueError(f'Unsupported export target: {target}')
    if occupancy_policy not in ('error','maximum'):raise ValueError('Unsupported occupancy export policy.')
    from .site_occupancy import is_disordered,maximum_occupancy_frame
    occupancy_notices=[]
    if is_disordered(frame) and target!='cif':
        if occupancy_policy!='maximum':
            raise ValueError('Fractional site occupancies require CIF export or explicit maximum-occupancy element export confirmation.')
        original_count=len(frame.symbols)
        frame=maximum_occupancy_frame(frame)
        occupancy_notices.append('Export copy uses the highest-occupancy element at each site with full occupancy; '
                                 f'{original_count-len(frame.symbols)} completely vacant site(s) omitted. Source occupancies unchanged.')
    if target in ('poscar-direct','poscar-cartesian'):
        from .poscar_export import grouped_poscar_frame
        frame = grouped_poscar_frame(frame, merge_same_elements=merge_same_elements, grouping=grouping)
    atoms = Atoms(symbols=frame.symbols, positions=frame.positions.copy(),
                  cell=frame.cell.copy(), pbc=frame.pbc)
    if 'site_occupancies' in frame.info:
        atoms.info['occupancy']={str(i):dict(s) for i,s in enumerate(frame.info['site_occupancies'])}
        atoms.set_array('spacegroup_kinds',np.arange(len(atoms),dtype=int))
    for k in ('converter_charge', 'converter_mult'):
        if k in frame.info:
            try:
                atoms.info[k] = int(frame.info[k])
            except (ValueError, TypeError):
                pass
    prepared, notices = legacy.prepare_for_target(atoms, target, float(box_size))
    if target in ('poscar-direct','poscar-cartesian'):
        from .vasp_constraints import attach_fixed_axes
        attach_fixed_axes(prepared,frame.info)
        from ase.io import write
        write(str(filename),prepared,format='vasp',direct=target=='poscar-direct',sort=False,vasp5=True,
              symbol_count=frame.info.get('poscar_groups'))
    elif target=='gjf':
        from .atom_constraints import export_fixed_mask
        mask = export_fixed_mask(frame.info, len(prepared))
        whole = None if mask is None else mask.all(axis=1)
        title_note = ''
        if mask is not None:
            partial = np.flatnonzero(mask.any(axis=1) & ~whole)
            if len(partial):
                from .saved_fragments import index_summary
                detail = 'Partial constraints omitted on atoms ' + index_summary(partial) + '.'
                notices.append(detail + ' Gaussian freeze codes apply to whole atoms.')
                title_note = detail if len(detail) <= 80 else f'Partial constraints omitted on {len(partial)} atoms.'
        legacy.write_gjf(Path(filename), prepared, Path(filename).stem, legacy.DEFAULT_GAUSSIAN_ROUTE,
                         fixed_atoms=whole, title_note=title_note)
    elif target=='cif':
        from .cif_output import write_frame_cif
        write_frame_cif(frame,prepared,filename)
    else:
        legacy.write_target(Path(filename), prepared, target,
                            Path(filename).stem, legacy.DEFAULT_GAUSSIAN_ROUTE)
    return occupancy_notices+list(notices)
