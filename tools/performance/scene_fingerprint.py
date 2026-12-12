"""Print deterministic bond and rendered RGB digests for comparing two checkouts.

Run with the same Python environment and VTK backend from each checkout root.
For Linux headless use VTK_DEFAULT_OPENGL_WINDOW=vtkEGLRenderWindow.
"""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path.cwd()))
from lele import __version__
from lele.core import Frame, visible_bonds
from lele.periodic_geometry import periodic_bonds
from lele.renderer import MoleculeRenderer
from vtkmodules.util.numpy_support import vtk_to_numpy
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkRenderWindow, vtkWindowToImageFilter


def bond_digest():
    rng = np.random.default_rng(600)
    digest = hashlib.sha256()
    for i in range(100):
        cell = np.array([[8., 0., 0.], [rng.uniform(-4., 4.), 8., 0.], [0., rng.uniform(-4., 4.), 8.]])
        symbols = rng.choice(['H', 'C', 'N', 'O', 'Si'], 120).tolist()
        frame = Frame(symbols, rng.uniform(-.2, 1.2, (120, 3)) @ cell, cell, (True, True, i % 2 == 0))
        if i % 3 == 0:
            frame.bond_added = {(0, 3)}
        factor = .8 + i % 9 * .05
        graphs = visible_bonds(frame, factor), periodic_bonds(frame, factor)
        digest.update(json.dumps(graphs, default=int).encode())
    return digest.hexdigest()


def scene_digests():
    xyz = np.indices((6, 6, 5)).reshape(3, -1).T * 1.38
    frame = Frame(['C', 'N', 'O'] * 60, xyz, np.diag([8.28, 8.28, 6.9]), (True,) * 3)
    view = vtkRenderer()
    rw = vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(640, 480)
    rw.AddRenderer(view)
    draw = MoleculeRenderer(view)
    draw.options.axes_position = 'Off'
    view.GetActiveCamera().Azimuth(37.)
    view.GetActiveCamera().Elevation(21.)
    draw.selected = [4, 27]
    output = {}
    for style in ('Ball and stick', 'Wireframe', 'Sticks', 'Space filling'):
        draw.options.style = style
        draw.set_scene(frame, reset_camera=True)
        rw.Render()
        snapshot = vtkWindowToImageFilter()
        snapshot.SetInput(rw)
        snapshot.ReadFrontBufferOff()
        snapshot.Update()
        pixels = vtk_to_numpy(snapshot.GetOutput().GetPointData().GetScalars())
        assert pixels.shape == (640 * 480, 3) and np.count_nonzero(pixels != 255) > 100
        output[style] = hashlib.sha256(pixels.tobytes()).hexdigest()
    rw.Finalize()
    return output


if __name__ == '__main__':
    print(json.dumps(dict(version=__version__, graphs=bond_digest(), rgb=scene_digests())))
