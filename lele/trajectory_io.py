"""Streaming XYZ blocks shared by native long-trajectory readers."""
from itertools import islice
from functools import lru_cache
import re
import numpy as np
from ase.data import atomic_numbers
from .output_text import open_output_text, check_load_cancelled, load_progress


class IncompleteXYZ(ValueError):
    pass


class TruncatedXYZ(IncompleteXYZ):
    """The file ended before the final declared frame was complete."""


class NotPlainXYZ(ValueError):
    """The full ASE extended-XYZ reader is needed for this file."""


class FrameLimitExceeded(ValueError):
    """Only used for an explicitly requested programmatic limit."""


def numeric_array(rows):
    """Convert a coordinate/force block once, retaining Fortran D exponents."""
    try:
        return np.asarray(rows, dtype=float)
    except ValueError:
        return np.asarray([[x.replace('D', 'E').replace('d', 'e') for x in row]
                           for row in rows], dtype=float)


# Structured loadtxt parses normal XYZ atom rows in C without allocating a
# Python string for every coordinate. Object strings preserve the complete
# symbol token, so malformed labels cannot be truncated to valid elements.
_SYMBOL_CODES = {ord(s[0])*256 + (ord(s[1]) if len(s) > 1 else 0): s for s in atomic_numbers}
_XYZ_DTYPE = np.dtype([('symbol', object), ('position', float, (3,))])
_TEXT_CHUNK = 256 * 1024


@lru_cache(maxsize=32)
def _line_block(count):
    return re.compile(r'(?:[^\n]*\n){' + str(count) + '}')


class CoordinateBlocks:
    """Pass contiguous decoded XYZ or XDATCAR coordinates to the native reader."""
    def __init__(self, stream):
        self.stream = stream
        self.text = ''
        self.start = 0
        self.at_eof = False
        self._last_table = (0, 0)

    def readline(self):
        return self.read_lines(1)

    def read_table(self, count, *, labeled):
        """Try the preceding block length, advancing only after a complete parse.

        The native reader consumes exactly count rows and the entire string.
        Newlines, whitespace, and species widths may all change between frames.
        On a miss leave the cursor untouched and find the actual row boundaries.
        """
        from ._cube_native import coordinate_array
        previous, size = self._last_table
        end = self.start + size
        if (previous == count and 24 <= count <= 1024 and size and end <= len(self.text)
                and self.text[end - 1] == '\n'):
            check_load_cancelled()
            block = self.text[self.start:end]
            native = coordinate_array(block, labeled=labeled, count=count)
            if native is not None:
                self.start = end
                return block, native
        block = self.read_lines(count)
        self._last_table = (count, len(block))
        # Do not allocate from an untrusted atom count in a truncated file.
        if self.at_eof and block.count('\n') + int(bool(block) and not block.endswith('\n')) != count:
            return block, None
        native = coordinate_array(block, labeled=labeled, count=count) if count >= 24 else None
        return block, native

    def read_lines(self, count):
        pieces = []
        while count > 0:
            check_load_cancelled()
            if self.start == len(self.text):
                self.text = self.stream.read(_TEXT_CHUNK)
                self.start = 0
                if not self.text:
                    self.at_eof = True
                    break
            batch = min(count, 1024)
            if batch == 1:
                end = self.text.find('\n', self.start) + 1
            else:
                match = _line_block(batch).match(self.text, self.start)
                end = match.end() if match else 0
            if end:
                pieces.append(self.text[self.start:end])
                self.start = end
                count -= batch
            else:
                # A line may continue in the next chunk, including a long comment.
                tail = self.text[self.start:]
                pieces.append(tail)
                count -= tail.count('\n')
                self.start = len(self.text)
        return ''.join(pieces)


def coordinate_lines(stream, count):
    """Read a bounded frame in C-backed iterator batches, keeping cancellation."""
    rows = []
    for start in range(0, count, 1024):
        check_load_cancelled()
        chunk = list(islice(stream, min(1024, count-start)))
        rows.extend(chunk)
        if len(chunk) < min(1024, count-start):
            break
    return rows


