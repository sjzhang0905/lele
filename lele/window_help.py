"""In-app guide to the workspace and shortcuts."""
from PySide6.QtWidgets import QVBoxLayout, QPlainTextEdit, QPushButton
from .dialog_policy import QDialog, show_dialog
from . import APP_TITLE, APP_FULL_NAME


def help_dialog(w):
    existing = getattr(w, '_help_window', None)
    if existing is not None:
        show_dialog(existing)
        return existing
    text = (
        APP_FULL_NAME + '\n\n'
        'Help > Citation shows the LELE reference and lets you copy it or open the project DOI.\n'
        'Help > Link opens the periodic table, unit converter, GitHub repository, manual or scientific computing services in your browser.\n'
        'File > Open accepts structures, calculations and .lele projects. Ctrl+Alt+O filters projects.\n'
        'Analysis > Excited-state transitions exports raw tables for the selected calculation or all calculations.\n'
        'Data contains loaded files, trajectories, vibration modes and energy, geometry and scan curves.\n'
        'Atoms controls individual sites. Style sets the whole structure. Field holds grids, slices and orbitals.\n'
        'Geometry includes adjustable random displacement. Ctrl+Shift+A opens Add atom.\n'
        'Alt + the underlined letter opens a menu or tab. Alt+P selects the Appearance tab next to View. Alt+A opens Analysis. '
        'Alt+S is unassigned. Ctrl+S saves a PNG.\n'
        'Click a Coordinates heading to sort. Atom sorts by site number. X/Y/Z sort by numeric value.\n'
        'Up/Down browses frames or switches between collapsed files in Data and on the canvas.\n'
        'F11 hides or restores the menus and panels while keeping the title bar and window size. '
        'Alt shortcuts reveal the requested menu or tab.\n'
        'Analysis > Bond-length statistics: choose both elements and click Use selected atoms. '
        'Multiple picks filter both endpoints. A single pick sets just that endpoint.\n'
        'Analysis > NEB includes VASP NEB, VASP SSNEB and CP2K NEB.\n'
        'Analysis > Spectra includes IR / Raman / UV-Vis, NMR and powder XRD.\n'
        'The View tab controls the camera. Scene holds the unit cell, background, charge and atom legend.\n'
        'Scene > Background color offers solid, vertical, horizontal, radial and glow backgrounds. '
        'Random picks new colors in the current mode. Its arrow offers Random solid and Random gradient. '
        'Edit or swap colors as usual. Clear White background in PNG or GIF export to keep the scene colors.\n'
        'Use the Appearance tab for lighting and canvas text. Analysis includes dipoles, paths, work function and spectra.\n'
        'Selected lists the current atoms. Fragments saves groups. Query finds sites by index or expression.\n\n'
        'Ctrl+O opens files. Ctrl+S saves a PNG. Ctrl+Shift+S exports a structure.\n\n'
        'File > Export animation GIF saves a trajectory or the selected vibration mode.\n'
        'Query accepts expressions. See Help > Atom selection syntax for examples.\n'
        'Drag files into the window. Left drag rotates. Right drag rolls about the geometric center of all atoms. The wheel zooms.\n'
        'Click atoms to select; right-click an atom to edit element / occupancy / index, empty space to clear. Right-drag to roll.\n'
        'Ctrl+B toggles selected internal bonds; two atoms toggle regardless of distance.\n'
        'Ctrl+H draws/removes a dashed hydrogen bond between two selected atoms. Ctrl+Z undoes it.\n'
        'Switching files restores each file\'s camera, colors and display settings for this session.\n'
        'Ctrl+Shift+B toggles box selection; drag its unfilled dashed outline. Esc exits.\n'
        'One atom → Move to origin. Two ordered atoms → Align to XYZ or lattice abc.\n'
        'Use Up/Down in the frame tree or drag the Frame slider to browse a trajectory.\n'
        'Expand Frequencies in Data and select a mode to animate it. Negative frequencies are imaginary.\n'
        'Pause or reset vibration, and adjust its visual amplitude and speed below the file tree.\n'
        'Select 2/3/4 atoms to measure distance/angle/dihedral.\n'
        'View tab > X/Y/Z looks from the positive coordinate axis toward the structure.\n'
        'View tab > a/b/c looks along the displayed direct lattice vectors of a periodic structure.\n'
        'Select 3+ atoms, then click Fit selected plane in Geometry to show a plane.\n'
        'Align plane to XY rotates all atoms and the cell; optional Z translation.\n'
        'Ctrl+A selects all atoms. Box selection always adds atoms and Ctrl+Z undoes the last addition.\n'
        'Ctrl+I inverts selection; Delete removes selected atoms; Ctrl+Z undoes the last edit. Ctrl+Shift+Z redoes it.\n'
        'Ctrl+F fixes selected atoms on all axes. Ctrl+Shift+F clears their fixed axes. '
        'Ctrl+Alt+F selects fully fixed atoms in the current frame.\n'
        'Edit > Build supercell repeats the current periodic frame and enlarges the unit cell.\n'
        'Axes default to periodic abc or molecular XYZ. Explicit XYZ/abc and hidden/corner/world-origin modes remain available.\n'
        'Labels are centred on their atoms with global (1-based), ORCA (0-based) or POSCAR-group numbering.\n'
        'Double-click X/Y/Z cells to edit atomic coordinates. Ctrl+Z undoes the edit.\n\n'
        'LELE estimates bonds and reconstructs fields and spectra from saved calculations. It does not run DFT.\n'
        'Ordinary bonds use Chemcraft pair limits by default. Default uses slightly lighter element colors, with Glossy lighting.\n'
        'Space filling uses VESTA radii (Atomic by default). Manual bond overrides are visualization-only and are not saved in XYZ/POSCAR/CIF.')
    dialog = QDialog(w)
    dialog.setWindowTitle('Help and shortcuts — ' + APP_TITLE)
    dialog.resize(680, 520)
    layout = QVBoxLayout(dialog)
    browser = QPlainTextEdit(dialog)
    browser.setReadOnly(True)
    browser.setPlainText(text)
    layout.addWidget(browser)
    close = QPushButton('Close', dialog)
    close.clicked.connect(dialog.close)
    layout.addWidget(close)
    w._help_window = dialog
    dialog.finished.connect(lambda _=0: setattr(w, '_help_window', None))
    return w._show_analysis_window(dialog)
