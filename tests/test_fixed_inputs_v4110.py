"""Read full inputs through the file opener and inspect the user's selection."""
import pytest

from lele.formats import load_document
from test_periodic_fragment_ui_v171 import gui


CP2K = '''&FORCE_EVAL
 &SUBSYS
  &CELL
   A 5 0 0
   B 1 6 0
   C 0 1 7
  &END CELL
  &COORD
   C 0 0 0
   C 1 2 3
   C 2 1 3
   C 3 1 2
  &END COORD
 &END SUBSYS
&END FORCE_EVAL
&MOTION
 &CONSTRAINT
  &FIXED_ATOMS
   COMPONENTS_TO_FIX XZ
   LIST 1 3
  &END
  &FIXED_ATOMS
   LIST 4
  &END
 &END
&END
'''
FDF = '''NumberOfAtoms 4
NumberOfSpecies 1
LatticeConstant 1.0 Ang
%block LatticeVectors
5 0 0
1 6 0
0 1 7
%endblock LatticeVectors
%block ChemicalSpeciesLabel
1 6 C
%endblock ChemicalSpeciesLabel
AtomicCoordinatesFormat Ang
%block AtomicCoordinatesAndAtomicSpecies
0 0 0 1
1 2 3 1
2 1 3 1
3 1 2 1
%endblock AtomicCoordinatesAndAtomicSpecies
%block Geometry.Constraints
atom 1 2 3 4
clear ALL
atom 1 3 0. 1.0D+00 0.  ! Cartesian Y only
atom 4
%endblock Geometry.Constraints
'''


@pytest.mark.parametrize('name,source,basis,expected', [
    ('surface.inp', CP2K, 'direct', ['FTF', 'TTT', 'FTF', 'FFF']),
    ('surface.fdf', FDF, 'cartesian', ['TFT', 'TTT', 'TFT', 'FFF']),
    ('all.fdf', FDF.split('clear ALL')[0]+'%endblock\n', 'cartesian', ['FFF']*4)])
def test_file_to_selection_flags(gui, tmp_path, name, source, basis, expected):
    path = tmp_path/name
    path.write_text(source)
    window = gui.window
    window._attach_loaded_document(load_document(path))
    gui.select(range(4))
    model = window.selection_panel.model
    assert model.fixed_basis == basis
    assert model.headers[-3:] == ['Free X', 'Free Y', 'Free Z']
    assert [''.join(model.data(model.index(i, j)) for j in range(model.columnCount()-3, model.columnCount()))
            for i in range(4)] == expected
