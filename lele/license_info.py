"""Attribution and offline notices. Reading these does not import scientific packages."""
from dataclasses import dataclass
from importlib import metadata, resources
from pathlib import PurePosixPath

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name


@dataclass(frozen=True)
class Dependency:
    name: str
    license: str
    purpose: str
    url: str


QT_TERMS = 'Qt for Python open-source or commercial terms. Qt modules and bundled components have individual notices.'
QT_URL = 'https://doc.qt.io/qtforpython-6/licenses.html'
DIRECT_DEPENDENCIES = (
    Dependency('ase', 'LGPL-2.1-or-later', 'Atomic structures, chemical elements, units and file I/O.',
               'https://docs.ase-lib.org/'),
    Dependency('numpy', 'BSD-3-Clause', 'Array operations and Fourier transforms.',
               'https://numpy.org/doc/stable/license.html'),
    Dependency('scipy', 'BSD-3-Clause', 'Spatial searches, convex hulls and numerical routines.',
               'https://github.com/scipy/scipy/blob/main/LICENSE.txt'),
    Dependency('PySide6', QT_TERMS, 'Python bindings for the Qt desktop interface.', QT_URL),
    Dependency('PySide6_Essentials', QT_TERMS, 'Core Qt libraries and widgets.', QT_URL),
    Dependency('PySide6_Addons', QT_TERMS, 'Additional Qt libraries supplied with PySide6.', QT_URL),
    Dependency('shiboken6', QT_TERMS, 'Binding runtime used by PySide6.', QT_URL),
    Dependency('spglib', 'BSD-3-Clause', 'Crystal symmetry and primitive/conventional cell conversion.',
               'https://spglib.readthedocs.io/en/stable/'),
    Dependency('vtk', 'BSD-3-Clause', '3D rendering, picking, contouring and mesh filters.',
               'https://vtk.org/about/'),
    Dependency('matplotlib', 'Matplotlib license (PSF-based)', 'Scientific plots and vector export.',
               'https://matplotlib.org/stable/project/license.html'),
    Dependency('packaging', 'Apache-2.0 OR BSD-2-Clause', 'Evaluate which runtime dependencies apply to this installation.',
               'https://packaging.pypa.io/en/stable/'),
    Dependency('Pillow', 'PIL/Pillow license', 'Raster images and animated GIFs.',
               'https://pillow.readthedocs.io/en/stable/about.html'),
)


def _runtime_dependencies():
    """Include active runtime requirements of the versions in this installation."""
    packages = list(DIRECT_DEPENDENCIES)
    seen = {canonicalize_name(dep.name) for dep in packages}
    for parent in packages:
        try:
            requirements = metadata.requires(parent.name) or ()
        except metadata.PackageNotFoundError:
            continue
        for value in requirements:
            req = Requirement(value)
            key = canonicalize_name(req.name)
            if key in seen or (req.marker is not None and not req.marker.evaluate({'extra': ''})):
                continue
            try:
                info = metadata.metadata(req.name)
            except metadata.PackageNotFoundError:
                continue
            seen.add(key)
            name = info['Name'] or req.name
            if key.startswith('pyside6-'):
                terms, url = QT_TERMS, QT_URL
            else:
                terms = info.get('License-Expression') or 'See the installed distribution notices.'
                url = f'https://pypi.org/project/{key}/'
            packages.append(Dependency(name, terms, f'Runtime dependency of {parent.name}.', url))
    return tuple(packages)


DEPENDENCIES = _runtime_dependencies()
DISTRIBUTION_NAMES = tuple(dependency.name for dependency in DIRECT_DEPENDENCIES)


def bundled_notice(name):
    return resources.files('lele').joinpath('assets', 'licenses', name).read_text(encoding='utf-8')


def installed_terms(dependency):
    """Read metadata from the installed version, including notices bundled in its wheel."""
    try:
        dist = metadata.distribution(dependency.name)
    except metadata.PackageNotFoundError:
        return None, '', []
    info = dist.metadata
    expression = info.get('License-Expression') or ''
    # Older Qt wheels publish an SPDX expression in the free-text field.
    if not expression and dependency.url == QT_URL:
        expression = info.get('License', '')
    notices = []
    declared = info.get_all('License-File', [])
    paths = []
    for name in declared:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts:
            continue
        paths.extend((f'licenses/{path}', str(path)))
    paths.extend(('LICENSE', 'LICENSE.txt', 'COPYING', 'NOTICE'))
    for path in dict.fromkeys(paths):
        try:
            content = dist.read_text(path)
        except (OSError, UnicodeError):
            continue
        if content and content.strip() and content not in notices:
            notices.append(content)
    if not notices and dependency.url != QT_URL:
        text = info.get('License', '')
        if '\n' in text:
            notices.append(text)
    return dist.version, expression, notices


ALGORITHMS = (
    ('Work function', 'LELE calculates planar means and estimates a vacuum reference. '
     'Its automatic range selection follows the supplied plot_wf.py method. '
     'VASP describes the interpretation and limitations of slab potentials.',
     'https://vasp.at/wiki/Computing_the_Workfunction'),
    ('Welcome music', '波来岛PineNana《最好的朋友》 is an optional user-supplied recording. '
     'The LELE MIT license does not cover the recording.',
     'https://github.com/sjzhang0905/lele/blob/main/SOURCE_NOTICE.md'),
    ('Powder X-ray diffraction', 'The diffraction calculation is implemented in LELE. The bundled neutral-atom '
     'scattering coefficients come from pymatgen under MIT. Its copyright and permission notice appears below.',
     'https://pymatgen.org/'),
    ('Simulated STM', 'LELE implements constant-height and constant-current partial-density imaging under MIT. '
     'The behavior of p4vasp was a reference for this implementation.', 'https://github.com/orest-d/p4vasp'),
    ('Isosurfaces and field sections', 'VTK contour filters extract surfaces and lines from scalar fields '
     'under VTK’s BSD-3-Clause license.', 'https://vtk.org/about/'),
    ('Crystal cell conversion', 'spglib (BSD-3-Clause) identifies symmetry and gives the primitive or '
     'conventional lattice. LELE searches integer lattice vectors for orthogonal cells and uses ASE '
     'to build the resulting supercell.', 'https://spglib.readthedocs.io/en/stable/'),
    ('Periodic neighbors and coordination polyhedra', 'LELE uses SciPy’s cKDTree and ConvexHull. '
     'SciPy’s distribution includes separate notices for bundled components such as Qhull.',
     'https://github.com/scipy/scipy/blob/main/LICENSE.txt'),
    ('WAVECAR reconstruction', 'LELE reads the plane-wave coefficients and reconstructs the real-space grid '
     'with NumPy’s inverse FFT. NumPy’s distribution includes its bundled component notices.',
     'https://numpy.org/doc/stable/license.html'),
    ('ChemStructConverter', 'The bundled structure-conversion backend retains the ChemStructConverter name '
     'and its applicable notices. The project distribution records its provenance in SOURCE_NOTICE.md.',
     'https://github.com/sjzhang0905/lele/blob/main/SOURCE_NOTICE.md'),
    ('Chemcraft and VESTA display data', 'Ordinary-bond limits and the GaussView-style palette use numeric '
     'values from Chemcraft b816bt. Space-filling radii use the VESTA 3.5.8 tables. The project records '
     'the source versions and extraction method. A separate redistribution license for the source tables '
     'is not recorded.', 'https://github.com/sjzhang0905/lele/blob/main/docs/display_reference_data.md'),

)
