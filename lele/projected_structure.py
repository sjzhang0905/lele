"""Stable POSCAR atom identities for linked electronic projections."""
from dataclasses import dataclass


@dataclass(eq=False)
class ProjectedStructure:
    data: object
    frame_index: int

    def mapping(self, frame):
        """Source order can be permuted or periodically wrapped, but geometry must match."""
        import numpy as np
        from .atom_indices import atom_mapping

        ref = self.data.frame
        if (frame is None or tuple(ref.pbc) != tuple(frame.pbc)
                or not np.allclose(ref.cell, frame.cell, atol=1.e-4, rtol=0)):
            return None
        indices = atom_mapping(ref, frame)
        if indices is None:
            return None
        delta = frame.positions[list(indices)] - ref.positions
        delta -= np.rint(delta @ np.linalg.inv(ref.cell)) @ ref.cell
        return indices if np.all(np.linalg.norm(delta, axis=1) <= 1.e-4) else None