def _xyz_coordinates(rows, count, source, plain, previous=None, *, native=None):
    block = isinstance(rows, str)
    if not block and len(rows) != count:
        raise TruncatedXYZ(f'Incomplete XYZ coordinates at line {source}')
    # Tiny frames are cheaper through the straightforward reader. The slow
    # path also retains precise legacy errors and Fortran-D support.
    if count >= 24:
        from ._cube_native import coordinate_array
        if not block:
            native = coordinate_array(rows, labeled=True)
        if native is not None:
            positions, codes = native
            key = codes.tobytes()
            if previous and previous[0] == key:
                return list(previous[1]), positions
            try:
                labels = [_SYMBOL_CODES[v] for v in codes.tolist()]
            except KeyError:
                pass  # Let the normal reader report the exact source line.
            else:
                if previous is not None:
                    previous[:] = [key, tuple(labels)]
                return labels, positions
    if block:
        # Keep the line-based validation and diagnostics for nonstandard data.
        rows = rows.split('\n') if rows else []
        if rows and rows[-1] == '':
            rows.pop()
        if len(rows) != count:
            raise TruncatedXYZ(f'Incomplete XYZ coordinates at line {source}')
    if count >= 24:
        try:
            values = np.loadtxt(rows, dtype=_XYZ_DTYPE, comments=None, ndmin=1, encoding=None,
                                usecols=None if plain else (0, 1, 2, 3))
            symbols = values['symbol'].tolist()
            if len(values) == count and set(symbols).issubset(atomic_numbers):
                return symbols, values['position'].copy()
        except ValueError:
            pass
    symbols, coordinates = [], []
    for index, raw in enumerate(rows):
        if index % 1024 == 0:
            check_load_cancelled()
        fields = raw.split()
        if len(fields) < 4:
            raise IncompleteXYZ(f'Incomplete XYZ coordinates at line {source}')
        if plain and (len(fields) != 4 or fields[0] not in atomic_numbers):
            raise NotPlainXYZ('Extended XYZ atom fields require ASE')
        if fields[0] not in atomic_numbers:
            raise IncompleteXYZ(f'Unknown XYZ element at line {source+2+index}')
        symbols.append(fields[0])
        coordinates.append(fields[1:4])
    return symbols, numeric_array(coordinates)


def xyz_blocks(path, *, plain=False):
    """Yield complete blocks in one pass, converting coordinate arrays in C.

    Keep only one block of source text at a time. Extended-XYZ metadata and
    additional columns always go through ASE rather than being discarded.
    """
    from pathlib import Path
    size = Path(path).stat().st_size
    progress = load_progress('XYZ: reading coordinate frames', size)
    previous = []
    with open_output_text(path) as stream:
        from .trajectory_storage import MIN_SOURCE_BYTES
        blocks = CoordinateBlocks(stream) if size >= MIN_SOURCE_BYTES else None
        readline = blocks.readline if blocks else stream.readline
        line_number = 0
        while True:
            check_load_cancelled()
            raw = readline()
            if not raw:
                progress(size)
                return
            line_number += 1
            if not raw.strip():
                continue
            source = line_number
            try:
                count = int(raw.strip())
            except ValueError:
                raise ValueError(f'Invalid XYZ atom count at line {source}') from None
            if count <= 0:
                raise IncompleteXYZ(f'Incomplete XYZ frame at line {source}')
            raw = readline()
            if not raw:
                raise TruncatedXYZ(f'Incomplete XYZ comment at line {source+1}')
            line_number += 1
            comment = raw.rstrip('\r\n')
            if plain and '=' in comment:
                raise NotPlainXYZ('Extended XYZ metadata requires ASE')
            if blocks:
                rows, native = blocks.read_table(count, labeled=True)
            else:
                rows, native = coordinate_lines(stream, count), None
            symbols, positions = _xyz_coordinates(rows, count, source, plain, previous, native=native)
            line_number += count
            progress(min(max(0, size-1), stream.buffer.tell()))
            yield source, comment, symbols, positions


def _plain_xyz_info(comment):
    # Plain filenames, blank lines, Unicode text and punctuation are frequent
    # titles. With no assignment or quoting ASE treats each token as a flag,
    # including an empty key for a blank comment. Keep escaped/reserved
    # values on the reference path.
    if not any(c in comment for c in ('=', "'", '"', '\\', '{', '[')):
        words = comment.split() or ['']
        if not any(w.lower() in ('uid', 'lattice', 'virial', 'stress') for w in words):
            return dict.fromkeys(words, 'True')
    from ase.io.extxyz import key_val_str_to_dict
    return {str(k): str(v)[:180] for k, v in key_val_str_to_dict(comment).items()
            if isinstance(v, (str, int, float, bool))}


def read_plain_xyz(path, max_frames=None):
    from .core import Frame
    frames = []
    from .trajectory_storage import trajectory_store
    with trajectory_store(path) as store:
        for _, comment, symbols, positions in xyz_blocks(path, plain=True):
            if max_frames is not None and len(frames) >= max_frames:
                raise FrameLimitExceeded(f'Trajectory exceeds {max_frames} frames')
            info = _plain_xyz_info(comment)
            frames.append(Frame(symbols, positions, info=info))
            store.append(frames[-1])
        store.finish(editable=False)
    return frames
