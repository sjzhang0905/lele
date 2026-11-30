"""Fixed-width VASP difference grids through detection, reading and the Field UI."""
from io import StringIO
from math import prod

import numpy as np
import pytest

from lele import volumetric_input as reader
from lele.formats import load_document
from lele.vasp_volume_detection import has_vasp_volume_data
from test_drop_loading_v357 import drop
from test_large_files_v250 import wait_until
from test_periodic_fragment_ui_v171 import gui
from test_vasp_grid_streaming_v352 import HEADER


@pytest.mark.parametrize('shape', [(2, 2, 2), (3, 5, 7)])
@pytest.mark.parametrize('chunk', [13, 1024 * 1024])
def test_packed_grid_detected_by_content_and_channels_match(tmp_path, monkeypatch, shape, chunk):
    monkeypatch.setattr(reader, '_FIELD_CHUNK_CHARS', chunk)
    tokens = ['-0.12500000000E+01', '-0.50000000000E-03',
              '+0.25000000000D+00', ' 0.40000000000d-02', '-0.75000000000E+00']
    values = [tokens[i % len(tokens)] for i in range(prod(shape))]
    expected = np.array([-1.25, -.0005, .25, .004, -.75], dtype=np.float32)
    expected = np.resize(expected, len(values)).reshape(shape, order='F') / 24
    dimensions = ' '.join(map(str, shape)) + '\n'
    rows = ''.join(''.join(values[i:i+5]) + '\n' for i in range(0, len(values), 5))
    augmentation = 'augmentation occupancies 1 2\n-0.5D-02+0.7D+00\n'
    path = tmp_path / 'density_difference.dat'
    text = HEADER + dimensions + rows + augmentation + dimensions + rows.rstrip()
    path.write_bytes(text.replace('\n', '\r\n').encode('ascii'))
    assert has_vasp_volume_data(path)
    doc = load_document(path)
    assert len(doc.volumes) == 2, doc.note
    for field in doc.volumes:
        np.testing.assert_array_equal(field.data, expected)


def test_long_packed_row_streams_in_bounded_chunks(monkeypatch):
    monkeypatch.setattr(reader, '_FIELD_CHUNK_CHARS', 64)
    stream = reader._FieldStream(StringIO('-0.25E+00' * 2000 + '\n2 2 2\n'))
    first = stream.numeric_chunk(64)
    assert 0 < len(first) <= 64
    stream.unread(first)
    np.testing.assert_array_equal(reader._array(stream, 2000, 'packed field'), -.25)
    assert reader._next_grid(stream) == (2, 2, 2)


@pytest.mark.parametrize('last,reason', [
    ('', 'expected 8 values, found 7'),
    ('-0.25+0.50', 'Too many values'),
    ('-0.25oops', 'Invalid numeric value'),
    ('-0.25E--04', 'Invalid numeric value'),
])
def test_incomplete_or_malformed_packed_grid_keeps_geometry(tmp_path, last, reason):
    path = tmp_path / 'CHGCAR(2)'
    path.write_text(HEADER + '2 2 2\n' + '-0.25E+00' * 7 + last)
    doc = load_document(path)
    assert doc.frames[0].symbols == ['H']
    assert doc.volume is None and not doc.volumes
    assert reason in doc.note


def test_dragged_weak_difference_responds_to_apply_and_explains_truncation(gui, tmp_path):
    window = gui.window
    window._backend_state = 'ready'
    path = tmp_path / 'CHGCAR(2)'
    row = '-0.60000000000E-02-0.20000000000E-02+0.20000000000E-02+0.60000000000E-02\n'
    path.write_text(HEADER + '4 4 4\n' + row * 16)
    mime, event = drop([path])
    window.dropEvent(event)
    assert event.isAccepted()
    wait_until(gui, lambda: window.doc.path == path)
    assert window.field_combo.count() == 1
    assert window.field_signs.currentText() == 'Both'
    assert 0 < window.iso_spin.value() < .006 / 24
    assert 'Range' in window.field_note.text()

    def bounds_at(level):
        window.iso_spin.lineEdit().setText(level)
        window.iso_apply_button.click()
        assert window.render_options.volume_iso == pytest.approx(float(level))
        actors = window.renderer.field_actors
        assert len(actors) == 2
        meshes = [actor.GetMapper().GetInput() for actor in actors]
        assert all(mesh.GetNumberOfCells() for mesh in meshes)
        return [mesh.GetBounds() for mesh in meshes]

    first = bounds_at('5e-5')
    second = bounds_at('1e-4')
    assert all(not np.allclose(a, b) for a, b in zip(first, second, strict=True))

    short = tmp_path / 'CHGCAR-short'
    short.write_text(HEADER + '4 4 4\n' + row * 15)
    mime, event = drop([short])
    window.dropEvent(event)
    wait_until(gui, lambda: window.doc.path == short)
    assert window.field_combo.count() == 0 and window.doc.volume is None
    assert 'expected 64 values, found 60' in window.field_note.text()
