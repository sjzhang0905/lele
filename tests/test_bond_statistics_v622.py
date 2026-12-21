"""Selected atoms bound both ends of every displayed and exported distance."""
import csv
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from lele.atom_indices import reorder_atoms
from lele.bond_statistics import bond_sample
from lele.boundary_selection import AtomImage, _set_images
from lele.core import Frame
from test_periodic_fragment_ui_v171 import gui


def two_nickels():
    # Seven O within range of Ni #1, plus a separate Ni–O pair.
    return Frame(['Ni'] + ['O'] * 7 + ['Ni', 'O'],
                 [[0, 0, 0], [1.8, 0, 0], [-1.9, 0, 0], [0, 2, 0],
                  [0, -2.1, 0], [0, 0, 2.2], [0, 0, -2.3], [1, 1, 1],
                  [8, 0, 0], [10, 0, 0]],
                 bond_snapshot=frozenset([(0, j) for j in range(1, 8)] + [(8, 9)]))


@pytest.mark.parametrize('button', [0, 1])
def test_one_nickel_and_six_oxygens(gui, tmp_path, button):
    gui.attach(two_nickels())
    gui.select([5, 4, 1, 0, 6, 2, 3])
    dlg = gui.window.show_bond_statistics()
    gui.addCleanup(dlg.close)
    assert len(dlg.model.rows) == 8
    dlg.first.setCurrentText('Ni')
    dlg.second.setCurrentText('O')
    QTest.mouseClick(dlg.selection_buttons[button], Qt.MouseButton.LeftButton)
    gui.app.processEvents()
    assert all(spin.isReadOnly() for spin in dlg.atom_filters)
    assert [spin.text() for spin in dlg.atom_filters] == ['1 selected', '6 selected']
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(0, j) for j in range(1, 7)]
    assert dlg.summary.text().startswith('6 bonds') and 'Mean 2.05000' in dlg.summary.text()
    assert dlg.clear_filter.isVisible()
    dlg.select_pair(dlg.model.index(0, 0))
    assert gui.window.selection == [0, 1]
    dlg.bonded.setChecked(True)
    dlg.copy_summary()
    assert gui.app.clipboard().text().startswith('6 bonds')
    out = tmp_path / 'selected.csv'
    with patch('lele.bond_statistics_dialog.QFileDialog.getSaveFileName', return_value=(str(out), '')):
        dlg.export_button.click()
    with out.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert [(r['atom_1'], r['atom_2']) for r in rows] == [('1', str(j)) for j in range(2, 8)]
    dlg.high.setValue(2.05)
    dlg.refresh()
    assert len(dlg.model.rows) == 3
    dlg.high.setValue(3)
    dlg.first.setCurrentText('O')
    dlg.second.setCurrentText('Ni')
    dlg.refresh()
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(i, 0) for i in range(1, 7)]
    dlg.clear_filter.click()
    assert len(dlg.model.rows) == 8
    assert all(not spin.isReadOnly() and spin.text() == 'All of element' for spin in dlg.atom_filters)


def test_single_atom_and_multi_atom_filters_do_not_leak(gui):
    gui.attach(two_nickels())
    dlg = gui.window.show_bond_statistics()
    gui.addCleanup(dlg.close)
    gui.select([8])
    dlg.selection_buttons[0].click()
    assert dlg.atom_filters[0].value() == 9
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(8, 9)]
    gui.select([0, 1, 4])
    dlg.selection_buttons[1].click()
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(0, 1), (0, 4)]
    gui.select([1, 4])
    dlg.selection_buttons[0].click()
    assert not dlg.model.rows and not dlg.export_button.isEnabled()
    dlg.first.setCurrentText('O')
    dlg.refresh()
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(1, 4)]
    gui.select([])
    dlg.selection_buttons[1].click()
    assert not dlg.model.rows and 'Select atoms' in dlg.summary.text()
    assert not dlg.export_button.isEnabled()
    gui.select([0])
    dlg.selection_buttons[0].click()
    assert len(dlg.model.rows) == 7 and dlg.atom_filters[0].value() == 1
    gui.select([4])
    dlg.selection_buttons[1].click()
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(0, 4)]


def test_selection_follows_original_indices_but_rejects_another_document(gui):
    gui.attach(two_nickels())
    w = gui.window
    dlg = w.show_bond_statistics()
    gui.addCleanup(dlg.close)
    reorder_atoms(w.frame, list(reversed(range(10))))
    w._refresh_after_geometry_edit()
    gui.select([9, 8, 7])
    dlg.selection_buttons[1].click()
    assert [(i, j) for i, j, *_ in dlg.model.rows] == [(0, 1), (0, 2)]
    gui.attach(two_nickels())
    gui.select([0, 2, 3])
    dlg.selection_buttons[0].click()
    assert not dlg.model.rows and not dlg.export_button.isEnabled()


def test_boundary_picks_count_six_oxygen_images_and_no_unpicked_copies(gui):
    # Each oxygen site has two different neighbours of the central Ni.
    frame = Frame(['Ni', 'O', 'O', 'O'], [[0, 0, 0], [2, 0, 0], [0, 2, 0], [0, 0, 2]],
                  4 * np.eye(3), (True,) * 3)
    frame.periodic_bond_snapshot = tuple((0, j, shift) for j in range(1, 4)
                                        for shift in [(0, 0, 0), tuple(-np.eye(3, dtype=int)[j-1])])
    gui.attach(frame)
    w = gui.window
    dlg = w.show_bond_statistics()
    gui.addCleanup(dlg.close)
    picks = [AtomImage(0)] + [AtomImage(j, shift) for _, j, shift in frame.periodic_bond_snapshot]
    for count in (6, 5, 1):
        _set_images(w, picks[:count+1])
        dlg.selection_buttons[0].click()
        assert len(dlg.model.rows) == count
        assert {(j, s) for _, j, s, _ in dlg.model.rows} == {(p.index, p.shift) for p in picks[1:count+1]}
        assert dlg.atom_filters[1].text() == f'{count} selected'
        dlg.bonded.setChecked(True)
        dlg.refresh()
        assert len(dlg.model.rows) == count
        dlg.bonded.setChecked(False)
    assert bond_sample(frame, 'Ni', 'O', 0, 3, selected_images=[]) == []


def test_same_site_images_and_mixed_occupancy():
    frame = Frame(['Ni', 'O'], [[0, 0, 0], [1.5, 0, 0]], np.diag([3, 6, 7]), (True, False, False),
                  info={'site_occupancies': [{'Ni': .6, 'Co': .4}, {'O': 1.}]})
    picks = (AtomImage(0, (1, 0, 0)), AtomImage(1))
    assert bond_sample(frame, 'Co', 'O', 0, 4, selected_images=picks) == [(0, 1, (-1, 0, 0), 1.5)]
    same = (AtomImage(1), AtomImage(1, (1, 0, 0)))
    assert bond_sample(frame, 'O', 'O', 0, 4, selected_images=same) == [(1, 1, (-1, 0, 0), 3.)]
