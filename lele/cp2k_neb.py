"""Join explicitly numbered CP2K replica coordinates and energies by BAND step."""
from dataclasses import dataclass
import math
from pathlib import Path
import re

from ase.units import Hartree

from .calculation_results import NUMBER
from .cell_reference import apply_cell_reference, read_cell_reference, merge_references
from .core import Document
from .cp2k_band_files import band_sources, select_project
from .cp2k_input import inline_frame, real
from .cp2k_results import ENERGY, read_cp2k_xyz
from .neb_path import path_from_frames
from .output_text import check_load_cancelled, load_progress, open_output_text
from .trajectory_storage import trajectory_store

REPLICA = re.compile(r'\bReplica\s+Band\s+Nr\.\s*:\s*(\d+)\b', re.I)
BAND_STEP = re.compile(r'\bBand\s+Step\s+Nr\.\s*:\s*(\d+)\b', re.I)
XYZ_ENERGY = re.compile(r'\b(?:E|Energy)\s*=\s*(' + NUMBER + r')(?=\s|,|$)', re.I)


def _check_step(step, previous, source):
    if step is None:
        raise ValueError(f'{source.name} has an unnumbered frame. Explicit BAND steps are required.')
    if step <= previous:
        raise ValueError(f'{source.name} repeats or restarts at step {step}. Use a single restart segment.')


def _energies(source, replica):
    """Use only the FORCE_EVAL energy inside each numbered BAND evaluation."""
    records = {}
    previous = -1
    step = None
    pending = False
    with open_output_text(source.local) as stream:
        for line_no, line in enumerate(stream, 1):
            if line_no % 512 == 0:
                check_load_cancelled()
            match = REPLICA.search(line)
            if match:
                if int(match[1]) != replica:
                    raise ValueError(f'{source.name}, line {line_no}: Replica Band Nr. disagrees with the filename.')
                step = None
                pending = True
            match = BAND_STEP.search(line)
            if match:
                step = int(match[1])
                _check_step(step, previous, source)
                previous = step
                records[step] = None
                pending = False
            if 'ENERGY|' not in line.upper():
                continue
            match = ENERGY.search(line)
            if match is None or step is None:
                continue
            if match[1].lower() not in ('a.u.', 'au', 'hartree', 'ha'):
                raise ValueError(f'{source.name}, line {line_no}: expected FORCE_EVAL energy in Hartree.')
            if records[step] is not None:
                raise ValueError(f'{source.name} prints multiple FORCE_EVAL energies at step {step}.')
            if line[match.end():].strip() or not math.isfinite(real(match[2])):
                raise ValueError(f'Invalid FORCE_EVAL energy in {source.name}, line {line_no}.')
            records[step] = (match[2], line_no)
    return records, pending


@dataclass(frozen=True)
class Cp2kBand:
    anchor: Path
    project: str
    steps: tuple
    replicas: tuple
    reference: dict
    convention: str
    note: str

    def path(self, step=None):
        """Independent snapshot at one complete step. Never use per-replica last frames."""
        step = self.steps[-1] if step is None else step
        if step not in self.steps:
            raise ValueError(f'BAND step {step} is incomplete or unavailable.')
        frames = [replica[step].clone() for replica in self.replicas]
        if self.reference:
            doc = Document(self.anchor, 'CP2K NEB path', frames)
            apply_cell_reference(doc, self.reference)
        return path_from_frames(
            frames, [f.info['cp2k_neb_positions'] for f in frames],
            [f.info['cp2k_neb_frame'] for f in frames], [f.energy_ev for f in frames],
            self.convention, self.convention, program='CP2K', band_step=step, anchor=str(self.anchor))

    def document(self, path=None):
        """Open actual structures, separate from the illustrative caterpillar."""
        path = path if path is not None else self.path()
        note = (f'{self.project} · BAND step {path.band_step} · {len(path.frames)} replicas. '
                f'{self.note} Right-click the file for CP2K NEB path analysis.')
        return Document(self.anchor, 'CP2K NEB path', [f.clone() for f in path.frames],
                        note=note, source_preview=note, cell_reference=self.reference.copy())


def _settings(source, root, count):
    if source is None:
        return {}, None, ['No matching BAND input. Verify the endpoints, cell and atom order.']
    band = root.child('MOTION').child('BAND')
    declared = band.get('NUMBER_OF_REPLICA')
    if declared and int(declared[0]) != count:
        raise ValueError(f'{source.name} declares {declared[0]} replicas, but found {count} position files.')
    reference = read_cell_reference(source.local, allow_empty=True)
    reference['path'] = source.origin
    spec = reference.get('input_constraints')
    if spec:
        spec['path'] = source.origin
    geometry = inline_frame(root.child('FORCE_EVAL').child('SUBSYS'))
    notes = [f'{band.get("BAND_TYPE", ("BAND",))[0]} · {source.name}.']
    if not declared:
        notes.append('Verify the endpoint replicas. The input has no explicit replica count.')
    ends = band.child('OPTIMIZE_BAND').get('OPTIMIZE_END_POINTS') or band.get('OPTIMIZE_END_POINTS')
    if ends and ends[0].upper() in ('F', 'FALSE', '.FALSE.', 'NO', '0'):
        notes.append('Endpoint optimization disabled.')
    if spec and spec.get('notes'):
        notes.extend(spec['notes'])
    return reference, geometry.symbols if geometry else None, notes


