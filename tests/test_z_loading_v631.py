"""6.3.1 desktop import, first-use resolution and source-independent projects."""
import time
from threading import Event
from unittest.mock import patch

import numpy as np
import pytest

from lele.core import Frame
from lele.deferred_analysis import pending, read_pending, commit, materialize
from lele.file_loading import load_for_view, early_structure
from lele.formats import load_document
from lele.project_file import load_project, save_project
from test_projects_v230 import EXAMPLES, state_for
from test_periodic_fragment_ui_v171 import gui
from test_cp2k_v240 import INPUT, HEADER, COORD, ENERGY
from test_multireference_ssneb_v560 import cas_log


def resolve(d, key):
    assert pending(d, key)
    data = read_pending(d, key)
    assert pending(d, key)
    commit(d, data)
    assert not pending(d, key)


def compare(a, b):
    assert a.format_name == b.format_name and len(a.frames) == len(b.frames)
    for x, y in zip(a.frames, b.frames):
        assert (x.symbols, x.energy_ev, x.pbc) == (y.symbols, y.energy_ev, y.pbc)
        np.testing.assert_allclose(x.positions, y.positions)
        np.testing.assert_allclose(x.cell, y.cell)
    x, y = a.calculation_results, b.calculation_results
    assert x.orbitals == y.orbitals
    assert [(s.frame_index, s.energy_ev, s.convergence) for s in x.steps] == [
        (s.frame_index, s.energy_ev, s.convergence) for s in y.steps]
    assert len(a.vibrations) == len(b.vibrations)
    for g, h in zip(a.vibrations, b.vibrations):
        assert len(g.modes) == len(h.modes)
        np.testing.assert_allclose(g.reference.positions, h.reference.positions)
        for m, n in zip(g.modes, h.modes):
            assert (m.number, m.frequency_cm1, m.ir_intensity, m.raman_activity, m.can_animate) == (
                n.number, n.frequency_cm1, n.ir_intensity, n.raman_activity, n.can_animate)
            np.testing.assert_array_equal(m.displacements, n.displacements)
    assert len(a.nmr_results) == len(b.nmr_results)
    for g, h in zip(a.nmr_results, b.nmr_results):
        assert g.frame_index == h.frame_index and len(g.nuclei) == len(h.nuclei)
        for m, n in zip(g.nuclei, h.nuclei):
            assert (m.number, m.symbol, m.shielding_ppm) == (n.number, n.symbol, n.shielding_ppm)
            np.testing.assert_array_equal(m.tensor, n.tensor)


@pytest.mark.parametrize('name,features', [
    ('synthetic_orca_full_v190.out', ('vectors', 'orbitals', 'properties')),
    ('synthetic_analysis_v180.log', ('orbitals',)),
    ('synthetic_opt_freq.log', ('vectors',)),
    ('synthetic_hessian_v1100.out', ('vectors',)),
    ('synthetic_vasp_v210.OUTCAR', ('vectors',)),
    ('synthetic_gxtb_v1110.out', ('orbitals',)),
    ('synthetic_xtb_v1110.out', ('orbitals',)),
    ('nmr_v350/synthetic_gaussian_nmr.log', ('nmr',)),
])
def test_portable_result_tables(tmp_path, name, features):
    source = EXAMPLES / name
    p = tmp_path / source.name
    p.write_bytes(source.read_bytes())
    eager = load_document(p)
    doc = load_for_view(p)
    assert all(pending(doc, key) for key in features)
    if 'vectors' in features:
        assert all(m.displacements is None for g in doc.vibrations for m in g.modes if m.frequency_cm1 != 0)
    if 'orbitals' in features:
        assert all(not s.channels for s in doc.calculation_results.orbitals)
    if 'nmr' in features:
        assert not doc.nmr_results
    project = tmp_path / 'saved.lele'
    save_project(project, state_for(doc))
    p.unlink()
    compare(doc, eager)
    restored = load_project(project)['documents'][0]['document']
    compare(restored, eager)
    assert not hasattr(restored, '_pending_analyses')


