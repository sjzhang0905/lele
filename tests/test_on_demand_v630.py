"""Deferred desktop parsing never loses analysis in a portable project."""
from unittest.mock import patch
import numpy as np
import pytest
from lele.deferred_analysis import materialize, pending
from lele.file_loading import load_for_view
from lele.formats import load_document
from lele.project_file import load_project, save_project
from test_projects_v230 import EXAMPLES, state_for
from test_orca_loading_v260 import make_orca
from test_periodic_fragment_ui_v171 import gui

@pytest.mark.parametrize('name', ['synthetic_properties.log', 'synthetic_orca_full_v190.out', 'synthetic_soc_v1100.out', 'synthetic_cp2k_v240.out'])
def test_lazy_matches_eager_and_keeps_project_portable(tmp_path, name):
    path = tmp_path / name
    path.write_bytes((EXAMPLES / name).read_bytes())
    eager = load_document(path)
    with patch('lele.gaussian_properties.read_gaussian_properties', side_effect=AssertionError), \
         patch('lele.gaussian_properties.read_orca_properties', side_effect=AssertionError), \
         patch('lele.orca_soc.read_soc', side_effect=AssertionError):
        doc = load_for_view(path)
    assert not (doc.dipoles or doc.soc_results or doc.electronic_spectra)
    assert len(doc.frames) == len(eager.frames)
    if eager.electronic_spectra:
        assert pending(doc, 'transitions')
    if eager.dipoles:
        assert pending(doc, 'dipole')
    if eager.soc_results:
        assert pending(doc, 'soc')
    project = tmp_path / 'portable.lele'
    save_project(project, state_for(doc))
    path.unlink()
    restored = load_project(project)['documents'][0]['document']
    assert not hasattr(restored, '_pending_analyses')
    assert len(restored.soc_results) == len(eager.soc_results)
    assert [len(s.transitions) for s in restored.electronic_spectra] == [len(s.transitions) for s in eager.electronic_spectra]
    np.testing.assert_allclose([d.vector for d in restored.dipoles], [d.vector for d in eager.dipoles])


def test_changed_output_not_mixed_with_old_trajectory(tmp_path):
    doc = load_for_view(make_orca(tmp_path/'md.out', 3))
    make_orca(doc.path, 6)
    with pytest.raises(ValueError, match='changed'):
        materialize(doc)
    assert pending(doc, 'dipole') and not doc.dipoles


def test_menu_loads_transitions_once(gui):
    w = gui.window
    doc = load_for_view(EXAMPLES / 'synthetic_properties.log')
    w._attach_loaded_document(doc)
    assert w.transition_action.isEnabled() and w.spectrum_action.isEnabled()
    assert not doc.electronic_spectra
    with patch.object(w, '_show_analysis_window') as show:
        w.transition_action.trigger()
        assert doc.electronic_spectra and show.called
        data = doc.electronic_spectra
        w.show_dipole()
        assert doc.electronic_spectra is data
        w.dipole_window.close()


def test_cp2k_tables_retain_native_geometry_and_aliases(tmp_path):
    from test_cp2k_v240 import HEADER, COORD, TD, ENERGY
    path = tmp_path / 'cp2k.out'
    path.write_text(HEADER+COORD+' Dipole moment [Debye]\n X=1.0 Y=2.0 Z=3.0\n'+TD+ENERGY)
    doc = load_for_view(path)
    assert pending(doc, 'dipole') and pending(doc, 'transitions')
    assert not doc.dipoles and not doc.electronic_spectra
    assert 'TDDFPT' in doc.calculation_results.jobs[0].tasks
    doc.frames[0].positions += 1
    materialize(doc)
    assert doc.dipoles is doc.calculation_results.dipoles
    assert doc.electronic_spectra is doc.calculation_results.spectra
    np.testing.assert_allclose(doc.dipoles[0].vector, [1,2,3])
    np.testing.assert_allclose(doc.dipoles[0].reference.positions, doc.frames[0].positions-1)
    assert len(doc.electronic_spectra[0].transitions)==2
    path.write_text(TD)
    assert load_for_view(path).electronic_spectra
