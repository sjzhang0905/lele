"""Compile the native SVG sources. Inkscape is only needed by icon maintainers."""
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parents[1] / 'lele' / 'assets'
TILES = HERE.parent / 'pyinstaller' / 'start_menu' / 'LELEAssets'
SIZES = (16, 20, 24, 30, 32, 36, 40, 48, 60, 64, 72, 80, 96, 128, 256)


def render(svg, size, target):
    subprocess.run(['inkscape', str(HERE / (svg + '.svg')), '--export-type=png',
                    '--export-width', str(size), '--export-height', str(size),
                    '--export-filename', str(target)], check=True)
    data = target.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n' or struct.unpack('>II', data[16:24]) != (size, size):
        raise ValueError(f'Invalid resource: {target}')
    return data


def icon_directory(entries):
    # ICO entries and PE's group directory encode a side length of 256 as zero.
    records = bytearray(struct.pack('<HHH', 0, 1, len(entries)))
    offset = 6 + 16 * len(entries)
    for size, png in entries:
        records.extend(struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0,
                                   1, 32, len(png), offset))
        offset += len(png)
    return bytes(records) + b''.join(png for _, png in entries)


def main():
    TILES.mkdir(parents=True, exist_ok=True)
    for path in sorted(HERE.glob('caption_*.svg')):
        render(path.stem, 120, ASSETS / (path.stem + '.png'))
    render('lele_face', 96, ASSETS / 'lele_face.png')
    for size in (70, 150):
        render('lele_icon', size, TILES / f'Square{size}x{size}Logo.png')
    with TemporaryDirectory() as tmp:
        entries = []
        for size in SIZES:
            drawing = 'lele_face' if size <= 24 else 'lele_icon'
            png = render(drawing, size, Path(tmp) / f'{size}.png')
            entries.append((size, png))
        (ASSETS / 'lele_icon.png').write_bytes(entries[-1][1])
        (ASSETS / 'lele.ico').write_bytes(icon_directory(entries))


if __name__ == '__main__':
    main()