def md_output():
    def mo(spin, value):
        return (f' MO| EIGENVALUES AND OCCUPATION NUMBERS FOR K POINT 2 SPIN {spin}\n'
                f' MO| Index Eigenvalue [a.u.] Eigenvalue [eV] Occupation\n MO| 4 -.2 {value} 1\n MO| 5 .1 2.0 0\n\n')
    return (HEADER.replace('GEO_OPT', 'MD') + ' MD| Step number 2\n' + COORD +
            mo(1,-99) + mo(1,-4) + mo(2,-5) + ENERGY +
            ' ATOMIC FORCES in [a.u.]\n # Atom Kind Element X Y Z\n'
            ' 1 1 O 0.03 0.04 0\n 2 2 H 0.02 0.0 0\n SUM OF ATOMIC FORCES\n'
            ' MD| Temperature [K] 300.0\n PROGRAM ENDED AT\n')


def test_cp2k_concatenated_md_spin_and_step_indices(tmp_path):
    p = tmp_path / 'md.out'
    p.write_text(md_output()+md_output().replace('0.03 0.04', '0.14 0.48'))
    doc = load_for_view(p)
    assert len(doc.frames) == 2 and len(doc.calculation_results.orbitals) == 2
    assert not any('max_force' in s.convergence for s in doc.calculation_results.steps)
    resolve(doc, 'orbitals')
    assert pending(doc, 'forces')
    assert doc.calculation_results.orbitals[1].channels['k 2 / spin 1'][0].energy_ev == -4
    resolve(doc, 'forces')
    assert [s.convergence['max_force'][0] for s in doc.calculation_results.steps] == pytest.approx([.05, .5])
    compare(doc, load_document(p))


def test_no_inactive_specialty_parsers_or_data_loss(tmp_path):
    p = tmp_path / 'ordinary.out'
    p.write_text('O   R   C   A\nCARTESIAN COORDINATES (ANGSTROEM)\n---\nNi 0 0 0\n\nFINAL SINGLE POINT ENERGY -50\n')
    with patch('lele.orca_multireference.read_multireference_log', side_effect=AssertionError), \
         patch('lele.orca_neb.attach_neb', side_effect=AssertionError), \
         patch('lele.orca_goat.attach_goat', side_effect=AssertionError), \
         patch('lele.nmr_input.read_nmr_results', side_effect=AssertionError), \
         patch('lele.orca_vibrations.read_orca_vibrations', side_effect=AssertionError):
        doc = load_for_view(p)
    assert len(doc.frames) == 1
    p.write_text(cas_log())
    doc = load_for_view(p)
    assert not doc.multireference
    resolve(doc, 'multireference')
    assert doc.multireference and repr(doc.multireference) == repr(load_document(p).multireference)


def test_changed_source_keeps_unread_tables_and_resolved_cache(tmp_path):
    p = tmp_path / 'mixed.out'
    p.write_bytes((EXAMPLES / 'synthetic_orca_full_v190.out').read_bytes())
    doc = load_for_view(p)
    resolve(doc, 'orbitals')
    cached = doc.calculation_results.orbitals
    p.write_text('O   R   C   A\n')
    with pytest.raises(ValueError, match='changed'):
        materialize(doc)
    assert pending(doc, 'vectors') and doc.calculation_results.orbitals is cached


@pytest.mark.parametrize('name,text', [
    ('a.gjf', '#p b3lyp opt\n\nwater\n\n-1 2\nO -1 0 0 0\nH 0 1.1 0 0\n\n'),
    ('b.com', '#p b3lyp\n\natoms\n\n0 1\nH 0 0 0\nH 1 1 1\n\n'),
    ('c.inp', '! SP PBE\n%pal nprocs 4 end\n* xyz 0 1\nC 0 0 0\nO 0 0 1.2\n*\n'),
])
def test_cartesian_inputs_match_general_parser(tmp_path, name, text):
    p = tmp_path/name
    p.write_text(text)
    assert early_structure(p)
    with patch('lele.legacy_converter.read_structure', side_effect=AssertionError):
        fast = load_for_view(p)
    with patch('lele.cartesian_input.simple_molecule', return_value=None):
        normal = load_document(p)
    compare(fast, normal)
    assert fast.frames[0].info == normal.frames[0].info


