"""Run the same VTK first-open probe in two source trees, in fresh processes.

Example: python tools/performance/compare_first_open.py ../v4 . --output report.json --egl
Omit --egl on a Windows desktop. No user files or settings are needed.
"""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory


def carbon_file(directory):
    path = directory / '500.poscar'
    header = '500 atoms simple cubic sample\n1.0\n16.0 0 0\n0 16.0 0\n0 0 12.00\nC\n500\nCartesian\n'
    rows = [f'{.4 + i*1.6:.3f} {.4 + j*1.6:.3f} {2. + k*1.6:.3f}'
            for i in range(10) for j in range(10) for k in range(5)]
    path.write_bytes((header + '\n'.join(rows) + '\n').encode('ascii'))
    return path


def run(args, directory):
    probe = Path(__file__).resolve().with_name('benchmark_first_open.py')
    roots = {'baseline': args.baseline.resolve(), 'current': args.current.resolve()}
    if any(not (path / 'lele' / 'app.py').is_file() for path in roots.values()):
        raise ValueError('Both directories must contain lele/app.py')
    files = {'Si8': roots['current'] / 'examples' / 'Si_POSCAR', 'C500': carbon_file(directory)}
    env = os.environ.copy()
    env.update(XDG_CONFIG_HOME=str(directory / 'settings'), OPENBLAS_NUM_THREADS='1',
               OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    report = dict(system=platform.system(), python=platform.python_version(),
                  versions={package: version(package) for package in ('PySide6','vtk','numpy','scipy','ase')},
                  egl=args.egl, repeats=args.repeats,
                  input_sha256={label: hashlib.sha256(path.read_bytes()).hexdigest() for label, path in files.items()},
                  cases={})
    for when in ('welcome', 'ready'):
        for label, path in files.items():
            case = when + '_' + label
            samples = {key: [] for key in roots}
            cmd = [sys.executable, str(probe), str(path), '--when', when]
            if args.egl:
                cmd.append('--egl')
            for n in range(args.repeats):
                for key in (tuple(roots) if n % 2 == 0 else tuple(reversed(roots))):
                    child = subprocess.run(cmd, cwd=roots[key], capture_output=True,
                        text=True, errors='replace', timeout=150, env=env)
                    if child.returncode:
                        raise RuntimeError(f'{case} {key}: {child.stderr[-1500:]}')
                    sample = json.loads(child.stdout.splitlines()[-1])
                    expected = 500 if label == 'C500' else 8
                    if sample['atoms'] != expected or not sample['pixel_range']:
                        raise RuntimeError(f'{case} {key}: empty or incorrect scene')
                    samples[key].append(sample)
            values = ('welcome_s','render_s','updated_s','open_to_render_s','open_to_updated_s')
            medians = {key:{name: median(row[name] for row in rows) for name in values}
                       for key, rows in samples.items()}
            matches = len({row['rgb_sha256'] for rows in samples.values() for row in rows}) == 1
            report['cases'][case] = dict(medians=medians, identical_rgb=matches, samples=samples)
            print(f'{case} identical RGB={matches} {medians}', flush=True)
            args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('current', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=8)
    parser.add_argument('--egl', action='store_true')
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error('--repeats must be positive')
    with TemporaryDirectory() as temp:
        run(args, Path(temp))