def _electronic_state(root):
    values = {}
    if root is not None and len(root.all('FORCE_EVAL')) == 1:
        dft = root.child('FORCE_EVAL').child('DFT')
        for key, field in (('CHARGE', 'converter_charge'), ('MULTIPLICITY', 'converter_mult')):
            if dft.get(key):
                value = real(dft.get(key)[0])
                if value.is_integer():
                    values[field] = int(value)
    return values


def read_cp2k_neb(filename, *, max_images=None, reference=None):
    anchor = Path(filename).expanduser().resolve()
    with band_sources(anchor) as (sources, name):
        project, inp, root, positions, outputs = select_project(sources, name)
        count = len(positions)
        if max_images is not None and count > max_images:
            raise ValueError(f'NEB path exceeds {max_images} frames.')
        ref, symbols, notes = _settings(inp, root, count)
        state = _electronic_state(root)
        if reference and reference != ref:
            ref = merge_references(ref, reference)
            notes.append(f'Using associated reference {Path(reference["path"]).name}.')
        convention = 'CP2K FORCE_EVAL' if outputs else 'CP2K XYZ E'
        replicas = []
        observed = set()
        truncated = False
        discrepancy = False
        report = load_progress('Matching CP2K NEB replicas', count)
        for i in sorted(positions):
            check_load_cancelled()
            report(i - 1)
            xyz = positions[i]
            out = outputs.get(i)
            energies, pending = _energies(out, i) if out else ({}, False)
            observed.update(energies)
            with trajectory_store(xyz.local) as store:
                result = read_cp2k_xyz(xyz.local, strict=True, store=store)
                store.finish(editable=False)
            truncated |= pending or 'Incomplete trailing' in result.note
            previous = -1
            matched = {}
            for index, item in enumerate(result.steps):
                check_load_cancelled()
                frame = item.geometry
                info = frame.info
                step = info.get('trajectory_step')
                _check_step(step, previous, xyz)
                previous = step
                observed.add(step)
                if symbols is None:
                    symbols = frame.symbols
                if frame.symbols != symbols:
                    raise ValueError(f'{xyz.name}, step {step}: atom count or element order differs.')
                if out:
                    if not energies.get(step):
                        continue
                    raw, line = energies[step]
                    if 'cp2k_energy_hartree' in info:
                        discrepancy |= abs(real(raw) - info['cp2k_energy_hartree']) > 1.e-6
                else:
                    value = XYZ_ENERGY.search(info['cp2k_xyz_comment'])
                    if value is None:
                        continue
                    raw, line = value[1], item.source_line + 1
                energy = real(raw)
                if not math.isfinite(energy * Hartree):
                    raise ValueError(f'Invalid energy in replica {i}, step {step}.')
                frame.energy_ev = energy * Hartree
                info.update(state, source_kind='cp2k_neb', energy_source=convention,
                            cp2k_energy_hartree=energy, cp2k_neb_step=step, cp2k_neb_replica=i,
                            cp2k_neb_positions=xyz.origin, cp2k_neb_frame=index,
                            cp2k_neb_energy_source=(out or xyz).origin,
                            cp2k_neb_energy_line=line, cp2k_neb_energy_text=raw)
                matched[step] = frame
            replicas.append(matched)
        report(count)
    complete = set(replicas[0])
    for replica in replicas[1:]:
        complete.intersection_update(replica)
    if not complete:
        raise ValueError('No complete BAND step with positions and printed energies for every replica. '
                         'Check step numbers and include all matching PROJECT-BANDN.out files.')
    steps = tuple(sorted(complete))
    notes.append(f'{len(steps)} complete steps. Last complete step {steps[-1]}.')
    if len(observed) != len(steps):
        notes.append(f'Skipped {len(observed) - len(steps)} incomplete steps.')
    if truncated:
        notes.append('Incomplete trailing records omitted.')
    if discrepancy:
        notes.append('XYZ E differs from BAND output. All energies use printed FORCE_EVAL.')
    if 'cell' not in ref and 'cells_by_step' not in ref and not replicas[0][steps[-1]].cell.any():
        notes.append('No cell recorded. Distances use nonperiodic coordinates.')
    return Cp2kBand(anchor, project, steps, tuple(replicas), ref, convention, ' '.join(notes))