def test_input_tree_reused_and_continuations_preserved(tmp_path):
    from lele.cp2k_input import input_tree
    p = tmp_path/'system.inp'
    p.write_text(INPUT.replace('PROJECT example','PROJECT "A#B ! C"')+
                 '&MOTION\n&CONSTRAINT\n&FIXED_ATOMS\n LIST 1 \\\n 2\n COMPONENTS_TO_FIX YZ\n&END\n&END\n&END\n')
    with patch('lele.cp2k_input.input_tree', wraps=input_tree) as tree:
        doc = load_for_view(p)
        assert tree.call_count == 1
    assert doc.frames[0].info['fixed_axes'] == [[False, True, True]]*2
    assert doc.frames[0].info['cp2k_project'] == 'A#B ! C'


def test_poscar_full_tail_and_cif_boundary(tmp_path):
    from lele.simple_cif import _has_aliases
    p = tmp_path/'POSCAR'
    geometry = 'C\n1\n5 0 0\n0 5 0\n0 0 5\nC\n1\nSelective dynamics\nDirect\n0.5 0 0 F T T\n'
    p.write_text(geometry)
    with patch('lele.vasp_volume_detection.has_vasp_volume_data', side_effect=AssertionError):
        f = load_for_view(p).frames[0]
    assert f.info['fixed_axes'] == [[True,False,False]]
    p.write_text(geometry+'\n2 2 2\n1 2 3 4 5\n6 7 8\n')
    assert load_document(p).volume.data.shape == (2, 2, 2)
    frac = np.indices([8]*3).reshape(3,-1).T/8.
    assert not _has_aliases(frac)
    frac[-1] = [.9995, .0004, 0]
    assert _has_aliases(frac)


def test_hidden_tabs_and_contact_cache(gui):
    w = gui.window
    assert not hasattr(w, '_dipole_panel') and not hasattr(w, '_boundary_panel')
    with patch('lele.frame_information.frame_details', side_effect=AssertionError), \
         patch.object(w._atom_panel, 'set_frame', side_effect=AssertionError):
        gui.attach(Frame(['H']*2, [[0.,0,0],[.3,0,0]]))
    w.sidebar_tabs.setCurrentWidget(w._atom_panel)
    assert len(w._atom_panel._items) == 2
    w.tabs.setCurrentWidget(w.info_view)
    assert 'Atoms: 2' in w.info_view.toPlainText()
    w.bottom_control_tabs.setCurrentWidget(w._boundary_page)
    assert hasattr(w, '_boundary_panel')
    with patch('lele.short_contacts_dialog.short_contact_details', side_effect=AssertionError):
        dialog = w.show_short_contacts()
        assert len(dialog.contacts) == 1
        dialog.close()


def test_rapid_playback_discards_late_contacts(gui):
    from lele.contact_cache import short_contact_details
    started, resume = Event(), Event()
    def slow(frame, threshold):
        started.set()
        assert resume.wait(10)
        return short_contact_details(frame, threshold)

    first = Frame(['C']*96, np.arange(288.).reshape(-1,3))
    first.positions[1] = first.positions[0]+.1
    second = first.clone()
    second.positions[1] += 2.
    w = gui.window
    with patch('lele.contact_cache.short_contact_details', side_effect=slow):
        try:
            gui.attach(first, second_frame=second)
            gui.app.processEvents()
            assert started.wait(3)
            w.change_frame(1)
        finally:
            resume.set()
        until = time.monotonic()+5
        while w.short_contacts_button.text().endswith('…') and time.monotonic() < until:
            gui.app.processEvents()
            time.sleep(.01)
        assert w.short_contacts_button.text() == 'Short contacts 0'
    w.frame.positions[1] = w.frame.positions[0]+.1
    w._refresh_info()
    assert len(w.show_short_contacts().contacts) == 1
    for dialog in list(w._analysis_windows):
        dialog.close()


