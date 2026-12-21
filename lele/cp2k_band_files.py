"""Locate one CP2K BAND calculation only when the user requests path analysis."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
from tempfile import TemporaryDirectory
import zipfile

from .output_text import check_load_cancelled, load_progress, read_output_lines


POSITIONS = re.compile(r'(.+)-pos-Replica_nr_(\d+)(?:-(\d+))?\.(?:ext)?xyz', re.I)
ENERGIES = re.compile(r'(.+)-BAND(\d+)\.out', re.I)
ENVIRONMENT = re.compile(r'(.+)-r-\d+\.out', re.I)


def _input(name):
    return name.lower() == 'input' or name.lower().endswith(('.inp', '.in'))


def is_band_candidate(document):
    """No directory scan or file reads during ordinary file loading."""
    if document is None:
        return False
    name = document.path.name
    results = document.calculation_results
    return bool(document.format_name == 'CP2K NEB path' or POSITIONS.fullmatch(name) or
                ENERGIES.fullmatch(name) or
                (getattr(results, 'program', '') == 'CP2K' and
                 any(task.split('/')[-1].strip().upper() == 'BAND'
                     for job in results.jobs for task in job.tasks)))


@dataclass(frozen=True)
class Source:
    name: str
    local: Path
    origin: str


@contextmanager
def band_sources(anchor):
    """Return original names for provenance, but never use ZIP names as disk paths."""
    if anchor.suffix.lower() != '.zip':
        if not anchor.is_file():
            raise ValueError(f'Cannot find {anchor.name}. Select an original NEB file.')
        sources = [Source(f.name, f, str(f)) for f in anchor.parent.iterdir()
                   if f.is_file() and (f == anchor or POSITIONS.fullmatch(f.name)
                                       or ENERGIES.fullmatch(f.name) or _input(f.name))]
        yield sources, anchor.name
        return

    from .project_limits import ProjectLoadBudget, open_member
    budget = ProjectLoadBudget()
    try:
        with anchor.open('rb') as stream, TemporaryDirectory(prefix='lele-band-') as folder:
            budget.archive_directory(stream)
            with zipfile.ZipFile(stream) as archive:
                members = []
                projects = set()
                has_outcar = False
                for item in archive.infolist():
                    check_load_cancelled()
                    path = PurePosixPath(item.filename.replace('\\', '/'))
                    if item.is_dir() or '__MACOSX' in path.parts or path.name.startswith('._'):
                        continue
                    if path.name.upper().startswith('OUTCAR') or path.suffix.lower() == '.outcar':
                        has_outcar = True
                    pos = POSITIONS.fullmatch(path.name)
                    if not (pos or ENERGIES.fullmatch(path.name) or _input(path.name)):
                        continue
                    if path.is_absolute() or '..' in path.parts or ':' in str(path):
                        raise ValueError('Unsafe NEB member name in the ZIP.')
                    if pos:
                        projects.add((path.parent, pos[1]))
                    members.append((item, path))
                if not projects and has_outcar:
                    raise ValueError('For VASP SSNEB, extract and load the individual OUTCAR files, '
                                     'then choose Analysis → NEB → VASP SSNEB from loaded outputs.')
                if len(projects) != 1:
                    raise ValueError('Select a ZIP with one CP2K -pos-Replica_nr_… XYZ series. '
                                     'For multiple calculations, unpack and select one project.')
                parent, project = projects.pop()
                selected = [(i, p) for i, p in members if p.parent == parent and
                            (_input(p.name) or (POSITIONS.fullmatch(p.name) or
                                                ENERGIES.fullmatch(p.name))[1] == project)]
                if len({p.name.casefold() for _, p in selected}) != len(selected):
                    raise ValueError('Duplicate NEB member names in the ZIP.')
                size = sum(i.file_size for i, _ in selected)
                budget.reserve(size, 'Expanded CP2K NEB files (unpack large runs first)')
                report = load_progress('Reading CP2K NEB archive', size)
                sources = []
                total = 0
                for i, (item, path) in enumerate(selected):
                    local = Path(folder) / str(i)
                    with open_member(archive, item) as src, local.open('wb') as dst:
                        while chunk := src.read(1024 * 1024):
                            check_load_cancelled()
                            total += len(chunk)
                            if total > size:
                                raise ValueError('Incorrect expanded size of CP2K NEB ZIP.')
                            dst.write(chunk)
                            report(total)
                    sources.append(Source(path.name, local, f'{anchor}!/{path}'))
            yield sources, None
    except zipfile.BadZipFile as error:
        raise ValueError(f'Invalid CP2K NEB ZIP: {error}') from error


def _input_project(source):
    from .cp2k_input import input_tree
    if source.local.stat().st_size > 16 * 1024 * 1024:
        raise ValueError(f'{source.name} exceeds the NEB input size limit (16 MiB).')
    lines = read_output_lines(source.local)
    if not any(re.match(r'\s*&BAND\b', line, re.I) for line in lines):
        return '', None
    root, _ = input_tree(lines)
    global_section = root.child('GLOBAL')
    if not root.child('MOTION').all('BAND'):
        return '', None
    project = global_section.get('PROJECT') or global_section.get('PROJECT_NAME')
    return (project[0] if project else ''), root


def select_project(sources, name):
    """Require complete, unique replica numbers and a single restart segment."""
    projects = {m[1] for s in sources if (m := POSITIONS.fullmatch(s.name))}
    if not projects:
        raise ValueError('No CP2K position trajectories found. Keep PROJECT-pos-Replica_nr_N-1.xyz '
                         'and PROJECT-BANDN.out together with the matching input.')
    chosen, root = None, None
    match = name and (POSITIONS.fullmatch(name) or ENERGIES.fullmatch(name) or ENVIRONMENT.fullmatch(name))
    if match:
        project = match[1]
    elif name:
        chosen = next(s for s in sources if s.name == name)
        project, root = _input_project(chosen)
        if root is None:
            raise ValueError('Select a BAND input, replica XYZ, BAND output or NEB ZIP.')
        if not project and len(projects) == 1:
            project = next(iter(projects))
    else:
        project, = projects
    if project not in projects:
        raise ValueError('No replica trajectories match the selected project name.')
    if chosen is None:
        for source in sources:
            if not _input(source.name):
                continue
            candidate, settings = _input_project(source)
            if settings is not None and candidate == project:
                if chosen is not None:
                    raise ValueError('More than one matching BAND input. Select the input file explicitly.')
                chosen, root = source, settings
    coords, energies, segments = {}, {}, set()
    for source in sources:
        match = POSITIONS.fullmatch(source.name) or ENERGIES.fullmatch(source.name)
        if not match or match[1] != project:
            continue
        group = energies
        if match.re is POSITIONS:
            segments.add(match[3])
            group = coords
        index = int(match[2])
        if index in group:
            raise ValueError(f'Duplicate files for replica {index}. Select one restart segment.')
        group[index] = source
    if len(segments) != 1:
        raise ValueError('Replica trajectories use different run suffixes. Select one restart segment.')
    if len(coords) < 2 or sorted(coords) != list(range(1, len(coords) + 1)):
        raise ValueError('Missing replica trajectories. Include consecutive replicas 1 through N including both endpoints.')
    if energies and coords.keys() != energies.keys():
        raise ValueError('BAND output numbers and position replica numbers differ. Include every matching file.')
    return project, chosen, root, coords, energies
