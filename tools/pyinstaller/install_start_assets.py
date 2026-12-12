"""Add Start assets next to the built EXE, outside PyInstaller's _internal."""
from pathlib import Path, PureWindowsPath
from shutil import copy2
import struct
import sys
from xml.etree import ElementTree

SOURCE = Path(__file__).resolve().with_name('start_menu')
REQUIRED = {16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 256}


def group_sizes(data):
    reserved, kind, count = struct.unpack_from('<HHH', data)
    if (reserved, kind) != (0, 1) or len(data) < 6 + 14 * count:
        raise ValueError('Invalid Windows group icon directory')
    return {(data[i] or 256) for i in range(6, 6 + 14 * count, 14)
            if data[i] == data[i+1]}


def verify_embedded_icon(exe):
    # pefile is provided by the Windows PyInstaller build environment.
    import pefile
    with pefile.PE(str(exe), fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_RESOURCE']])
        group = next(entry for entry in pe.DIRECTORY_ENTRY_RESOURCE.entries
                     if entry.id == pefile.RESOURCE_TYPE['RT_GROUP_ICON'])
        item = group.directory.entries[0].directory.entries[0].data.struct
        sizes = group_sizes(pe.get_data(item.OffsetToData, item.Size))
        missing = REQUIRED - sizes
        if missing:
            raise ValueError(f'LELE.exe lacks icon sizes {sorted(missing)}')


def install_tiles(exe):
    exe = Path(exe)
    if not exe.is_file() or exe.name.casefold() != 'lele.exe':
        raise FileNotFoundError('Expected a built LELE.exe')
    manifest = SOURCE / 'LELE.VisualElementsManifest.xml'
    elements = ElementTree.parse(manifest).find('VisualElements')
    for size in (70, 150):
        name = f'Square{size}x{size}Logo'
        rel = PureWindowsPath(elements.attrib[name])
        if rel.parts != ('LELEAssets', name + '.png'):
            raise ValueError(f'Unexpected tile path: {rel}')
        source = SOURCE.joinpath(*rel.parts)
        data = source.read_bytes()
        if data[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', data[16:24]) != (size, size):
            raise ValueError(f'Invalid tile resource: {rel}')
        target = exe.parent.joinpath(*rel.parts)
        target.parent.mkdir(exist_ok=True)
        copy2(source, target)
    copy2(manifest, exe.with_suffix('.VisualElementsManifest.xml'))


if __name__ == '__main__':
    verify_embedded_icon(sys.argv[1])
    install_tiles(sys.argv[1])