def test_ui_loads_only_selected_data(gui):
    w = gui.window
    d = load_for_view(EXAMPLES/'synthetic_orca_full_v190.out')
    w._attach_loaded_document(d)
    assert w.orbital_action.isEnabled() and pending(d, 'vectors')
    with patch.object(w, '_show_analysis_window') as show:
        w.orbital_action.trigger()
        assert show.called and not pending(d, 'orbitals') and pending(d, 'vectors')
        assert pending(d, 'properties')
    ref = w._vibration_tree_items[w.current_doc, 0, 0]
    assert 'cm⁻¹' in ref.text()
    w.files_tree.setCurrentItem(ref)
    w.stop_vibration()
    assert not pending(d, 'vectors') and pending(d, 'properties')
    assert any(m.can_animate for m in d.vibrations[0].modes)


@pytest.mark.parametrize('engine', ['molden', 'qe'])
def test_reference_modes_delayed_until_needed(tmp_path, engine):
    if engine == 'molden':
        from test_molden_and_legend_v280 import MOLDEN
        path = tmp_path/'vibrations.mol'
        path.write_text(MOLDEN)
    else:
        from test_qe_v2100 import modes_text, qe_text
        path = tmp_path/'phonons.out'
        head = ''.join(qe_text(1)).split('!')[0].replace('Program PWSCF','Program PHONON')
        modes = modes_text().replace(' )\n', ' )\n ( 0 0 0 0 0 0 )\n')
        path.write_text(head+modes+'\nJOB DONE.\n')
    d = load_for_view(path)
    expected = load_document(path)
    assert pending(d, 'vectors')
    assert d.frames and d.vibrations and all(m.displacements is None for a in d.vibrations for m in a.modes)
    resolve(d, 'vectors')
    assert any(m.can_animate for a in d.vibrations for m in a.modes)
    compare(d, expected)
    if engine == 'qe':
        ref = expected.calculation_results.phonon_sets[0].modes[0]
        actual = d.calculation_results.phonon_sets[0].modes[0]
        np.testing.assert_array_equal(actual.imaginary_displacements, ref.imaginary_displacements)
    else:
        assert d.note == expected.note


def test_nmr_uses_original_coordinates_and_read_once(gui):
    w = gui.window
    source = EXAMPLES / 'nmr_v350/synthetic_gaussian_nmr.log'
    d = load_for_view(source)
    w._attach_loaded_document(d)
    assert pending(d, 'nmr') and w.nmr_action.isEnabled()
    ref = load_document(source).nmr_results[0].reference
    for f in d.frames:
        f.positions += 7.
    with patch.object(w, '_show_analysis_window') as show:
        w.nmr_action.trigger()
        assert show.called and not pending(d, 'nmr')
        np.testing.assert_allclose(d.nmr_results[0].reference.positions, ref.positions)
        with patch('lele.nmr_input.read_nmr_results', side_effect=AssertionError):
            w.nmr_action.trigger()


@pytest.mark.parametrize('action', ['show_calculation_overview', 'show_energy_curve'])
def test_md_force_actions_resolve_once(tmp_path, gui, action):
    w = gui.window
    path = tmp_path/'md.out'
    path.write_text(md_output())
    d = load_for_view(path)
    w._attach_loaded_document(d)
    with patch.object(w, '_show_analysis_window') as show:
        getattr(w, action)()
        assert show.called and not pending(d, 'forces') and pending(d, 'orbitals')
        with patch('lele.deferred_tables.force_tables', side_effect=AssertionError):
            getattr(w, action)()


def test_cancelled_orbital_table_is_atomic():
    from lele.output_text import LoadCancelled, output_read_session
    d = load_for_view(EXAMPLES/'synthetic_orca_full_v190.out')
    with pytest.raises(LoadCancelled), output_read_session(cancelled=lambda: True):
        read_pending(d, 'orbitals')
    assert pending(d, 'orbitals') and all(not s.channels for s in d.calculation_results.orbitals)
    resolve(d, 'orbitals')
    assert any(s.channels for s in d.calculation_results.orbitals)
