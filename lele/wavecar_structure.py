"""Attach a separately loaded geometry in the direct lattice basis of a WAVECAR."""
from dataclasses import replace
from pathlib import Path

import numpy as np


def matching_frame(wave, source):
    if not source.frames:
        raise ValueError('The selected file contains no atomic geometry.')
    frame = source.frames[-1].clone()
    cell = frame.cell
    if not frame.symbols or not any(frame.pbc) or np.linalg.matrix_rank(cell) != 3:
        raise ValueError('A periodic structure with a full three-vector cell is required.')
    # CIF readers may use a different Cartesian orientation for identical a, b, c.
    transform = np.linalg.solve(cell, wave.cell)
    u, _, vt = np.linalg.svd(transform)
    rotation = u @ vt
    if np.linalg.det(rotation) <= 0 or not np.allclose(cell @ rotation, wave.cell, atol=2.e-4, rtol=2.e-5):
        raise ValueError('The ordered lattice vectors must match WAVECAR up to a rigid rotation (check the cell and axis order).')
    fractional = np.linalg.solve(cell.T, frame.positions.T).T
    if not np.allclose(rotation, np.eye(3), atol=1.e-8):
        from .coordinate_reorientation import transform_complete_frame
        transform_complete_frame(frame, rotation.T, np.zeros(3))
    frame.positions = fractional @ wave.cell
    frame.cell = wave.cell.copy()
    frame.pbc = (True, True, True)
    frame.info['wavecar_structure_source'] = str(source.path)
    return frame


def associate(window, document, filename=None):
    from .dialog_policy import QFileDialog, QMessageBox
    from .formats import load_document
    from .operations import run_data_task, ui_busy
    from .output_text import LoadCancelled
    if ui_busy() or document.wavecar is None or window._document_index(document) is None:
        return False
    if filename is None:
        filename, _ = QFileDialog.getOpenFileName(window, 'Choose matching periodic structure',
            str(document.path.parent), 'All supported structures (*)')
    if not filename:
        return False
    path = Path(filename)
    if path.resolve() == document.path.resolve():
        QMessageBox.warning(window, 'WAVECAR geometry', 'Choose the structure for this WAVECAR.')
        return False
    try:
        frame = run_data_task(window,'Reading periodic structure',
                              lambda: matching_frame(document.wavecar, load_document(path)), cancellable=True)
    except LoadCancelled:
        return False
    except (OSError, ValueError, RuntimeError, IndexError, MemoryError) as exc:
        QMessageBox.warning(window, 'Cannot associate WAVECAR structure', str(exc))
        return False
    if window._document_index(document) is None:
        return False
    # Preserve a displayed reconstruction, edits and associations if replacing them
    # would lose scientific or user data. Both documents reuse the coefficient source.
    new = replace(document, frames=[frame], modified=False, annotations=[], volume=None, volumes=[],
                  note=document.note + f'\nAssociated geometry from {path.name} (last frame).')
    view = window._document_views[id(document)]
    if (document.modified or document.annotations or document.volume is not None
            or any((view.bands, view.cohp, view.dos))):
        window._attach_loaded_document(new)
    else:
        window._unload_document(document, replacement=new)
    window.statusBar().showMessage(f'WAVECAR geometry associated with {path.name} · {len(frame.symbols)} atoms.', 7000)
    return True
