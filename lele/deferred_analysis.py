"""Optional output tables for the desktop. Scripted imports remain eager."""
from contextvars import ContextVar
from pathlib import Path
import re

from .output_text import check_load_cancelled, output_read_session, read_output_lines, LoadCancelled

view_import = ContextVar('view_import', default=False)
_STATE = re.compile(r'^[ \t]*STATE\s+\d+:\s*E=', re.M)


def stamp(path):
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def register(document, kind, names):
    # No decoded lines, Qt objects or open handles survive the import.
    path = Path(document.path)
    previous = getattr(document, '_pending_analyses', None)
    if previous:
        names = previous[3].union(names)
    document._pending_analyses = (path, previous[1] if previous else stamp(path), kind, frozenset(names))


def scan_headers(path, kind):
    """One bounded scan for every optional ORCA/Gaussian section."""
    lines = read_output_lines(path)
    pending = set()
    orca = kind == 'orca_out'
    for start in range(0, len(lines), 4096):
        check_load_cancelled()
        chunk = '\n'.join(lines[start:start+4096]).upper()
        if orca:
            if any(marker in chunk for marker in ('ORCA-CASSCF', 'CASSCF RESULTS', 'CAS-SCF STATES FOR BLOCK',
                                                    'NUMBER OF ACTIVE ELECTRONS')):
                pending.add('multireference')
            if 'VIBRATIONAL FREQUENCIES' in chunk:
                pending.add('vibrations')
            if 'FINAL ENSEMBLE INFO' in chunk or path.name.endswith('.finalensemble.xyz'):
                pending.add('goat')
            if 'NUDGED ELASTIC BAND CALCULATION' in chunk or 'NEB' in chunk:
                pending.add('neb')
            if 'CHEMICAL SHIELDING' in chunk:
                pending.add('nmr')
            if 'TOTAL DIPOLE MOMENT' in chunk or 'EXCITED STATE DIPOLE MOMENTS' in chunk:
                pending.add('dipole')
            if ('ABSORPTION SPECTRUM VIA TRANSITION' in chunk or 'CD SPECTRUM' in chunk
                    or ('STATE' in chunk and _STATE.search(chunk))):
                pending.add('transitions')
            if any(h in chunk for h in ('CALCULATED SOCME', 'NONZERO SOC MATRIX', 'OF THE SOC MATRIX',
                                         'SOC CORRECTED', 'SPIN ORBIT CORRECTED', 'SOC STABILIZATION')):
                pending.add('soc')
        else:
            if 'FREQUENCIES' in chunk:
                pending.add('vibrations')
            if 'MAGNETIC SHIELDING' in chunk:
                pending.add('nmr')
            if 'DIPOLE MOMENT (' in chunk:
                pending.add('dipole')
            if 'EXCITED STATE' in chunk:
                pending.add('transitions')
    return pending


def schedule(document, kind):
    if not view_import.get() or not document.frames or kind not in ('orca_out', 'gaussian_out'):
        return False
    if document.dipoles or document.electronic_spectra or document.format_name == 'ORCA NEB results':
        return False
    flags = getattr(document, '_output_features', None)
    if flags is None:
        flags = scan_headers(document.path, kind)
    names = flags - {'goat', 'neb', 'vibrations'}
    if names:
        register(document, kind, names)
    return True


def pending(document, key):
    state = getattr(document, '_pending_analyses', None)
    if not state:
        return False
    return (bool(state[3] & {'transitions', 'dipole'}) if key == 'properties'
            else key in state[3])


