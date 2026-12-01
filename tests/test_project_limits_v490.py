"""Load real, modest projects under small deterministic budgets."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pytest

from lele.project_file import load_project, save_project
from lele.project_limits import MIB, ProjectLoadBudget

LEGACY = Path(__file__).parent / 'fixtures/project_v440.lele'


def test_budget_depends_on_available_ram(monkeypatch):
    monkeypatch.setattr('lele.project_limits.available_bytes', lambda: 96 * MIB)
    assert ProjectLoadBudget().limit == 48 * MIB
    monkeypatch.setattr('lele.project_limits.available_bytes', lambda: None)
    assert ProjectLoadBudget().limit == 512 * MIB


def test_json_cumulative_arrays_with_shared_references(tmp_path):
    state = load_project(LEGACY)
    a = np.ones(580_000, np.uint8)
    state['extra'] = [a, a]
    path = save_project(tmp_path / 'study.lele', state)
    first, second = load_project(path, memory_budget=MIB)['extra']
    assert first is second
    state['extra'][1] = a.copy()
    save_project(path, state)
    with pytest.raises(ValueError, match='Project array.*memory budget'):
        load_project(path, memory_budget=MIB)
    copies = load_project(path, memory_budget=3 * MIB)['extra']
    assert copies[0] is not copies[1]


def test_record_limit_counts_utf8_bytes_before_attaching_state(tmp_path):
    state = load_project(LEGACY)
    state['description'] = '晶' * 6000
    path = save_project(tmp_path / 'notes.lele', state)
    with pytest.raises(ValueError, match='JSON record'):
        load_project(path, memory_budget=MIB // 2)
    assert load_project(path, memory_budget=MIB)['description'] == state['description']


def test_checks_array_byte_width_before_allocation():
    budget = ProjectLoadBudget(MIB)
    with pytest.raises(ValueError, match='Project array.*memory budget'):
        budget.array([240, 240], np.dtype('U8'))
    assert budget.remaining == MIB


def test_zip_manifest_and_total_uncompressed_size(tmp_path):
    with pytest.raises(ValueError, match='manifest'):
        load_project(LEGACY, memory_budget=128 * 1024)
    augmented = tmp_path / 'legacy.lele'
    with ZipFile(LEGACY) as source, ZipFile(augmented, 'w', ZIP_DEFLATED) as target:
        for name in source.namelist():
            target.writestr(name, source.read(name))
        target.writestr('notes.txt', 'x' * MIB)
    assert augmented.stat().st_size < 32 * 1024
    with pytest.raises(ValueError, match='Total uncompressed'):
        load_project(augmented, memory_budget=MIB)
    assert load_project(augmented, memory_budget=2 * MIB)['documents']
