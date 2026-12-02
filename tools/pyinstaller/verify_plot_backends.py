"""Check the embedded modules in a built LELE executable."""
import sys

from PyInstaller.archive.readers import CArchiveReader


def verify_plot_backends(executable):
    archive = CArchiveReader(executable)
    required = {'matplotlib.backends.backend_svg', 'matplotlib.backends.backend_pdf'}
    # PyInstaller 6 releases use different names for the embedded PYZ.
    for name in archive.toc:
        if name.lower().endswith('.pyz'):
            required.difference_update(archive.open_embedded_archive(name).toc)
    if required:
        raise SystemExit(f'{executable} is missing plot export modules: {", ".join(sorted(required))}')


if __name__ == '__main__':
    verify_plot_backends(sys.argv[1])
