"""Resolve source indices into complete records without replacing edited frames."""
from copy import copy

from .output_text import check_load_cancelled


def orbital_tables(document, kind, lines):
    results = document.calculation_results
    filled = []
    for old in results.orbitals:
        check_load_cancelled()
        item = copy(old)  # Trajectory linking may have changed both indices.
        if kind == 'orca_out':
            from .orca_results import _orbitals
            full, _ = _orbitals(lines, old.source_line-1, results.jobs[old.job_index], old.step_index)
            if full is None:
                continue
            item.channels = full.channels
        elif kind == 'gaussian_out':
            from .calculation_results import gaussian_channels
            item.channels, _ = gaussian_channels(lines, old.source_line-1, old._restricted)
            del item._restricted
        elif kind == 'cp2k_out':
            from .cp2k_results import mo_rows
            item.channels = {key: mo_rows(lines, row)[0] for key, row in old._row_starts.items()}
            del item._row_starts
        elif kind == 'xtb_out' and hasattr(item, '_xtb_tables'):
            from .xtb_results import parse_orbital_table
            item.channels, item.frontier_numbers, item.printed_gaps = {}, {}, {}
            for channel, start in old._xtb_tables:
                rows, labels, gap, _ = parse_orbital_table(lines, start)
                merged = {r.number: r for r in item.channels.get(channel, ())}
                merged.update((r.number, r) for r in rows)
                item.channels[channel] = [merged[n] for n in sorted(merged)]
                item.frontier_numbers.setdefault(channel, {}).update(labels)
                if gap is not None:
                    item.printed_gaps[channel] = gap
            if len(item.channels) == 1 and item.reported_gap_ev is not None:
                name = next(iter(item.channels))
                h, l, _ = item.frontier(name)
                if h and l and abs(l.energy_ev-h.energy_ev-item.reported_gap_ev) < 2e-4:
                    item.printed_gaps[name] = item.reported_gap_ev
            del item._xtb_tables
        filled.append(item)
    return filled


def force_tables(document, lines):
    from .cp2k_results import _md_force_table
    records = []
    for step in document.calculation_results.steps:
        check_load_cancelled()
        if hasattr(step, '_force_source'):
            data, _ = _md_force_table(lines, *step._force_source)
            records.append((step, data))
    return records


def displacement_tables(document, kind, path, analyses):
    if kind == 'orca_out':
        from .orca_vibrations import read_orca_vibrations
        analyses, _ = read_orca_vibrations(path, document.calculation_results)
    elif kind == 'gaussian_out':
        from .gaussian_vibrations import read_gaussian_vibrations
        analyses, _ = read_gaussian_vibrations(path)
    if len(analyses) != len(document.vibrations):
        raise ValueError('The frequency group count changed. Reopen the calculation.')
    for source, current in zip(analyses, document.vibrations):
        if (source.reference.symbols != current.reference.symbols or
                [m.number for m in source.modes] != [m.number for m in current.modes]):
            raise ValueError('Normal modes do not match the imported structure.')
    return analyses
