"""Admission checks shared by the text and legacy ZIP project readers."""
import ast
import math
import struct
import sys
import zipfile

import numpy as np

from .grid_memory import available_bytes
from .output_text import check_load_cancelled

MIB = 1024 * 1024


class ProjectLoadBudget:
    def __init__(self, limit=None):
        if limit is None:
            available = available_bytes()
            limit = 512 * MIB if available is None else available // 2
        self.limit = max(0, int(limit))
        self.remaining = self.limit
        # JSON expands into Python objects before graph reconstruction. The
        # unspent half of system RAM is also needed by Qt, VTK and NumPy.
        self.record_limit = min(16 * MIB, self.limit // 32)
        self.manifest_limit = min(128 * MIB, self.limit // 32)

    def reserve(self, size, label):
        if size > self.remaining:
            raise ValueError(f'{label} exceeds the project memory budget '
                             f'({size:,} bytes requested, {self.remaining:,} bytes remaining).')
        self.remaining -= size

    def retain_json(self, value):
        # Count retained JSON metadata and its decoded counterpart. Streamed
        # value blocks are consumed immediately and never enter this traversal.
        def footprint(item):
            size = sys.getsizeof(item)
            if isinstance(item, dict):
                return size + sum(footprint(k) + footprint(v) for k, v in item.items())
            if isinstance(item, list):
                return size + sum(map(footprint, item))
            return size
        self.reserve(2 * footprint(value) + 256, 'Project metadata')

    def array(self, shape, dtype):
        if (dtype.hasobject or not isinstance(shape, (tuple, list)) or len(shape) > 64
                or any(type(n) is not int or not 0 <= n <= sys.maxsize for n in shape)):
            raise ValueError('Invalid project array dtype or shape.')
        count = math.prod(shape)
        # NumPy promotes unsized strings to one character when allocating.
        width = max(dtype.itemsize, 4 if dtype.kind == 'U' else 1)
        self.reserve(count * width, 'Project array')
        return count * dtype.itemsize

    def conversion(self, value, dtype, *, copy=False):
        """Reserve arrays allocated by scientific data classes on restoration."""
        if value is None:
            return
        if isinstance(value, np.ndarray) and value.dtype == dtype and not copy:
            return
        # A hand-edited project can use nested or shared JSON lists. Count
        # the logical elements before asking NumPy to materialize the array.
        sizes, pending = {}, set()
        def count(item):
            if isinstance(item, np.ndarray):
                return item.size
            if not isinstance(item, (list, tuple)):
                return 1
            key = id(item)
            if key in pending:
                raise ValueError('Cyclic numeric data in project.')
            if key not in sizes:
                pending.add(key)
                sizes[key] = sum(count(child) for child in item)
                pending.remove(key)
            return sizes[key]
        self.reserve(count(value) * dtype.itemsize, 'Restored project array')

    def archive_directory(self, stream):
        # ZipFile itself loads the entire central directory on construction.
        # Use its ZIP64-aware footer reader first, on the same file handle.
        footer = zipfile._EndRecData(stream)
        if footer is None:
            raise ValueError('Invalid project ZIP directory.')
        size = footer[zipfile._ECD_SIZE]
        entries = footer[zipfile._ECD_ENTRIES_TOTAL]
        if size > stream.seek(0, 2) or entries > size // zipfile.sizeCentralDir:
            raise ValueError('Invalid project ZIP directory size.')
        self.reserve(max(size * 12, entries * 768), 'Project ZIP directory')
        stream.seek(0)

    def archive_members(self, archive):
        members = archive.infolist()
        if len(archive.NameToInfo) != len(members):
            raise ValueError('Duplicate member names in project ZIP.')
        if sum(member.file_size for member in members) > self.limit:
            raise ValueError('Total uncompressed project ZIP size exceeds the memory budget.')
        manifest = archive.getinfo('manifest.json')
        if manifest.file_size > self.manifest_limit:
            raise ValueError('Project ZIP manifest exceeds the JSON size limit.')
        return manifest


def open_member(archive, member):
    # These are the formats emitted by LELE. Their readers can bound the
    # decompressor output per read even if a member's size is misreported.
    if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ValueError('Project ZIP members must use stored or deflate compression.')
    return archive.open(member)


def read_archive_array(stream, member_size, budget):
    version = np.lib.format.read_magic(stream)
    if version not in ((1, 0), (2, 0), (3, 0)):
        raise ValueError('Unsupported project NPY version.')
    field = '<H' if version == (1, 0) else '<I'
    prefix = stream.read(struct.calcsize(field))
    if len(prefix) != struct.calcsize(field):
        raise ValueError('Incomplete project NPY header.')
    length, = struct.unpack(field, prefix)
    if length > min(10000, member_size - stream.tell()):
        raise ValueError('Invalid project NPY header size.')
    header = ast.literal_eval(stream.read(length).decode('utf-8' if version == (3, 0) else 'latin1'))
    if not isinstance(header, dict) or type(header.get('fortran_order')) is not bool:
        raise ValueError('Invalid project NPY header.')
    dtype = np.lib.format.descr_to_dtype(header['descr'])
    shape = header['shape']
    size = budget.array(shape, dtype)
    if size != member_size - stream.tell():
        raise ValueError('Project NPY shape does not match its stored payload.')
    order = 'F' if header['fortran_order'] else 'C'
    if dtype.itemsize == 0:
        return np.zeros(shape, dtype=dtype, order=order)
    array = np.empty(shape, dtype=dtype, order=order)
    data = memoryview(array.ravel(order='K').view(np.uint8))
    offset = 0
    while offset < size:
        check_load_cancelled()
        count = stream.readinto(data[offset:min(offset + MIB, size)])
        if not count:
            raise ValueError('Incomplete project NPY data.')
        offset += count
    return array