def read_pending(document, key=None):
    """Prepare results off-thread. Commit separately, only after cancellation checks."""
    path, saved, kind, names = document._pending_analyses

    def verify():
        check_load_cancelled()
        if stamp(path) != saved:
            raise ValueError(f'{path.name} has changed since import. Reopen the output to read its current results.')

    updates = {}
    remaining = set(names)
    with output_read_session():
        verify()
        if key in (None, 'properties') and pending(document, 'properties'):
            from .gaussian_properties import read_gaussian_properties, read_orca_properties
            if kind == 'cp2k_out':
                from .cp2k_results import read_cp2k_output
                data = read_cp2k_output(path, deferred=set(), read_properties=True)
                dip, spectra = data.dipoles, data.spectra
            elif kind == 'gaussian_out':
                dip, spectra = read_gaussian_properties(path)
            else:
                dip, spectra = read_orca_properties(path, document.calculation_results)
            updates.update(dipoles=dip, electronic_spectra=spectra)
            remaining.difference_update(('transitions', 'dipole'))
        if key in (None, 'soc') and 'soc' in names:
            from .orca_soc import read_soc
            updates['soc_results'] = read_soc(path)
            remaining.remove('soc')
        # Only data is prepared on this worker. Links to editable frames and
        # already-loaded tables are kept on the live document until commit.
        requested = names if key is None else names.intersection({key})
        if 'orbitals' in requested:
            from .deferred_tables import orbital_tables
            updates['orbitals'] = orbital_tables(document, kind, read_output_lines(path))
            remaining.remove('orbitals')
        if 'forces' in requested:
            from .deferred_tables import force_tables
            updates['forces'] = force_tables(document, read_output_lines(path))
            remaining.remove('forces')
        if 'multireference' in requested:
            from .orca_multireference import read_multireference_log
            updates['multireference'] = read_multireference_log(path, document.calculation_results.jobs)
            remaining.remove('multireference')
        vasp = None
        if kind == 'vasp_out' and requested.intersection({'nmr', 'vectors'}):
            from .vasp_results import read_vasp_results
            records = [] if 'nmr' in requested else None
            vasp = read_vasp_results(path, nmr_records=records, index_vectors='vectors' not in requested)
        if 'nmr' in requested:
            from .nmr_input import link_nmr_results, read_nmr_results
            updates['nmr_results'] = (link_nmr_results(path, records, document) if vasp is not None
                                      else read_nmr_results(path, kind, document))
            remaining.remove('nmr')
        if 'vectors' in requested:
            from .deferred_tables import displacement_tables
            if kind == 'qe_phonon':
                from .qe_phonons import read_qe_phonons
                full = read_qe_phonons(path, stdout=True)
                updates['phonon_sets'] = full.calculation_results.phonon_sets
                updates['phonon_note'] = full.calculation_results.note
                updates['note'] = full.note
                source = full.vibrations
            elif kind in ('molden', 'molden_vib'):
                from .molden_vibrations import read_molden_vibrations
                _, source, _, note = read_molden_vibrations(path)
                old_note = document.calculation_results.note
                updates['note'] = document.note.replace(old_note, note, 1)
                updates['phonon_note'] = note
            else:
                source = vasp.vibrations if vasp is not None else None
            updates['vectors'] = displacement_tables(document, kind, path, source)
            remaining.remove('vectors')
        verify()
    return updates, remaining


def commit(document, result):
    updates, remaining = result
    for name, records in updates.items():
        if name == 'orbitals':
            document.calculation_results.orbitals = records
        elif name == 'forces':
            for step, values in records:
                if values:
                    step.convergence.update(values)
                del step._force_source
        elif name == 'phonon_sets':
            document.calculation_results.phonon_sets = records
        elif name == 'phonon_note':
            document.calculation_results.note = records
        elif name == 'vectors':
            for analysis, source in zip(document.vibrations, records):
                analysis.modes = source.modes
                analysis.note = source.note
                analysis.source_line = source.source_line
                if hasattr(analysis, '_vectors_pending'):
                    del analysis._vectors_pending
            if document._pending_analyses[2] == 'vasp_out':
                document.calculation_results.vibrations = document.vibrations
        else:
            setattr(document, name, records)
    if document._pending_analyses[2] == 'cp2k_out':
        document.calculation_results.dipoles = document.dipoles
        document.calculation_results.spectra = document.electronic_spectra
    if remaining:
        document._pending_analyses = (*document._pending_analyses[:3], frozenset(remaining))
    else:
        del document._pending_analyses


def materialize(document):
    if hasattr(document, '_pending_analyses'):
        commit(document, read_pending(document))


def prepare(window, key='properties', *, document=None):
    doc = window.doc if document is None else document
    if not pending(doc, key):
        return True
    from .operations import run_data_task
    from .dialog_policy import QMessageBox
    title = {'soc': 'Reading spin–orbit coupling', 'orbitals': 'Reading orbital energies',
             'nmr': 'Reading NMR shielding tensors', 'vectors': 'Reading normal mode vectors',
             'multireference': 'Reading multireference results', 'forces': 'Reading MD forces'
             }.get(key, 'Reading dipoles and excited states')
    try:
        result = run_data_task(window, title, lambda: read_pending(doc, key), cancellable=True)
    except LoadCancelled:
        return False
    except Exception as exc:
        QMessageBox.warning(window, title, str(exc))
        return False
    if window.doc is not doc and (document is None or not any(d is doc for d in window.documents)):
        return False
    commit(doc, result)
    if key == 'properties' and getattr(window, '_dipole_panel', None) is not None:
        window.dipole_panel.prepare_document(None)
    if key == 'vectors':
        from .workflow_ui import refresh_mode_items
        refresh_mode_items(window, doc)
    if window.doc is doc and hasattr(window, '_refresh_info'):
        window._refresh_info()
    from .window_menus import update_commands
    update_commands(window)
    return True
