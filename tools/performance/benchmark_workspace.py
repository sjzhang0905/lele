"""Measure synchronous LELE interactions in the checkout at the current directory.

Use QT_QPA_PLATFORM=offscreen VTK_DEFAULT_OPENGL_WINDOW=vtkEGLRenderWindow
on Linux. Includes window painting, VTK drawing and inspector updates. Use
_first_structure_probe.py separately for fresh-process startup timing.
"""
import argparse
import cProfile
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

import numpy as np

sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / 'tests')]
import conftest
conftest.pytest_configure(None)
from PySide6.QtWidgets import QApplication
from lele import __version__
from lele.app import LELEWindow
from lele.core import Document, Frame


def sample(periodic):
    rng = np.random.default_rng(600)
    dims = (10, 10, 5)
    pos = np.indices(dims).reshape(3, -1).T * 1.46 + .72
    cell = np.diag(dims) * 1.46 if periodic else np.zeros((3, 3))
    frames = [Frame(['C'] * len(pos), pos + rng.normal(0, .02, pos.shape),
                    cell.copy(), (periodic,) * 3) for _ in range(10)]
    return Document(Path("lattice.xyz"), "XYZ", frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeat', type=int, default=7)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--molecular', action='store_true')
    parser.add_argument('--gradient', help='Apply a Scene gradient preset before timing (6.0.1+)')
    opt = parser.parse_args()
    app = QApplication(['LELE benchmark'])
    app.setStyle('Fusion')
    w = LELEWindow()
    w._backend_state = 'ready'
    w.resize(1280, 800)
    w.show()
    app.processEvents()
    w._attach_loaded_document(sample(not opt.molecular))
    app.processEvents()
    if opt.gradient:
        if not hasattr(w, 'bg_preset') or w.bg_preset.findText(opt.gradient) < 1:
            parser.error(f'Unknown or unsupported gradient: {opt.gradient}')
        w.bg_preset.setCurrentText(opt.gradient)
        app.processEvents()
    rw = w.vtk.GetRenderWindow()
    rw.SetSize(960, 540)
    rw.Render()
    assert rw.SupportsOpenGL() and w.frame is not None
    results = dict(version=__version__, periodic=not opt.molecular, atoms=len(w.frame.symbols),
                   viewport=rw.GetSize(), backend=rw.GetClassName(), repeat=opt.repeat,
                   background=opt.gradient or 'Solid')
    def measure(key, step):
        times = []
        for i in range(opt.repeat + 1):
            start = perf_counter()
            step(i)
            app.processEvents()
            if i:
                times.append((perf_counter() - start) * 1000)
        results[key + '_ms'] = round(median(times), 3)
        if opt.profile:
            p = cProfile.Profile()
            p.runcall(step, opt.repeat + 1)
            p.dump_stats(str(opt.profile) + '-' + key)
    measure('frame', lambda i: w.change_frame((i + 1) % len(w.doc.frames)))
    vw, vh = rw.GetSize()
    measure('pick', lambda i: w.renderer.pick_index(vw // 2 + i, vh // 2, vw, vh))
    measure('select', lambda i: w.atom_table.selectRow(i % len(w.frame.symbols)))
    assert len(w.selection) == len(w.renderer.atom_highlights) == 1
    def sync(i):
        w.selection = list(range(i % 2, len(w.frame.symbols), 2))
        w._sync_selection_to_table()
    measure('sync_half', sync)
    assert len(w.atom_table.selectionModel().selectedRows()) == 250
    measure('redraw', lambda _: rw.Render())
    measure('geometry', lambda i: w.renderer.set_scene(w.doc.frames[i % len(w.doc.frames)]))
    print(json.dumps(results), flush=True)
    w.close()


if __name__ == '__main__':
    main()
