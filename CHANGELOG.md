# Release notes

## 6.3.2

- **Nearest axis** on the View tab rotates the current camera to the closest of ±a, ±b and ±c. It preserves the zoom and focal point and adds no roll.
- In **Analysis → K-point mesh**, choosing explicit PBC directions keeps the full 3D reciprocal lengths and sets omitted counts to one. **From file** also supports cells with only one or two independent periodic vectors.
- With **Boundaries**, select individual images on the canvas to edit their appearance. Moving a site updates all its copies. Project files keep the per-image settings.

## 6.3.1

- Plain Cartesian Gaussian and ORCA inputs, CP2K inputs, POSCAR and fully occupied P1 CIF structures open faster. Extended syntax, symmetry and mixed occupancies retain the full readers.
- The desktop indexes orbital energies, normal-mode vectors, NMR shielding, ORCA multireference records and CP2K MD force tables. Opening the corresponding tool reads the data once. Frequency and intensity summaries remain available. The Python reader and result-only imports still load complete results.
- Keep the source file unchanged until saving a self-contained .lele project. The reader checks for changes before and after resolving deferred data.
- Results, Atoms, frequency rows, dipole settings and boundary controls populate on demand. Large structures compute short contacts in the background. The footer and details dialog share a geometry-specific cache.

## 6.3.0

- DOS plots start at line width 0.8 with no fill or spin arrows in the legend. CSV starts with E − Ef in eV and lists the raw samples of each visible curve in order. Each collinear spin pair has adjacent up and negated down columns. Different energy grids share a common energy column with blanks for missing values.
- The projected DOS panel reports two band centers relative to Ef, one over the entire grid and one up to Ef. Zoom, plot offsets and Gaussian smoothing leave these results and the CSV unchanged.
- A CP2K CELL_OPT single-point reevaluation at the minimum can reuse the last optimized cell. Missing intermediate cells still raise a warning.
- The desktop reads dipoles and excited states from ORCA, Gaussian and CP2K structure outputs on first use. ORCA spin–orbit coupling loads separately on demand. Keep the original output available until saving a self-contained .lele project.

## 6.2.5

- In **DOS → Plot**, enter the width and height **inside the axes** in millimetres. Each panel has the same dimensions. Tick labels, titles, outside legends and color bars get their own margins.
- Resizing a window scales the whole preview uniformly. The exported figure keeps its size and current data limits. Use the same settings in the band and COHP inspectors, the work-function panel, or **Plot…** on other plot toolbars.
- SVG and PDF preserve the physical dimensions. Raster plots default to 300 dpi. Use the same dpi across plots to match their inner rectangles in pixels.

[Plot size controls](docs/LELE_v6.2.5_DOS.png)

## 6.2.4

- The DOS orbital picker, curve list, plot legends and CSV labels use the [VASP real spherical harmonic names](https://vasp.at/wiki/Angular_functions) for all seven f components. Hover over a component or legend entry to see its previous number. Multiple f components share a legend above the plot.
- The initial total DOS view follows the bands around the Fermi energy and fits the vertical scale to the visible curves. Select **Plot → Full range** to see the complete grid. **Auto limits** restores the automatic view. CSV exports keep every energy point.
- The version number on the welcome page shares the LELE text baseline and has a transparent background.

[DOS window](docs/LELE_v6.2.4_DOS.png) · [Welcome page](docs/LELE_v6.2.4_welcome.png)

## 6.2.3

- The welcome page now shows the version beside LELE and the full citation and DOI below the expanded name. Both email addresses, the GitHub repository and the manual are centered at the bottom with equal spacing. The links wrap on narrow screens.
- Use **Help → Citation** to view or copy the reference. Select the DOI to open the project on Zenodo.
- Both READMEs now carry a Concept DOI badge. The repository includes `CITATION.cff` and instructions for archiving future releases under the existing Zenodo record.

[Zenodo release procedure](docs/GITHUB_PREPARATION.md#archive-a-release-on-zenodo) · [Citation guide and screenshots (Chinese)](docs/LELE_v6.2.3_CN.md)

## 6.2.2

- Press **F11** to hide or restore the menus, sidebar and bottom panels. The title bar, window size and maximized state stay unchanged. Menu shortcuts still work with the panels hidden. Press Alt and the underlined letter to open a menu or tab.
- **Analysis → NEB** groups VASP NEB, VASP SSNEB and CP2K NEB. **Analysis → Spectra** groups IR / Raman / UV-Vis, NMR and powder XRD.
- In **Bond-length statistics**, select multiple atoms on the canvas and click **Use selected atoms** at either endpoint to restrict both endpoints to that selection. Each endpoint shows its atom count. The summary and CSV use the same distances. Selecting one atom still sets only the active endpoint.

[Instructions and Ni–O selection example (Chinese)](docs/LELE_v6.2.2_CN.md)

## 6.2.1

- Small, plain XYZ files and single-block P1 CIFs with full occupancy open faster. When LELE starts with one such file, it reads the structure while loading the 3D components. Complex symmetry, mixed occupancy and extended XYZ files still use the full parsers.
- Press **F11** with a structure open to show just the canvas in full screen. Press it again to restore the window and panels, keeping the current view and atom selection.
- **Analysis → K-point mesh** now defaults to a target spacing of 0.04 × 2π/Å.

[Usage and first-load timings (Chinese)](docs/LELE_v6.2.1_CN.md)

## 6.2.0

- **Analysis → K-point mesh** shows the Cartesian components and lengths of the current frame’s reciprocal lattice vectors. Switch between Å⁻¹ and 2π/Å, compare meshes rounded up or down, check the actual spacing along each direction, copy the mesh or vector table, and export KPOINTS.
- **File → Overall settings → Apply to all** applies the view, lighting, style, boundaries, axes and other display settings to every loaded structure. Each file keeps its coordinates, results and selection.
- The atom legend defaults to 200% text size. Choose a horizontal or vertical layout and export a PNG that matches the preview. Newly linked atomic charges display two decimal places by default.
- Linking bands to a loaded VASP structure now uses the corresponding frame directly, without asking for POSCAR or CONTCAR again.
- The CP2K CUBE reader accepts adjacent signed values in scientific notation without spaces. **Swap positions** updates bonds using the new positions and periodic images.

[Guide and screenshots (Chinese)](docs/LELE_v6.2.0_CN.md)

## 6.1.0b1

- **Analysis → Molecular bond orders** reads Gaussian NAO Wiberg matrices and three kinds of ORCA atom-pair data. Complete closed-shell FCHK and Molden files support reconstruction of Mayer bond orders, Wiberg indices in a Löwdin-orthogonalized basis and Mulliken overlap populations. Filter the table, label bonds on the canvas or export CSV.
- Select a transition from the UV-Vis curve. Supported ORCA TDA results can generate electron and hole densities for a state or a selected natural transition orbital (NTO) pair. You can also link external density CUBEs by state. Inspect centroids, distances and overlap integrals, and export CSV.
- Projects retain viewed bond-order tables and the links between generated grids and their calculations. This release corrects contraction normalization for `orca_2mkl` exports and improves bond-order and distance labels in high-resolution PNGs.

[Molecular analysis test guide (Chinese)](docs/LELE_v6.1.0b1_CN.md)

## 6.0.6

- The measurement bar at the lower right stays on one line. Selecting two, three or four atoms to measure a distance, angle or dihedral leaves the coordinate table, selection panel and canvas at their original heights.
- Tab labels in all four groups are 1.5 points larger. Menu, table and input text sizes are unchanged.
- **Dipole** moved to the Electronic structure group in **Analysis**, between orbital energies and excited-state transitions.
- **Scene → Show unit cell** draws a pure black outline that remains independent of lighting, materials and highlights.

[Screenshots and instructions (Chinese)](docs/LELE_v6.0.6_CN.md)

## 6.0.5

- Removed the duplicate music instructions from **Help → Help and shortcuts**. Credits, the source link and the license terms remain under **Help → Licenses and acknowledgements → LELE**.
- Removed the bottom message area and its tooltip. The welcome page, structure view and results-only pages no longer show transient messages when switching files or frames, clicking empty space, picking atoms or clearing a selection.
- The atom count, composition, electron parity, short contacts and measurement controls remain available. Progress and error dialogs still open separately.

## 6.0.4

- Restored the v6.0.1 font sizes, spacing and selection styles for menus and tabs. Tab order and shortcuts are unchanged.
- Removed the heading above the file tree in **Data** to give the list more space.
- Added translucent backgrounds and soft highlights to the title bar, sidebar, bottom controls and welcome shortcut cards. The 3D canvas and exported images are unchanged.
- **Help → Link** now opens the periodic table, unit converter, GitHub repository, online manual and scientific computing services. The repository and manual use the same URLs as the welcome page.

[Screenshots and the five links (Chinese)](docs/LELE_v6.0.4_CN.md)

## 6.0.3

- The icon, title bar, selected tabs, buttons and tables use the gray-purple palette of the welcome page’s parrot. Menus sit closer together on the left. Menus and tabs have less rounded corners.
- The Windows icon now comes in 15 sizes. The build checks the icon in the executable and places small and medium tile assets beside it.
- The loading message clears after an ordinary file opens. It no longer repeats the filename, frame count and atom count.
- **Scene → Random** picks a background in the current mode. Use the arrow menu to choose a random solid color or gradient. Changing frames keeps the chosen background.

[Start menu icons, backgrounds and screenshots (Chinese)](docs/LELE_v6.0.3_CN.md)

## 6.0.2

- Menus and tab labels are one size larger, with distinct borders and more spacing. The title bar and common controls use pale purple, translucent highlights and soft gradients. Removed the atom and lattice motifs from the top corners of the welcome page.
- **Appearance** moved beside **View** in the bottom panel. **Alt+P** still opens it. Lighting switches sit alongside canvas text controls. Scrolling no longer switches tabs.
- The left sidebar and lower-left panel extend to the bottom of the window. The information bar sits below **Coordinates** and **Selected** and shows element counts for periodic structures. The measurement editor wraps in narrow windows to preserve canvas space.
- In **Field**, the **Isosurface signs** list and **Positive/shared opacity** slider now sit to the right of their labels.

[Screenshots, shortcuts and benchmarks (Chinese)](docs/LELE_v6.0.2_CN.md)

## 6.0.1 · 2026-12-12

- The window uses silver and white, with subtle highlights and translucency on the title bar, tabs, welcome cards and status bar. The title bar shows the full file path once. Empty space in **Data** now reads “Drop files/folders here”.
- **Ctrl+Shift+A** adds an atom, **Alt+A** opens Analysis and **Alt+P** opens Appearance. Alt+S is unassigned. Menus and all 15 workspace tabs underline their access keys.
- **Scene** adds four gradient modes and eight palettes. Choose or swap the endpoint colors. Changing the background reuses the structure and isosurfaces. Projects, user styles, overall settings and PNG/GIF exports preserve gradients. The default remains solid white.

[Screenshots, shortcuts, export and benchmarks (Chinese)](docs/LELE_v6.0.1_CN.md)

## 6.0.0 · 2026-12-12

- Large plain XYZ files, CP2K coordinate trajectories and XDATCAR files load in contiguous coordinate blocks. Variable block lengths and unusual number formats still use the original validation and parsing routines.
- LELE batches bond and periodic neighbor searches, then sends groups of similar atoms and two-color half-bonds to VTK. Picking discards distant candidates before testing occlusion. Selection changes reuse atoms, bonds and isosurfaces.
- The interface uses lavender and white, with an updated application icon and four lovebird window buttons. The empty file tree offers an Open action. Structure colors, canvas backgrounds and export settings are unchanged.

[Screenshots, benchmarks and test coverage (Chinese)](docs/LELE_v6.0.0_CN.md)

## 5.7.0 · 2026-12-11

- Sort **Coordinates** numerically by atom index or X, Y or Z. The title bar shows the current file path. Up and Down step through frames or switch between collapsed files. Periodic structures open along the a axis.
- **Boundary** uses one row per Start/End pair. Added **Scene** and **View**, renamed Axes to **Axes / Color Bar** and renamed the View menu to **Appearance**. The corresponding tabs now contain net charge, atom legend, color bar, camera and projection controls.
- **Style** labels visible bonds between selected atoms. **Atoms** edits element defaults and individual atom colors. **Geometry** offers adjustable random displacements. **Insert** adds an atom. **Field** reorganizes the action, color and style controls.
- Four parrot icons replace the window buttons. The welcome page uses new colors and highlights the initials of the application name.

[Command reference (Chinese)](docs/LELE_v5.7.0_CN.md)

## 5.6.1 · 2026-12-11

- Load each SSNEB image’s OUTCAR through **File → Open** or drag and drop. Under **Analysis → VASP SSNEB from loaded outputs**, select the documents for the path. The picker shares the VASP NEB workflow and uses loaded data. Keep gaps in image numbers or number the checked rows from zero. Reopen paths from **Data**.
- Frame navigation, structure rendering, selection, highlighting and the camera now use the same frame state. LELE resolves the target before drawing the structure and applying the view. Separate modules handle frame changes and scene refreshes.

[SSNEB and frame navigation guide (Chinese)](docs/LELE_v5.6.1_CN.md)

## 5.6.0 · 2026-12-11

- Open ORCA CASSCF/AVAS inputs and outputs, `property.txt` and AILFT model inputs directly or link them from a molecular structure’s context menu. Inspect energies by spin multiplicity, compare SC-NEVPT2 corrections by root, and review active spaces, convergence, absorption and ECD transitions.
- Compare ligand-field levels and d-orbital contributions side by side. Inspect 3D angular plots with phase information, ligand-field matrices, fitted parameters and residuals for each state.
- Load variable-cell SSNEB paths from a ZIP of numbered OUTCAR files or image directories. Select a common ionic step to synchronize energy, volume, lattice parameters, perpendicular force history, 3D cells and the main canvas. Source files identify gaps. Complete paths support barrier estimates from discrete images.
- Projects store the new results. Export tables as CSV and plots as images. Crystal operations and document tree selection moved out of the main window. Context-menu linking and plotting components can be reused independently.

[Guide, sample results and architecture review (Chinese)](docs/LELE_v5.6.0_CN.md)

## 5.5.0 · 2026-12-11

- If the atom count changes or LELE cannot verify external CP2K coordinates or topology mapping, **Apply new coordinates** can preview a forced update in source row order. Only **Apply** backs up and writes the target file.
- For constant-potential VASP and VASPsol runs, complete ionic steps retain the reported electron counts, Fermi energies and solvation terms. MD results also show temperature, kinetic energy and ETOTAL when present.
- Choose eV, a.u., kcal/mol or kJ/mol for ESP color bars and extrema labels. Specify the source unit on import when the file omits it.
- Band, spectrum, convergence, path and field profile plots now offer line width and Gaussian smoothing controls. View spin channels separately. LELE smooths each band within each continuous k-path segment and uses raw data for band edges.
- Filter either endpoint in bond-length statistics by element or atom index. The canvas can show lengths in Å at bond midpoints and uses the selected table row’s periodic image.
- Separate modules now handle fragment selection, reflection and interactive dragging.

[User guide (Chinese)](docs/LELE_v5.5.0_CN.md)

## 5.4.0 · 2026-12-10

- The Chemcraft bond cutoff defaults to 0.83 for periodic structures and 0.93 for isolated ones. **View → Overall settings** saves defaults for new files, including element colors, lights, isosurfaces, ESP opacity and separate bonding settings for each type of structure.
- Link DOS from the context menu. Added Gaussian broadening, a −6 to +4 eV preset and band centers for visible orbitals. The DOS legend moved inside the plot. Band legends are off by default.
- Clicking a band selects its main contributing atoms. Projection weights control line width once you change the atom selection manually. ESP extrema support PDB B-factors, units and extrema markers.
- Open a WAVECAR on its own, then use its context menu to link a periodic structure from another directory. Swap two selected atoms or apply an undoable random displacement of 0.05 Å to the selection.
- The selection module now handles atom context menus, element changes and index edits. DOS and band analysis share the same structure matching logic.

[User guide (Chinese)](docs/LELE_v5.4.0_CN.md)

## 5.3.0 · 2026-12-06

- Right-click a VASP structure in **Data** to link POSCAR, line-mode KPOINTS and PROCAR. Read the Fermi energy from an OUTCAR calculated on a uniform k-mesh, enter it manually or retain the file’s energy scale.
- Click a band to select the main contributing atoms on the canvas. Atom and orbital filters scale the line width by projection weight at each k-point. Cycle through overlapping bands or combine nearly degenerate states at the same k-point and spin.
- Occupations identify the VBM, CBM and gap along the sampled path. Plots preserve path breaks and support both spin channels, noncollinear charge projections, band-edge arrows and image or CSV export.
- Band analysis runs outside the main window. It reuses DOS orbital controls, the structure reader and the OUTCAR reader used for work functions.

[Guide and limitations (Chinese)](docs/LELE_v5.3.0_CN.md)

## 5.2.0 · 2026-12-06

- Right-click a loaded VASP structure in **Data** to link `COHPCAR.lobster` and `ICOHPLIST.lobster` from the same calculation. LELE checks atom indices, elements, bond lengths and cell translations. Labels at bond midpoints show the signed, spin-summed −ICOHP(EF).
- Double-click a bond to locate its atoms or find bonds from the canvas selection. Plot individual bonds, average the selection or filter orbital pairs. The default plot uses separate horizontal axes for −COHP and −ICOHP. Adjust smoothing, energy range, line width, font size and label precision. Export images, individual SVGs or raw CSV.
- Separate modules handle reading, calculations, structure matching, plotting and labels. COHP shares navigation and controls with DOS. Links last for the current session.

[Usage and validation (Chinese)](docs/LELE_v5.2.0_CN.md)

## 5.1.0 · 2026-12-05

- **Analysis → Density of states** reads DOSCAR and POSCAR from the same calculation. Group curves by element, atom index, canvas selection or orbital component. Switch spin displays, overlay or split plots, compare calculations, and export images or CSV. Click a projected curve or legend entry to locate its atoms.
- Deleting atoms preserves the original volume data, active channel, surface style and color mapping. **Field** indicates that grid values have not been recalculated. Undo, redo and saved projects retain this state.
- After linking atomic charges, **Selected** lists Index, Element and Charge, plus the sum and mean. If only Bader electron populations are available, it shows Population and electron counts. Unassigned values are marked and excluded from statistics.
- Click a bond-length statistics row to copy the full result, or focus it and press Enter or Space.
- The main window delegates analysis dialogs, display styles, playback and geometry matching to separate components. DOS reading, grouping and plotting load on demand.

[Usage and validation (Chinese)](docs/LELE_v5.1.0_CN.md)

## 5.0.0 · 2026-12-03

- Hover over the ♫ button at the lower left of the welcome page for credits and the title of [PineNana’s recording of “Zui Hao De Peng You”](https://www.bilibili.com/video/BV1Bfht6sEQp/). The LELE section of **Help → Licenses and acknowledgements** ends with the source and permission notice. The recording is licensed for non-commercial use only and is outside the MIT license for the source code.
- The sidebar contains **Data**, **Atoms**, **Style**, **Field** and **Geometry**. The lower selection area contains **Selected**, **Fragments** and **Query**. Browse files and calculation steps in Data. **File → Open** also opens projects. **Ctrl+Alt+O** opens the dedicated project picker.
- **Edit** groups atom, constraint, bonding, coordinate replacement and unit cell commands. **Geometry** handles coordinate transforms, vacuum and fitted planes. **View** controls the camera, lights, legend, dipole and canvas text. **Data** retains energy, geometry and scan curves. For standalone VTST dimer results, the curve button reads **Dimer curves**.
- **Analysis** groups structures and paths, fields and surfaces, electronic structure, and spectra and vibrations. **Work function** remains in Analysis. IR, Raman and UV-Vis share one entry. **Excited-state transitions** exports raw transitions and orbital contributions to CSV for one or all calculations. Pages without coordinates list the available analysis commands.
- LELE builds inspection and editing panels after the initial paint and creates crystal tools on demand. For static structures of 256 atoms or more, it fills visible coordinate rows first and builds the full list when **Atoms** opens. Medium-sized structures use a blockwise NumPy neighbor search where applicable. Multiple periodic images still use a full search. The Windows launcher reduces path construction and JSON conversion during dependency checks.
- Dipole tables and arrows now refer to the same file after switching documents. Removing a file updates batch and VASP NEB actions. Ordinary files have a fallback if scene construction fails. Switching and unloading long trajectories avoids row-by-row lookups. Gaussian and ORCA readers accept transitions without geometry or total energy. VTK 9.7 uses the new isosurface transform filter.
- Layout, menus, command availability, the coordinate table, vibration navigation and export moved out of the main window. The project format and runtime dependencies are unchanged.

[Command reference and validation report (Chinese)](docs/LELE_v5.0.0_Review_CN.md)

## 4.15.0 · 2026-12-03

- **Analysis → Work function** accepts the current LOCPOT, another LOCPOT or a two-column `PLANAR_AVERAGE.dat` from VASPKIT. LELE looks for the last `E-fermi` in a neighboring OUTCAR. Choose another OUTCAR or enter the Fermi energy in eV to override it. The plot marks the vacuum level, Fermi level and `Φ = E_vac − E_F`. Without a Fermi energy you can still preview and export the potential. Changing potential files resets the Fermi energy.
- LOCPOT profiles default to the normal to the ab plane. Select a direction and spin channel. Values stay in eV. Automatic plateau detection uses the 21-point moving average from `plot_wf.py` and shades the averaging interval. Select one vacuum region manually, switch between raw and smoothed curves, or adjust the Y axis, title, font size and output DPI. The dialog reports the raw potential range and slope and warns about missing, narrow or tilted plateaus and changes in the mean due to smoothing. Export SVG, PDF, PNG, DAT or CSV.
- LOCPOT parsing accepts extra values per atom between grids and retains the completeness and memory checks. Where data permit, LELE checks the atoms, cell and final OUTCAR coordinates against LOCPOT. For a standalone DAT, verify that both files come from the same run. Example inputs are in `examples/synthetic_work_function/`.
- The welcome page retains four shortcut groups and drops the Shortcuts heading. The music control and song title appear only at the lower left of this page. Click to play once or click again to stop. Opening a structure or leaving the page stops playback. Returning does not resume it. The MIT license excludes the recording.
- The welcome page signals its first paint. A startup module coordinates background initialization, idle canvas preparation and queued files. Music, work function analysis and plotting load on demand.

[Work function guide (Chinese)](docs/work_function.md)

## 4.14.0 · 2026-12-03

- In **Edit**, enable **Keep plane after deselection** before or after fitting at least three noncollinear atoms with **Fit selected plane**. The plane and its field slice stay in place when the selection changes. Toggle **Show fitted plane** to hide it temporarily or use **Clear fitted plane** to remove it. A successful fit replaces the previous plane. Projects restore planes by file and frame. With the option off, changing the selection clears the plane.
- **Field → Planar slice**, fitted planes and HKL planes share color scales. Added VESTA B-G-R, VESTA R-G-B, red–white–blue, Cividis, Plasma, Inferno, Magma and grayscale. B-G-R runs from blue through green to red. R-G-B reverses the order. Green marks the arithmetic midpoint of the scale limits.
- **Field → Planar average** takes the arithmetic mean of the original samples on each 1–2 grid plane of the active dataset. Switch to 1–3 or 2–3 planes. The horizontal axis uses perpendicular plane spacing by default. In a skew cell, you can measure along the remaining grid vector. Periodic grids count the first plane only once.
- For other directions, enter a three-component **Custom Cartesian normal** or choose **Parallel to fitted plane**. LELE scans parallel sections of one grid box and integrates the trilinearly interpolated field over each section’s area. Increase **Triangle subdivisions** to test accuracy. If the fitted plane intersects the grid over a nonzero area, its sample appears at zero distance.
- **Field → Line between atoms** accepts two atoms picked in order or two one-based indices. **Use canvas selection** refreshes the pair from the same structure. Sample uniformly between the picked images with trilinear interpolation or choose **Shortest periodic segment**. Samples outside a nonperiodic grid appear as gaps in the plot and blank CSV cells.
- Both plots use the field’s units and show distance in Å. Disable **Auto Y range** to enter limits, including scientific notation. Use **Update curve** after changing sampling. **Export CSV** writes the full dataset. The toolbar saves PNG, SVG or PDF. Y limits affect only the display. Each window keeps the field and geometry it opened with, so open a new plot after switching datasets.
- Separate modules handle fitted planes and Field controls. Plane state, sampling, averaging and CSV export work without Qt or VTK. Opening an ordinary structure no longer loads the profiling and plotting modules.

## 4.13.0 · 2026-12-03

- Right-click a structure in **Files** and choose **Associate atomic charges** to link a Bader `ACF.dat`, DDEC6 net-charge XYZ or five-column Multiwfn CHG file. **Preview** lists the atom count, total and first few labels. **Show labels** defaults to three decimal places. Select **Charge** in Labels or label only selected atoms in Atoms. Undo, redo and saved projects preserve associations. The system charge in Edit stays unchanged.
- For VASP valence density, Bader net charge is `ZVAL − N`. Positive values indicate electron loss. Supply a combined POTCAR, individual POTCARs or manual ZVAL values. Different ZVALs for the same element require a combined POTCAR in the original POSCAR group order. Use all-electron mode `Z − N` only for a density that includes core electrons. Show raw populations with `N=`. DDEC6 and Multiwfn supply net charges directly.
- By default, LELE checks atom count, element where available and coordinates in order. It accepts periodic equivalents within 0.01 Å. Choose Bohr or skip the coordinate check after confirming the order. Charges apply to the current frame by default. Reusing them across a trajectory with the same atom order assigns static charges and checks coordinates only on the current frame.
- POSCAR, CONTCAR and renamed files may have blank titles. The fast VASP 5/6 reader retains species groups and constraints. Files with velocities or other extra data use the general reader. Older files without element rows still require identifiable species information.
- Only the canvas and common controls preload after the welcome page appears. Specialized readers, NEB, ESP mapping, volumetric tools and exporters load on demand. Small cells use a direct periodic neighbor search, larger searches use ASE. Result summaries, status data, association rules and charge handling moved out of the main window.

## 4.12.0 · 2026-12-03

- Drop a ZIP containing one CP2K BAND run to see all replicas from the last complete step in **Files**. Open **CP2K NEB path** from the file’s context menu or **Analysis**. For extracted runs, choose the BAND input, `PROJECT-BANDn.out` or `PROJECT-pos-Replica_nr_n-1.xyz`. Keep related files together. Opening an XYZ alone still shows one replica’s optimization trajectory.
- The **BAND step** slider and list select complete steps. Replicas start at 1. Energy is relative to replica 1 and can be plotted against distance or replica number. CSV includes raw Hartree energies, eV values, relative energies and separate source files and line numbers for coordinates and energies. Double-click a row to view its structure or use **Open replicas on main canvas** to browse the full step in Files.
- The **Caterpillar** view shares VASP’s migration tracks, reference structure, camera, PNG/GIF export and transfer to the main canvas. Save the path plot as SVG. Matching uses project, replica number and explicit step number. BAND `ENERGY| Total FORCE_EVAL` takes priority. Only if all BAND outputs are absent does LELE try energies from the XYZ comments of all replicas. It skips incomplete steps and flags duplicate steps, mixed restarts and inconsistent atom order. A peak among sampled replicas alone does not establish convergence.
- Use **Associate file** or **Associate unit cell** to link a CP2K input. Explicit `FIXED_ATOMS / LIST` and `COMPONENTS_TO_FIX` apply to matching frames and persist in projects. Groups, ranges and partial constraints are supported. F means fixed and T means free. Confirm atom order when the input lacks coordinates. Manual constraints take precedence. Variable-cell trajectories retain per-frame `.cell` data. Disabling endpoint optimization or adding soft restraints does not set atom flags.

## 4.11.0 · 2026-12-02

- Use **Edit → Convert crystal cell** to switch between primitive and conventional cells or build a commensurate orthogonal supercell. **Preview cell** shows the transformation matrix, lattice parameters and atom counts before and after conversion. **Open new structure** creates an independent document from the current frame. Symmetry detection uses species and occupancies in three periodic dimensions.
- The orthogonal search minimizes volume with all three angles within 90° ± 0.001°. Integer coefficients default to ±4 and can extend to ±8. The atom count scales by the absolute determinant of the transformation matrix. Partly periodic slabs retain nonperiodic lattice vectors.
- LELE copies constraints by default. The preview explains when a primitive translation would merge sites with different flags or the new basis cannot represent fixed directions. Clear **Copy fixed-atom constraints** to generate just the geometry in those cases.
- **Current selection** shows CP2K `FIXED_ATOMS` in fractional directions and SIESTA `Geometry.Constraints` in Cartesian directions. The SIESTA reader distinguishes integer atom lists from the last three real direction components, including decimal Fortran exponents.
- Image export supplies the selected extension before checking for an existing file. Fixed fine seams in tiled high-resolution captures. Cropping retains visible cell outlines, atoms and annotations without padding for hidden outlines.
- File switching, reopening projects and batch export now restore the same frame, local sequence, vibration or energy record. **Help → Algorithms and data** lists the cell conversion methods and removes the Sibyl color entry.

## 4.10.0 · 2026-12-01

- Windows builds include the SVG and PDF backends needed to save NEB energy profiles and other scientific plots.
- In both **Alternate** and **Manual** Boundary modes, the arrows step by one cell. Typed values retain three decimal places, such as 1.200 or −0.125.
- **Help → Licenses and acknowledgements** lists the MIT license, dependency versions and licenses, and sources for XRD scattering factors, STM, structure conversion and display data.
- Drag the **Frame** slider in Files to preview optimization and AIMD trajectories. Dragging pauses playback. The frame number, file tree, slider and canvas stay in sync within the selected sequence of a multistage run.
- A separate module handles trajectory groups, frame indices and stepping for the file tree, slider and playback.

## 4.9.0 · 2026-11-30

- **Match input groups** preserves original VASP species blocks in Direct and Cartesian POSCAR exports, including adjacent blocks of the same element. It works with POSCAR, CONTCAR, OUTCAR, XDATCAR and CHGCAR. For `vasprun.xml` it uses atom types. Reordered atoms can still follow the original groups. Added atoms form separate groups at the end.
- New structures open in Ball and stick. Local styles, sizes, labels, vibration arrows, playback speed, plane controls and the camera are stored per file.
- Text and legacy ZIP projects share a memory budget of half the available memory, or 512 MiB if unknown. LELE checks array dimensions and cumulative bytes in advance. Individual UTF-8 JSON records are limited to 16 MiB and ZIP manifests to 128 MiB, each also capped at 1/32 of the budget. Legacy Store and Deflate ZIPs undergo a total decompressed size check.
- **Edit → Add atom** keeps the periodic table open. Choose an element and click repeatedly to place atoms. Switch elements as needed and close the table to stop.
- Document display defaults and bond search updates can run and be tested independently of the main window, Qt and VTK.

## 4.8.0 · 2026-11-30

- New structures start with default display settings. Returning to a file restores its labels, appearance and view. In **Atoms**, apply a common label mode or custom text to atoms with different existing labels.
- **Ctrl+Shift+Z** redoes an edit. Repository and Manual share a row on the welcome page. Wide windows show four columns of shortcuts.
- **Bond-length statistics** exports every filtered distance. Click a row to return to the source file and frame and select the measured atom images. CSV contains one-based indices, elements, the second atom’s relative lattice translation and the distance in Å.

## 4.7.1 · 2026-11-28

- Fixed missing density surfaces for Multiwfn CHGCAR differences with adjacent signed values. When the default magnitude is outside the range for both signs, a newly opened CHGCAR or CHG starts at an isovalue within the data range. Press Enter or **Apply** to set a value manually. **Field** reports the expected and actual sample counts for a truncated grid.

## 4.7.0 · 2026-11-27

- The NEB **Caterpillar** view keeps each migrating atom’s element or custom color across images. Enable **Color by image** for path colors. **Send to main canvas** copies the displayed reference, periodic images, migration positions and guides into an editable document. **Save migration GIF** animates the migrating atoms with the dialog’s camera and keeps neighboring atoms at the selected reference image.
- For variable-cell CP2K runs, link the output and position trajectory to `PROJECT-1.cell` through **Associate file** and **Associate unit cell**. LELE matches all three lattice vectors by CP2K step. **Results / Info** displays vectors, lengths, angles and volume for each frame. EXTXYZ can provide cells directly. Keep step numbers in plain XYZ. For CELL_OPT, set identical `EACH / CELL_OPT` intervals for TRAJECTORY and CELL under MOTION / PRINT, for example 1. Link restart segments separately if a step number refers to different cells.
- For WAVECAR, choose density, real part or imaginary part in **Field**. Select a spin and k-point, select bands with Ctrl or Shift, then use **Export selected bands as CUBE**. Filenames identify spin, k-point, band and component. Reconstruction and unit conversion follow the single-state workflow.
- Move the entire **Atom legend** or adjust individual element labels. **Field → Color bar font and position** controls slice and mapped-surface color bars. The 2D slice window supports color bar orientation and font size.
- **Boundary** accepts fractional ranges and repeat counts in lattice coordinates, including for skew cells. A range from 0 to 1.2 along a shows only the portion of the second cell inside that interval, for atoms and grids.
- **Analysis → Bond-length statistics** filters pairs in the current frame by two elements and distance range. It lists counts, extrema, mean, median, population standard deviation, atom pairs and periodic translations. **Only bonds from current bonding rules and edits** restricts the list to the current bonds.
- Choose an element under **Edit → Add atom** and click the canvas to place atoms in the camera’s focal plane. Press Esc to finish.
- Trajectory, vibration and migration GIFs use a single crop box across frames and hide axes during cropping. Hydrogen bonds use short teal dashes spaced according to distance.
- Dialogs fit the available screen and scroll to the end of long forms. The welcome page draws the first parrot pose before loading hidden Field and Crystal controls, later poses and file readers during idle time. Short background tasks create progress windows only as needed.

## 4.6.0 · 2026-11-26

- Inspect VTST dimer calculations. **DIMCAR** lists translation steps and rotations, plots center energy, force, rotational force, curvature and angle, and exports CSV. **OUTCAR** provides center structures and E0. Select a point or row to jump to its center. **CENTCAR** opens independently. **NEWMODECAR** draws mode arrows on the neighboring CENTCAR structure, while the initial MODECAR uses POSCAR.
- Set the distance threshold in **Short contacts**, initially 0.600 Å. Opening the dialog recalculates the list for the displayed structure. The bottom count and later frames use the session threshold.
- **Files** lists frames and energy-only records continuously within a calculation stage and generates labels only for visible rows. Large OUTCAR files use block indexing. Large XYZ trajectories pass coordinate blocks directly to the numeric reader and support changing atom counts and UTF-16 text.
- The WAVECAR picker distinguishes **Occupation (e)** from **Raw weight**. For verified non-spin-polarized scalar layouts, **Spin-degenerate** indicates an occupation twice the raw weight. Two spin channels use their individual weights. Unverified single-channel layouts retain raw weights.

## 4.5.2 · 2026-11-25

- Right-click a loaded file and choose **Associate unit cell** to link an XYZ trajectory or CP2K optimization or MD output to a CIF, CP2K input or restart from the same calculation. You can attach the cell before or after the output. Periodic images appear in the primary cell. Original coordinates, atom indices and energies remain available per frame. Projects remember the source. Variable-cell runs require a cell for each frame.

## 4.5.1 · 2026-11-25

- CP2K energy curves show optimization summaries and the final energy reevaluation by default. Expand **other force evaluations** in the tree or enable **Show all energy evaluations** to see trial steps. When every point has coordinates, the horizontal axis uses trajectory frame numbers and marks the final reevaluation separately.
- The optimization status recognizes CP2K’s L-BFGS convergence marker and identifies the criterion used. The reported gradients and standard thresholds remain visible.

## 4.5.0 · 2026-11-25

- New `.lele` projects use editable UTF-8 JSON. Coordinates, cell vectors, field grids and orbital coefficients are numeric. Complex numbers use real and imaginary pairs. Find `"name": "positions"` to edit Cartesian coordinates in Å under `values`, then reopen the file. Older ZIP/NPY projects open directly. Use **File → Save project as** to convert them to text.
- **Field → Planar slice**, **Edit → Fit selected plane** and **Edit → Crystal tools → HKL planes** support 1–100 contour levels, with 7 by default. Enable contours, adjust **Contour levels** and toggle **Show contour values**. Levels span the sampled range uniformly, restricted to its overlap with a fixed color scale when active. Projects retain each HKL and fitted plane’s settings.
- The **Edit** tab groups reflection, axis rotation, dihedral editing, resetting the origin and axes, vacuum adjustment, plane fitting and alignment. **Axes** retains ±45° rotations in three bases. **Atoms** keeps box selection and Ctrl+Shift+B. **Files** offers scan and geometry curves, trajectory alignment, vibration modes and existing NEB paths. Use **Crystal tools → Polyhedra** for coordination analysis. Duplicate menu entries were removed.

[Project format, slices and menu tests (Chinese)](verification/v4.5.0/README.md)

## 4.4.0 · 2026-11-24

- **Current selection** uses POSCAR Selective dynamics flags in Free X/Y/Z. T means free, F means fixed and a dash means unknown. The panel identifies the Direct or Cartesian basis.
- For either POSCAR coordinate mode, **Merge all** groups original atoms by the first appearance of each element. **Merge adjacent** combines only neighboring atoms of the same element. New atoms form separate groups after the originals in their current order, including after index edits or project reloads. Adding O, O and H separately to Fe₃O₄ gives `Fe O O H` and `3 4 2 1` with either option.
- Use **Field → Select orbital** for FCHK or Molden molecular orbitals. The table lists indices, occupations and energies by spin. WAVECAR’s **Select band** lists bands by spin and k-point, with coordinates where available. Click a row or enter an index.
- **Fit selected plane** covers the projected structure, visible cells and active field grid with a padded rectangle. Only the sampled region uses field colors. The rest retains the plane’s base color.

[Export, orbital selection and plane tests (Chinese)](verification/v4.4.0/README.md)

## 4.3.1 · 2026-11-24

- Both READMEs now focus on the application, manual, installation and project links. The release history collects version details and validation references.
- **Axes** groups rotation controls in one row. Choose axis position and type with mutually exclusive buttons and set XYZ length numerically or with the slider. The Labels, Boundary, Fragment, Atoms selection and Style panels reorganize common controls.
- Labels and Atoms retain the standalone ORCA index and remove the combined element/index option. New font selections use built-in fonts. Old projects still display saved combined labels and fonts.
- **Files** places geometry and energy/RMS curves side by side and retains scan curves. **Analysis** opens vibration filtering, orbital energies, NEB, GOAT and SOC. **Edit** keeps net charge and move-to-origin controls and removes duplicate selection and bonding buttons.
- **Boundary** stays active for periodic structures. **Reset to one cell** restores a single cell. Old projects with Boundary disabled open with one cell.

[Interface and project compatibility tests (Chinese)](verification/v4.3.1/README.md)

## 4.3.0 · 2026-11-24

- Center ESP color bars at half their previous width on mapped surfaces, field slices and image exports.
- Add Windows Desktop, Downloads, Documents and folders from Explorer Quick Access to the sidebar of open, save and folder dialogs. Explorer folders are read in the background when a picker opens.
- Rotate the current view in 45° steps from View or the Axes tab. Choose a screen axis, a Cartesian axis or a direct lattice vector. Each step turns about the displayed atom centroid and preserves the current zoom and projection.

## 4.2.3 · 2026-11-24

- After the welcome page paints, prepare the native canvas and the modules used by the first structure. A queued file can open as soon as the common components are available, while optional reader imports yield to the request.
- Open small, plain XYZ molecules with a bounded pair search. Reuse edge lengths for bond occlusion and repeated palette conversions when building molecular and periodic scenes.

## 4.2.2 · 2026-11-23

- Use the first two lights by default and start both highlight sliders at 47.
- Show **Add ESP extrema…** on ESP results and on documents with an ESP-mapped surface.
- Start basic positive/negative surfaces, ESP and electron–hole layers at 0.50 opacity.
- Default to opaque white for canvas captures, batch images, GIF frames and scientific plots. Preserve pure white during GIF palette quantization and restore the working view after export.

## 4.2.1 · 2026-11-23

- Keep ESP extremum values upright and facing the camera as their 3D anchors move across the view. Apply this to existing projects, picking and image exports.
- Reduce the extremum marker radius to 0.08 Å and use metallic gold.
- Add the online LELE Manual to the welcome page.

## 4.2.0 · 2026-11-23

- Delete a named user style from Style. Open documents retain their current appearance.
- Start ESP maps at −0.03 to +0.03 in the color field’s units. Omit the placeholder unit from color bars.
- Attach a four-column ESP extrema file from the Files context menu. Gold markers anchor editable one-decimal labels at the supplied points. Projects and image exports include both.

## 4.1.1 · 2026-11-23

- Calibrate the default Glossy material and three directional lights against the supplied VMD reference. Use neutral specular reflection and explicit per-instance diffuse RGB on atomic glyphs.
- Add an independent Highlight brightness slider to Style. Preserve brightness in style presets and projects. Older projects with the original default lights adopt the new defaults when opened. Custom light settings are retained.

[Three-light comparison with VMD](verification/v4.1.1/LELE_v4.1.1_Highlights.png)

## 4.1.0 · 2026-11-21

- Use Ctrl+F to fix selected atoms, Ctrl+Shift+F to release them and Ctrl+Alt+F to select all fully fixed sites in the current frame. Export the flags to POSCAR and Gaussian GJF or recover printed constraints from supported outputs.
- Open two local fields from Analysis to map ESP on density or display electron and hole surfaces. VASP ESP uses total charge density and the positive-probe scalar potential from an ionic + Hartree LOCPOT.

[Workflow and file formats (Chinese)](docs/FEATURES_v4.1.0_CN.md)

## 4.0.1 · 2026-11-20

- Determine lattice validity from the periodic rows. Compute minimum images, neighbors, short contacts and fragment connectivity in valid one- and two-dimensional lattices with singular full cells.
- Preserve the source cell in boundary display, image picking, fragment supercells and Cartesian edits. Miller planes use the full-cell validity check.
- Add 12 redistributable periodic-geometry cases with exact reference results and an independent calculator.

[Scientific reference data](verification/scientific/README.md)

## 4.0.0 · 2026-11-20

- Read common CUBE scalar blocks with an optional x64 C++ parser. Size the import budget from available memory, share the VTK scalar buffer and reuse contours when field content and levels match.
- Index OUTCAR records and stream numeric tables and shielding sections. Locate a WAVECAR companion's last complete structure while retaining printed lattice, energy and source-line associations.
- Parse standard XDATCAR and XYZ coordinates as float64 in native code. Large trajectories use file-backed, independent source and editable coordinates. Update visible coordinate rows during playback and populate the Atoms tab when opened.
- Validate full-complex WAVECAR bases in bounded vectorized blocks, reuse matching spin and k-point layouts and reduce FFT temporaries. Coefficients remain accessible by band.

[Performance measurements (Chinese)](verification/v4.0.0/README.md)

## 3.18.0 · 2026-11-20

- Mirror selected atoms across a Cartesian plane through the selection centroid or the origin. YZ is the default plane.
- Right-drag to rotate the view about the centroid of all atoms. Alt + right drag rotates the moving fragment about its own centroid.
- Adjust specular highlight width in Style with live updates. Presets, projects and image exports use the same material.
- Browse local files in Apply new coordinates. The dialog shows the coordinate source and the input to update, supports either direction and keeps a backup. POSCAR and CONTCAR targets retain per-row selective dynamics, append all-free rows or truncate from the end.

## 3.17.0 · 2026-11-18

- Associate CP2K geometry/cell optimization or MD outputs with position trajectories from the loaded-files menu. Link xTB optimization cycles, gradient norms and orbitals to their XYZ geometries.
- Retain sparse trajectory mappings in curve selection, CSV export and portable projects.
- Copy the selected text or the whole Results / info panel with Ctrl+C. Remove the raw source text panes and the global-index explanation in Atoms selection.

[User guide (Chinese)](docs/FEATURES_v3.17.0_CN.md)

## 3.16.0 — 2026-11-18

- Reuse VTK atom and bond geometry during Alt + right-drag fragment rotation, including periodic images. Coalesce pointer paints and retain the final mouse displacement.
- Read DIM-GROUP XSF structures and named real-space 3D grids, with skew bases, endpoint sampling, multiple datasets and signed isosurfaces.
- Distinguish eleven common elements in the default palette and use the same palette for element selection swatches.
- Center the three Style sliders on their default physical values while retaining their previous ranges and per-document settings.
- Apply a neutral gray main-window title bar.

[User guide (Chinese)](docs/FEATURES_v3.16.0_CN.md)

## 3.15.0 — 2026-11-17

- Correct molecular CUBE periodicity and the second electron/hole layer. Preserve the selected Boundary images for measurements.
- Embed live VMD-style field mapping controls in the surface-layer editor. Correct out-of-range source switches and simplify scalar bars.
- Select the final optimization frame for Scan step parents.
- Add loaded-document rename, unload and open-folder context actions.
- Remember cropped PNG export choices and omit scene axes while cropping.
- Inherit main-canvas appearance in NEB caterpillar surroundings while preserving path atom styling.
- Keep dialogs above their parent window only.

[User guide (Chinese)](docs/FEATURES_v3.15.0_CN.md)

## 3.14.0 — 2026-11-13

- Confine zero-based ORCA atom indices to Label / Atom labels modes. Use one-based atom indices in coordinate tables, editors, selection controls, tooltips and exported analysis tables.
- Add a synchronized angle slider and live, non-destructive canvas preview for selected-axis rotation. Cancel preserves source geometry. Rotate commits one undoable edit, and changed sources invalidate an open preview.
- Reduce the default atom-size slider from 47 to 45 and bond thickness from 6 to 5. Add selected-atom size multipliers that persist through projects, replication and image export.
- Place the application menu above the left sidebar, returning the remainder of that row to the canvas.
- Add alternating periodic copies in 0, +1, −1, +2, −2 order. Boundary remains display-only. Build supercell adds real atoms and enlarges the cell, with preserved source coordinates, origin-aware outlines, connectivity and undo.

[User guide (Chinese)](docs/FEATURES_v3.14.0_CN.md)

## 3.13.0 — 2026-11-13

- Remove the ORCA-number column from Current selection while retaining it in other index tools.
- Add documented atom-selection expressions for elements, index ranges, booleans and nearest-selected-atom distance, including periodic minimum images, cancellation and undo.
- Present menu forms, help, file/color pickers and analysis windows as topmost modeless dialogs. Guard source-dependent acceptance against changed documents, geometry, selection and nested editor lifetimes.
- Wait for the complete visible welcome paint, automatically preload common readers/ASE/SciPy dependencies, then warm the hidden VTK context and common rendering pipelines before Ready.

[User guide (Chinese)](docs/FEATURES_v3.13.0_CN.md)

## 3.12.0 — 2026-11-12

- Sort each multi-file import batch by Windows logical filename ordering on Windows, with a natural numeric fallback on other platforms. Preserve the resulting order in the Files tree.
- Discover supported scientific files recursively in dropped folders, with cancellation, deduplication and bounded format probes off the GUI thread.
- Add File → Convert all and Export PNG all for remembered per-document frames/views, unique output filenames and cancellation/failure summaries.
- Explicitly invalidate the active VTK camera after restoring its fields, preventing cached matrices from rendering the previously viewed document until the next mouse gesture.
- End interrupted native drags on focus loss and file switches. File headings restore the last viewed frame while explicit geometry nodes retain their selected frame.

[User guide (Chinese)](docs/FEATURES_v3.12.0_CN.md)

## 3.11.0 — 2026-11-12

- Remove the redundant Selected labels buttons. Retain all modes in the atom appearance Label dropdown.
- Add explicit zero-based ORCA atom numbering to labels, atom/coordinate/selection views and atom-index controls, alongside existing one-based indices.
- Add global-index and ORCA-index range selection to Atoms selection. Combine filled rows without duplicate atoms.
- Copy the selected coordinates as an XYZ body with original Cartesian positions and no header or recentering.
- Rotate connected fragments around an atom-defined axis, or set a selected four-atom dihedral, with undo and preserved connectivity.
- Group ORCA relaxed scan optimization histories by scan step. Plot final endpoint energies separately and support simultaneous coordinate paths, incomplete-point markers, source-geometry navigation and CSV export.

[User guide (Chinese)](docs/FEATURES_v3.11.0_CN.md)

## 3.10.0 — 2026-11-11

- Replace Current selection's table with copyable, space-aligned monospace plain text. Retain occupancy, coordinates and constraints, and defer hidden-panel formatting.
- Open the application maximized while retaining normal window restoration.
- Add View → a/b/c along the displayed direct lattice vectors, including oblique cells and trajectory display rotation. Disable these views without a valid periodic cell.
- Show the original walking Lele artwork above every existing import, processing and export progress bar. Its horizontal position follows reported progress. Unknown-duration work walks in place.
- Lower the default Chemcraft bond-distance multiplier from 1.00 to 0.88, synchronizing slider and numeric input while retaining explicitly saved project settings and manual bonds.
- Follow-up validation covered all 16 previously skipped entries. All 19 resulting tests passed.

[User guide (Chinese)](docs/FEATURES_v3.10.0_CN.md) · [Supplemental validation (Chinese)](docs/EXTERNAL_VALIDATION_v3.10.0_CN.md)

## 3.9.1 — 2026-11-11

- Draw selected atoms with continuous closed green rings, retaining their existing width and camera-facing behavior.
- Prefix POSCAR export filenames with POSCAR, normalizing existing prefix case without duplicating it. Check overwrite after filename normalization.
- Ask whether to group equal elements for Direct and Cartesian POSCAR export. Group only an export copy in stable first-appearance order after occupancy projection, retaining per-atom constraints. Choosing **No** preserves existing species blocks and atom order.

[Fix details (Chinese)](docs/FIXES_v3.9.1_CN.md)

## 3.9.0 — 2026-11-11

- Add scalar-field addition and subtraction with explicit channel selection, compatible-grid validation, source provenance and derived-field project/export support.
- Rename Selection to Current selection and add Atoms selection after Fragment. Element-local one-based indices/ranges select atoms across element rows, including mixed-occupancy sites.
- With the canvas focused, press a digit from 1 to 9 to recall a fragment, Ctrl plus the digit to replace it, or Shift plus the digit to add the selected atoms. Preserve existing fragment metadata, undo and atom-identity remapping.

[User guide (Chinese)](docs/FEATURES_v3.9.0_CN.md)

## 3.8.0 — 2026-11-10

- Add PARCHG-based constant-height and constant-current isodensity STM maps, normal sampling for skew cells, spin channels, map repeats and scientific-data export.
- Simulate powder XRD from structures, including mixed occupancies, atomic scattering factors, explicit reflection multiplicities, LP/B factors and broadened profiles.
- Prefer SVG for plot exports. Unify raster resolution and smoothing across plotting windows, legend and NEB illustrations.
- Add movable, rotatable world-space canvas text with undo, per-document project persistence and PNG/GIF export.
- Cache fragment geometry during Alt-middle translation, rebuilding the complete view only after the gesture.
- Move Field controls to the sidebar, block wheel changes to combo/spin editors, remove GBW loading and conversion, and append structure-export suffixes consistently.
- Adjust default atom/bond sizes and palette, use VMD lime/cyan3 surfaces at 90% opacity, thicken selected-atom halos and add four independently switchable directional lights (two initially enabled).

[User guide (Chinese)](docs/FEATURES_v3.8.0_CN.md)

## 3.7.0 — 2026-11-10

- Hide isosurface portions inside through-depth screen rectangles without changing sampled fields. Exact mesh subtraction handles crossing triangles, mapped colors and Boundary copies. Masks follow model coordinates, remain per-document and support undo, restore and project persistence.
- Merge the three duplicate crystal menu entrances into Edit → Crystal tools. New HKL planes default to Show only, with opacity applied to faces, slices, contours and edges.
- Add Isosurface signs → None, including custom layers, while retaining loaded fields and independent planar slices.
- Extend fitted planes across the displayed cell/Boundary, finite field or full molecular extent. Sample the active scalar field on arbitrary HKL/fitted planes, with color ranges, ELF defaults, contour lines, legends and adjustable resolution.
- Assemble VASP NEB paths from several loaded outputs in explicit image order, consistently selecting printed final-frame E0 or TOTEN. Show energy/path tables, CSV and curve exports, plus interactive caterpillar views with specified atoms and a selectable surrounding reference frame.
- Validate fixed cells and atom sequences, reject invalidated final-frame energies, unwrap periodic displacement steps and keep trajectory guide lines separate from chemical bonds. Preserve existing source data and deferred startup after the first paint.

[User guide (Chinese)](docs/FEATURES_v3.7.0_CN.md)

## 3.6.0 — 2026-11-10

- Split the lower area into three resizable panes. Add a lazy Selection table with compact source indices, occupancy components, Cartesian/fractional coordinates and explicit fixed-axis flags.
- Save named fragments per frame. Select, delete or stably move them to the beginning/end of atom order. Remap occupancies, constraints, appearances, bonds and source identities, refresh both coordinate tables and retain undo/project support.
- Read verified fixed-atom syntax across supported calculation inputs, with Cartesian/Direct basis and explicit unknown states. Preserve printed QE/xTB flags in existing output scans without another full-file pass.
- Add File → Apply new coordinates for loaded Gaussian, ORCA, NWChem, CP2K, QE, SIESTA and POSCAR inputs. Replace only structural text. Preview and independently parse the result before an atomic write with a unique original-file backup and stale-preview checks.
- Preserve target settings and units, use a 30 Å cubic cell for molecular sources applied to periodic templates, and retain molecular target semantics. Leave parameters untouched if external files, jobs or individual atom identities cannot be verified.
- Fix reader compatibility for Gaussian Cartesian freeze columns and numeric syntax, ORCA Bohr/%coords records, NWChem molecular Cartesian units and QE explicit lattice units. Preserve prior CIF/drop, CHGCAR, Boundary and performance fixes.

[User guide (Chinese)](docs/FEATURES_v3.6.0_CN.md) · [Supported constraints (Chinese)](docs/CONSTRAINTS_v3.6.0_CN.md)

## 3.5.7 — 2026-11-10

- Normalize legal CIF screw-axis parentheses/underscore typography such as P2(1)/c and P2_1/c before ASE database lookup. Preserve explicit symmetry operations, coordinates, cell settings and occupancies. Do not substitute P1 for unknown groups.
- Return from native file-drop events before filesystem checks, parsing or rendering. Use copy-only file import and read CIFs in the background even when small.
- Present import failures with nonmodal messages after releasing active loader/progress state, allowing queued files to continue and preserving shutdown/cancellation behavior.

[Fix details (Chinese)](docs/FIXES_v3.5.7_CN.md)

## 3.5.6 — 2026-11-10

- Read CP2K restart-writer continuation records correctly, including wrapped constraints, KIND aliases and fractional coordinates. Retain restart step/time and identify expanded XC functional settings without inventing a trajectory or energy.
- Complete CP2K output summaries with printed basis/potential and DFT+U settings, Quickstep/SCF parameters, MD setup and state. Preserve missing LOW-print metadata explicitly and associate printed MD records with the correct energy evaluation.
- Make every Atoms column manually resizable. Widen Atom / show, use a compact Occ. % column, and retain manual column widths through refreshes. Replace hexadecimal color labels with square swatches throughout appearance controls and use American Color consistently in UI text.
- Keep all lower-panel action buttons at their natural width, including custom font selection and Boundary Apply/Reset. Preserve color selections separately from button text.

[Fixes and validation (Chinese)](docs/FIXES_v3.5.6_CN.md)

## 3.5.5 — 2026-11-09

- Limit the width of lower-panel editors to 90 logical pixels for ordinary values and dropdowns and 140 for high-precision isovalues. This includes numeric spin boxes and hidden WAVECAR controls. Preserve native internal line editors and their buttons.
- Keep Boundary numeric columns grouped on the left and Apply next to the positive isovalue input. Prevent forms from stretching regular fields while retaining the 265-pixel slider cap.
- Retain all 3.5.4 Boundary surface fixes and prior startup/large-file performance improvements.

[Layout corrections (Chinese)](docs/LAYOUT_v3.5.5_CN.md)

## 3.5.4 — 2026-11-09

- Repeat cell-sized finite CUBE isosurfaces with Boundary atom copies. Keep display instances separate from physical periodicity, without adding wraparound samples or changing the source grid.
- Repeat finite-surface color mappings in the source instance coordinates, so copied surfaces retain their colors. Preserve the existing periodic CHGCAR seam/clipping path.
- Cover actual Boundary Apply/Reset, both signs and custom layers, oblique/negative cell ranges, source-data preservation and mismatched-grid warnings.

[Boundary corrections (Chinese)](docs/BOUNDARY_v3.5.4_CN.md)

## 3.5.3 — 2026-11-09

- Start the sidebar at its existing 295-pixel minimum and give window expansion space to the canvas. Retain manual sidebar resizing.
- Keep sidebar and lower-tab combo boxes at 90 logical pixels, with full-width option popups and current-value hover text. Cap horizontal sliders at 265 pixels while allowing narrow form rows to shrink them.
- Wrap Style help text to keep the minimum-width sidebar free of horizontal overflow. Preserve v3.5.1 startup/large-file optimizations and v3.5.2 renamed-CHGCAR detection and reading speed.

[Layout notes (Chinese)](docs/LAYOUT_v3.5.3_CN.md)

## 3.5.2 — 2026-11-09

- Recognize VASP charge grids by POSCAR header, coordinates and grid records even after renaming. Keep ordinary structures and their velocity blocks distinct. Support common copied filenames.
- Parse VASP scalar fields in bounded NumPy chunks, retaining augmentation boundaries, spin channels, grid ordering, units, malformed-data rejection and cancellation.
- Verify renamed loading with the supplied CHGCAR and add background-import/field-control regression coverage. Include a reproducible benchmark and validation report.

[CHGCAR fix and benchmarks (Chinese)](docs/CHGCAR_v3.5.2_CN.md)

## 3.5.1 — 2026-11-09

- Delay ASE's full IO registry, SciPy spatial routines and image-export libraries until needed. Start background loading after the first paint. Cache successful Windows dependency verification and invalidate it when the installation changes or a launch fails.
- Parse CUBE scalar data in bounded NumPy blocks, including very long physical lines, with complete channel/axis/unit handling and strict invalid/truncated-data checks.
- Batch XYZ and XDATCAR coordinates through NumPy, retaining Fortran exponents, repeated/variable cells, source records, extended-XYZ fallback, cancellation and frame edit independence.
- Reduce unrelated regular-expression work in VASP and CP2K output readers. Decode shared output text in chunks and quickly exclude absent NMR tables after checking the complete source.
- Add reproducible benchmarks and regression checks. Retain all v3.5.0 features, numerical precision, trajectory frames and the configured limit on grid points.

[Benchmarks and validation (Chinese)](docs/PERFORMANCE_v3.5.1_CN.md)

## 3.5.0 — 2026-11-09

- Add per-atom Global / Ball and stick / Space filling / Sticks / Wireframe styles in Atoms. Each ordinary bond half follows its endpoint. Preserve color, opacity, labels, matching-frame updates, boundary images, undo and project snapshots.
- Order element groups by retained file/component occurrence, collapse on a newly activated document, and reveal the exact source atom when its Coordinates name is double-clicked.
- Move Axes, Labels, Field and Boundary to the lower left, and the three data tabs to the lower right. Open Crystal tools and Dipole from View in reusable windows. Enter in numeric editors no longer activates export buttons.
- Read NMR total shielding records from Gaussian, ORCA, NWChem, VASP CSA tables, CP2K SHIFT files and QE/GIPAW output. Keep multiple datasets and source numbering. Distinguish VASP ISO_SHIFT and ISO_SHIELD and separate G=0/core variants. Property-only files need no invented geometry.
- Add element-specific NMR tables, full printed tensors, explicit reference shieldings, stick/Gaussian/Lorentzian spectra, descending chemical-shift axes, CSV and PNG/SVG export. Save references and results in projects. Source-atom navigation requires a verified matching frame. Guard against undersampled narrow peaks and run large spectrum calculations with progress feedback.
- Retain all v3.4.0 acceptance fixes, field overlays and ESP color mapping. Add synthetic NMR examples and regression coverage.

[User guide (Chinese)](docs/FEATURES_v3.5.0_CN.md) · [Validation (Chinese)](docs/VALIDATION_v3.5.0.md)

## 3.4.0 — 2026-11-05

- Fix FCHK / non-frequency Molden snapshots missing calculation stages, and tolerate stage-less legacy project metadata. Do not infer optimization convergence from a snapshot.
- Fit the first generated molecular/WAVECAR field and refresh camera clipping after scene changes.
- Repeat periodic isosurfaces with Boundary, including shifted ranges, oblique cells and translated grid origins. Clip to the displayed cell range. Never periodically replicate a nonperiodic field.
- Add atomic attachment of compatible CUBE / VASP grids to the current document, multiple source fields per surface layer, and Cartesian trilinear scalar color mapping at surface vertices.
- Add red-white-blue / reversed / Viridis palettes, automatic symmetric or fixed limits, explicit source units, optional color scales and coverage warnings. Preserve mappings through transforms, document switching, projects, PNG and GIF export. ESP mapping uses values sampled from an imported field. LELE does not calculate the potential.
- Include independent acceptance regressions, analytical mapping tests and portable example projects.

[User guide (Chinese)](docs/FEATURES_v3.4.0_CN.md) · [Validation (Chinese)](docs/VALIDATION_v3.4.0.md)

## 3.3.0

- Added independent isosurface styles and multiple levels on the active dataset, grid-aligned planar slices and CUBE field export.

## 3.2.1

- Validated full-complex scalar WAVECAR reconstruction against real output. Added orbital-field selection and explicit GBW companion-output fallback.

## 3.2.0

- Added Gaussian FCHK, Molden wavefunction, CUBE multi-dataset and VASP volumetric import and visualization, plus WAVECAR metadata and ORCA GBW conversion support.

[Supported formats and limitations (Chinese)](docs/FORMAT_SUPPORT_V3.2_CN.md)

## 3.1.0 — 2026-11-04

- The new **Occupancy %** column in Atoms displays 100% for fully occupied components and the corresponding percentage for partial occupancies. Remove bracketed multi-element compositions from the atom-name column.
- List every site component under its own element, including a minority element not present among the representative species. Mixed Mn/Sn components get separate Mn and Sn rows with their own palette colors, the same source-site index and identical coordinate tooltips.
- Refresh groups when components are added or removed, refresh percentages when only probabilities change, and preserve current component focus. Selection and existing per-site appearance controls deduplicate shared site IDs. Source coordinates/counts, weighted composition and CIF/project/maximum-occupancy exports remain consistent.

[Usage and validation](docs/VALIDATION_v3.1.0.md)

## 3.0.4 — 2026-11-04

- Show each mixed/partial site's components and vacancy in its Atoms row. Mark coordinate-table site names with `*` and show the complete occupancy in row tooltips, retaining the compact four-column layout, original coordinates and one row per source site. Include minority elements in the element-color selector.
- Ask “Use the most occupied element” or “Cancel” before non-CIF mixed-site exports. With confirmation, export an ordered copy using the most occupied element at each site, full occupancy, stable tie handling and original site order. Ignore partial vacancy fractions and omit completely vacant sites. Rebuild POSCAR species blocks and retain surviving selective-dynamics flags. Preserve the editable source model, its occupancies, selection and undo history.
- Keep CIF/project occupancy roundtrips unchanged. Cancellation does not open the save picker or write a destination. Programmatic exports retain the conservative default unless `occupancy_policy='maximum'` is explicit.

[Usage and validation](docs/VALIDATION_v3.0.4.md)

## 3.0.3 — 2026-11-04

- Add an Element / occupancy tab to the atom right-click dialog, alongside the existing index and swap controls. Edit multiple element/fraction rows, add or remove rows, and display the total and remaining vacancy. Reject invalid elements, duplicate rows, non-finite/negative fractions and totals above one.
- Change only the clicked site in the active geometry frame, preserving positions, indices, other frames, appearance and existing bond topology. Update site composition, rendering and POSCAR species blocks. Clear calculated frame energy/force/spin values and detach an old volumetric grid. Ctrl+Z restores the original frame and grid.
- Preserve all components and vacancy fractions in CIF/project roundtrips. Retain the existing rejection of mixed/partial-occupancy POSCAR, XYZ and GJF export. A representative display/bonding element does not implicitly select an ordered export model.

[Usage and validation](docs/VALIDATION_v3.0.3.md)

## 3.0.2 — 2026-11-04

- Add Labels / Indices / Both / Hide shortcuts in Atoms for the selected atoms. Preserve global label settings, matching-frame appearance, project persistence and undo.
- Show periodic atoms on both outer cell faces, four edge images or eight corner images. Keep source IDs, counts and coordinates unchanged. Repeat bonds, manual hydrogen links, labels and Bloch displacements with the displayed images.
- Initialize each newly opened document with its own enabled one-cell Boundary. Restore an existing document's saved range when switching back, and preserve project settings.
- Parse SIESTA FIRE/CG/MD move records into calculation results and energy curves. Pair fractional coordinates with the lattice printed for that move, distinguish initial/final unrelaxed coordinates from evaluated structures, and retain unmatched energies as results without borrowing a geometry. Preserve printed E_KS and final total/free-energy provenance separately and use eV in results views.
- Add the VESTA atom-color palette, derived from the official 3.5.8 RGB table, shared by atoms, element-colored bonds, color controls and legends.

[Usage and validation](docs/VALIDATION_v3.0.2.md)

## 3.0.1 — 2026-11-04

- Use one frame-tree formatter for initial creation and selection refresh. OUTCAR optimization records keep their printed Step numbers, energies and convergence status. Plain trajectories keep Frame labels, and custom NEB/conformer labels are preserved.
- Open new multi-frame documents at the last available structure and use that structure when selecting the file node. Explicit frame selections and saved project frame indices remain available. Long trajectories still expand only the required page.
- Enable boundary display by default in both rendering options and the checkbox. The initial range remains one original cell, and manually disabled settings persist across frame navigation.
- Keep world-origin crystal axes, explicit fragment previews, aligned cell outlines and saved camera clipping compatible with the default one-cell boundary.

[Usage and validation](docs/VALIDATION_v3.0.1.md)

## 3.0.0 — 2026-11-03

- Default PNG saving to 4× canvas resolution with Smooth edges enabled.
- Update application and package version to 3.0.0.

[Validation (Chinese)](docs/VALIDATION_v3.0.0.md)

## 2.13.6 — 2026-11-03

- Fix high-resolution PNG corner axes shrinking or clipping at 3×/4× with smooth edges. Capture independent overlay renderers, actors and text properties so orientation-widget callbacks cannot reframe tiled exports or corrupt live billboard caches.
- Fit complete XYZ/abc corner labels inside their viewport with glyph-based pixel margins. Re-evaluate after camera rotation, font changes and canvas resizing, while keeping arrow geometry and scene bounds independent of text layout.
- Add rendered-image regressions for all 1×–4×/smoothing combinations, label margins at multiple fonts/rotations, and overlay restoration after failure.

[Validation (Chinese)](docs/VALIDATION_v2.13.6.md)

## 2.13.5 — 2026-11-03

- Set default Ball and stick bond thickness to 7 and enlarge Default-palette H display radii by 15%, sharing the same radius between glyphs, labels, picking, selection and the legend.
- Mix a further 5% white into the current Default colors (approximately 14.5% white relative to the original palette).
- Add PNG resolution choices of 1×/2×/3×/4× or a custom width, with 3× and smooth edges enabled by default. Use supersampling, Lanczos downsampling, finer export meshes and scaled annotations. Restore the live scene after capture and replace an existing file only after a successful save.

[Validation (Chinese)](docs/VALIDATION_v2.13.5.md)

## 2.13.4 — 2026-11-03

- Rename the Atom colours palette from Sibyl to Default and soften its source colors by mixing in 10% white, consistently across atoms, element-colored bonds, legends and the color editor. Keep the original reference RGB table intact and accept the former palette name in saved presets and projects.
- Reduce default ball-and-stick atom size from 60% to 50% and bond thickness from 11 to 9. Initialize sliders from the render options. Keep pure-white background and Glossy lighting.

[Validation (Chinese)](docs/VALIDATION_v2.13.4.md)

## 2.13.3 — 2026-11-03

- Keep the footer at its native editor height while measurement controls are hidden, so selecting two to four atoms or clearing selection never changes the canvas size. Derive the height from polished Qt control size hints for the active font/style.
- Use pure white (#FFFFFF) for new render options, the default Classic ball and stick preset, and the Light background button.

[Validation (Chinese)](docs/VALIDATION_v2.13.3.md)

## 2.13.2 — 2026-11-03

- Parse PQR ATOM/HETATM whitespace fields consistently, with optional chain IDs, tabs, large coordinates and a separate fixed-column fallback. Preserve elements and coordinates from the same record layout. Flag malformed atom rows so users can identify missing atoms. Distinguish common biomolecular atom labels from ion element names.
- Share normalized CUBE header input between legacy atom conversion and native field loading. Support all-negative Angstrom grid counts without rewriting source files. Use consistent units for atoms, origin, voxel vectors and cell. Preserve scalar field values, signed atom-count labels, ASE field ordering and CASTEP boundary-plane handling.
- Retain valid CUBE geometry when the field is incomplete, too large or multi-channel, with an explicit availability note. Reject invalid/mixed grid units and propagate cancellation.
- Add PQR/CUBE regression and export/project checks. Retain the full-acceptance independent assertions.

[PQR and CUBE fixes (Chinese)](docs/FIX_PQR_CUBE_v2.13.2_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.13.2.md)

## 2.13.1 — 2026-11-03

- When importing a skew-cell CIF at a periodic face, keep wrapped matching coordinates within the KD-tree’s half-open `[0,1)` interval when floating-point remainder rounds to 1. Do not move source Cartesian coordinates.
- Write native CIF site components with double-precision round-trip occupancies and coordinates. Preserve minority-component source row order, including interleaved rows, and append new component rows after existing ones. Keep strict overoccupancy validation and P1 symmetry-expanded export.
- Preserve surviving atom identities on paste. Assign fresh identities to added atoms and supercell replicas. Geometry monitors and appearance synchronization use partial validated identity mappings so an unrelated deleted/replaced atom does not redirect an O–H monitor. Selected alignment/vibration/coordination atoms use the same mapping, while missing identities remain unavailable.
- Preserve original per-atom POSCAR block membership when reindexing. Independent adjacent blocks of the same element stay separate. Carry block and CIF component-row metadata through projects, deletion, reindexing, clipboard operations and supercells.
- Retain the independent 11-case delta acceptance unchanged and add 31 regressions. The full Linux suite passed 912 tests and 78 subtests with private examples enabled. Recheck production Qt/VTK defaults, axes, index dialogs, vacuum, footer and selection outlines.

[Fix details (Chinese)](docs/FIX_DELTA_v2.13.1_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.13.1.md)

## 2.13.0 — 2026-11-02

- Default to Glossy lighting and the 111-element H–Rg palette extracted from the supplied Sibyl.tcl. Share palette lookup between native atom/bond rendering, legends and the color editor, including before a 3D view exists. Keep existing explicitly saved palettes, finishes and atom overrides.
- Remove the welcome-page Open a file / Ctrl+O button and the drop-a-structure hint. Retain File → Open, Ctrl+O, drag/drop, the parrot animation and shortcut table.
- Add an automatic axes basis, defaulting to true abc cell vectors for valid periodic structures and XYZ for molecules or invalid cells. Support explicit choices, per-document switching, native render exports and project persistence.
- Preserve current atom order in all five structure export formats and remove element sorting from both legacy POSCAR writers. Appended atoms retain addition order. Explicit reindexing still defines the current row order. Preserve the prior selective-dynamics and species-block fixes.
- Add 18 regressions and update startup/style assertions for the requested UI/default changes. The full suite passed 870 tests and 78 subtests with private examples enabled. Verify actual startup, periodic/molecular axis switching, the supplied RGB values and export order with the production Qt/VTK path.

[User guide (Chinese)](docs/FEATURES_v2.13.0_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.13.0.md)

## 2.12.1 — 2026-11-02

- **A1** Rebuild CIF site probabilities from each input species' unique symmetry orbit, merging periodic aliases and equivalent orbit representatives without losing minority species or double-counting redundant representatives. Preserve compositions and probabilities on CIF round trips. Reject conflicting equivalent occupancies.
- **A2** Retain per-atom, per-axis VASP selective-dynamics flags through import, edits, reindexing and projects. Write both Direct and Cartesian POSCAR without sorting atoms, preserving consecutive species blocks and constraints.
- **A3** Share validated source-identity mappings across geometry curves, appearance synchronization, display alignment, vibration selections, coordination trajectories and dipole fitting. New monitors capture their reference identities in projects. Unmappable targets leave gaps or are skipped.
- **B1** Confirming the existing vacuum is a true no-op, preserving energy, convergence and undo history. Keep the original precision when the dialog's rounded value is untouched.
- **B2** Retain confirmed slab surface projections after changing vacuum, so an external gap smaller than internal layer spacings can be reopened and edited. Store this evidence in projects and recognize matching v2.12.0 vacuum records.
- **B3** Queue summary alignment from actual window/status-bar layout events and apply pending layout geometry before calculating corrections.
- **B4** Infer P1 when an unnamed CIF explicitly supplies only identity operations, including Chemcraft input without occupancy columns. Report unnamed nonidentity symmetry without guessing a group.
- Retain the independent 12-case acceptance assertions and add 34 regressions. The full Linux suite passed 852 tests and 78 subtests with the supplied private examples. Native window/click/dialog checks pass. Preserve the unfilled green dashed selection outline.

[Fix details (Chinese)](docs/FIX_A1_B4_v2.12.1_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.12.1.md)

## 2.12.0 — 2026-11-02

- Preserve CIF fractional and mixed-site occupancies through symmetry expansion, projects, Boundary, supercells, deletion and the native clipboard. Render species-proportional sphere sectors and a pale vacancy sector. Include minority species in the legend, weighted composition and an unknown integer-electron parity. Preserve occupancy in CIF export and reject silent conversion to fully occupied calculation inputs.
- Add right-click atom index dialogs with 1-based move-to-index and two-selection index swap. Reorder coordinates, species, occupancies, force vectors, appearance and ordinary/hydrogen-bond indices together. Preserve current-frame scalar results and atom order in POSCAR export. Empty-space right-click still clears selection. Right-drag still rolls the camera.
- Detect slab outermost atomic planes and the largest periodic vacuum gap along the three cell normals. Adjust only the chosen cell vector's normal component, preserving all Cartesian coordinates, in-plane components and the other two cell vectors. Reject boundary-split slabs that cannot meet the fixed-coordinate requirement. Support undo and clear invalidated calculation data.
- Dynamically align the bottom summary with the coordinate-pane left edge as the window layout changes.
- Replace the selected-atom wire mesh with an unfilled, thick green dashed camera-facing outline. Preserve atom colors and center labels. Use explicit line gaps across native VTK backends.

[User guide (Chinese)](docs/FEATURES_v2.12.0_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.12.0.md)

## 2.11.0 — 2026-11-02

- To align an atom pair with a Cartesian axis in a periodic structure, use the nearest periodic bond and rotate the coordinates and lattice together. Keep the first atom fixed and co-rotate attached volume grids. Clearly label a/b/c as fixed-cell relative-geometry edits.
- Add origin/X/Z crystal reorientation with automatic proper rotation and Z-priority Gram–Schmidt axes matching the supplied rotation script. Accept a pasted row-vector rotation matrix, preview its values and reject collinear axes, scale, shear and reflection.
- Center periodic atom representatives around the selected origin with the complete lattice metric. Remap frozen ordinary/hydrogen-bond image shifts, preserve scalar energies and convergence for rigidly equivalent periodic structures, and rotate available QE force vectors.
- Preserve reorientation matrices in frame information and projects, support undo of cell/coordinates/grids, process nearest-image centering with background progress, and preserve atom order in reoriented POSCAR exports.
- Add synthetic geometry, live GUI, project/export round-trip, supplied-script convention and actual POSCAR1/POSCAR2 compatibility regressions. Retain the v2.10.1 acceptance fixes.

[User guide (Chinese)](docs/FEATURES_v2.11.0_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.11.0.md)

## 2.10.1 — 2026-11-02

- **A1** Require explicit QE BFGS convergence, with failed/max-step/error exits taking priority within their PWSCF job. Keep normal process completion separate from optimization status and retain convergence only on matching final-coordinate reprints.
- **A2** Independently read CP2K CELL and TOPOLOGY MULTIPLE_UNIT_CELL. Use the original unit cell for fractional coordinates and replica translations. Preserve CP2K's X-fastest replica order, atom kinds and periodic axes. Explain mismatched repeated-topology input compatibility in the import note.
- **A3** Support CP2K ANGLES as an ALPHA_BETA_GAMMA alias, including explicit degree/radian units. Report invalid angles to prevent incorrect orthogonal or degenerate cells.
- Retain the independent acceptance expectations as permanent regressions, correct the old QE success fixture, and extend coverage to failure priority, separate jobs, oblique cells, unequal repeats, invalid geometry and project round trips.

[Fix details (Chinese)](docs/FIX_A1_A3_v2.10.1_CN.md) · [Validation (Chinese)](docs/VALIDATION_v2.10.1.md)

## 2.10.0 — 2026-10-30

- Add dedicated QE PW input/results objects. Preserve parsed namelists, species, cells and source Rydberg energies. Retain variable-cell ionic histories and distinct final SCF evaluations, Cartesian force summaries and confirmed geometry convergence. Keep ASE-compatible unit conversion and the existing linear trajectory API.
- Recognize PHONON stdout independently of PWSCF, including nonstandard suffixes. Retain each q-point frequency set and its available reference without inventing displacement vectors. Keep frequency-only results usable when geometry is absent.
- Import normalized matdyn .modes as standalone results. Add explicit reference-structure, frame and alat association. Keep all q-point occurrences and complex vector components, without additional mass weighting. Do not merge PHONON and matdyn frequency sets.
- Animate phonons with Bloch phase across Boundary cells. Support polarization arrows, participation analysis, q-labeled frequency trees/CSV, project persistence and native PNG/GIF export. Keep reference coordinates and source results intact.
- Add synthetic and supplied-file coverage. Do not redistribute the four private input files. Include their acceptance record and production rendering.

[User guide (Chinese)](docs/FEATURES_v2.10.0_CN.md) · [Validation](docs/VALIDATION_v2.10.0.md)

## 2.9.0 — 2026-10-30

- Use Chemcraft's built-in GaussView-style compatibility palette as the new default, with its actual source named in the UI. A Gaussian-authored full RGB table remains unavailable. No claim of exact native GaussView matching is made.
- Use ordinary-bond upper limits extracted from Chemcraft b816bt, excluding hydrogen-bond records. Share pair lookup across finite and periodic connectivity, fragment operations and edits. Default distance multiplier is 1.00. Explicit pair rules, manual bonds and frozen edited graphs remain authoritative. Offer the earlier covalent-radius model separately.
- Use VESTA 3.5.8 Atomic radii for space filling, with Ionic and van der Waals alternatives. Space-filling size is independent of ball-and-stick size and defaults to 100%. Store these choices per document and in projects/presets. Restore legacy projects with their previous covalent-radius search model.
- Document numeric provenance, coverage and the limits of compatibility. Distribute extracted numeric facts and a reproducible extractor, without upstream application binaries or configuration files.

[User guide (Chinese)](docs/FEATURES_v2.9.0_CN.md) · [Validation](docs/VALIDATION_v2.9.0.md) · [Sources for colors, bonding and radii](docs/display_reference_data.md)

## 2.8.0 — 2026-10-30

- Import independent CP2K-compatible Molden vibration files by content, preserving reference coordinate units, mode numbers/frequencies and frozen zero vectors. Integrate animation, mode arrows, selection participation, GIF and project persistence. Keep standard MDL .mol reading separate.
- Replace the main-canvas atom-legend overlay with a nonmodal window containing only unbonded element samples and labels. Add independent PNG export and explicit refresh from the current structure. Legacy project flags remain readable without restoring the overlay.
- Preserve source units for optional Molden INT values and use the actual intensity unit in frequency tooltips.

[User guide (Chinese)](docs/FEATURES_v2.8.0_CN.md) · [Validation](docs/VALIDATION_v2.8.0.md)

## 2.7.0 — 2026-10-30

- Remove repeated history scans in CP2K, xTB, Quantum ESPRESSO and geometry-free NWChem module continuations. Retain complete frame and scientific records. Add parsing/cancellation phases for other supported outputs and streaming trajectories.
- Add delayed progress for project I/O, structure/CSV/PNG export, spectra, geometry curves, mode/coordination analysis and large view/table updates. Keep Qt/VTK work on the GUI thread with cooperative checkpoints.
- Show converged on identified successful geometry optimization frames. Clear stale status after structural edits and retain it through undo.
- **View → Atom legend** shows one unbonded sample per visible element in a fixed overlay. PNG and GIF exports include the legend. Documents and projects retain its settings.
- List both contact emails side by side on the welcome page. Document CP2K primary/replica logs and Molden vibration output organization.

[User guide (Chinese)](docs/FEATURES_v2.7.0_CN.md) · [Validation](docs/VALIDATION_v2.7.0.md)

## 2.6.0 — 2026-10-30

- Bond cutoff now supports 0.10–5.00 with a precise numeric field. Explicit changes rebuild automatic/frozen bonds for the active document, retaining manual ordinary/dashed overrides and element-pair rules.
- Move the atom/composition/contact summary and selection measurement into one bottom status strip. Use the freed space for the structure canvas.
- Edit selected distances, angles and dihedrals numerically (Enter/Set). Move the last-selected terminal bonded fragment rigidly. Reject rings, extra fixed-atom paths and infinite periodic networks without partial edits. Preserve image shifts and support undo. Clear stale non-rigid geometry energies.
- Parse scientific outputs in a cancellable worker even below 4 MiB. Long imports display phase, phase percentage and elapsed time. Structure/view attachment stays on the GUI thread.
- Speed up long ORCA optimizations with gated metadata matching, block coordinate conversion, indexed source-line/geometry lookup, optional-section checks and shared load-local source text. Retain all frames and original scientific values.

[User guide (Chinese)](docs/FEATURES_v2.6.0_CN.md) · [Validation](docs/VALIDATION_v2.6.0.md)

## 2.5.0 — 2026-10-30

- Remove the default 750-frame cap across native CP2K, VASP, Gaussian/ORCA, xTB, SIESTA and generic multi-image imports. Also remove cumulative xTB/NEB trajectory-record limits. Explicit caller-supplied API limits remain optional. The application supplies none. All loaded frames remain editable in memory.
- Stream native CP2K/plain XYZ and XDATCAR blocks with array-based numeric conversion. Preserve variable cells, Fortran exponents, incomplete-tail handling, source record mapping and extended-XYZ metadata through ASE.
- Share decoded output lines only within one load. Skip absent optional property sections. Scan VASP tags/species once and avoid repeated regex work on irrelevant CP2K SCF rows. Keep VASP E0-only and CP2K FORCE_EVAL policies.
- Replace per-leaf copies/hashes of whole frame sequences with shared indexes. Build long frame/energy tree entries on expansion in 256-record pages, retaining numeric navigation, playback, stage/NEB sequences and projects.
- Parse scientific files of 4 MiB or larger in a cancellable background worker. GUI/VTK updates remain on the main thread. Queued files retain their order, and cancelled imports do not attach partial documents.
- Add 22 long-file regressions. The full Linux suite passed 605 tests and 78 subtests. Eight supplied CP2K/VASP documents remain value-for-value identical to 2.4.0. Include reproducible synthetic parser benchmarks and validation notes.

[Long trajectory guide (Chinese)](docs/FEATURES_v2.5.0_CN.md) · [Validation and benchmarks](docs/VALIDATION_v2.5.0.md)

## 2.4.0 — 2026-10-30

- Add independent CP2K input/text-restart, stdout and standard XYZ readers. Read inline coordinates, cells/units/periodicity, KIND aliases, charge and multiplicity. Preserve settings-only inputs when coordinates are external or unsupported. Do not open referenced files or evaluate executable input.
- Retain all printed FORCE_EVAL energies and optimization gradients/steps with their thresholds and source units. Link only available coordinates. Keep geometry-free energy/gradient records and structure-only records. Separate concatenated CP2K runs. Do not infer trajectory cells from adjacent files.
- Convert standard CP2K XYZ E comments from Hartree to internal eV, preserving printed step/time metadata. Keep the last printed MO table per SCF evaluation, with independent orbital numbering for each k-point and spin channel.
- Add final TDDFPT energies, oscillator strengths, printed moment form, optional excitation amplitudes and raw k-point auxiliary fields. For KERNEL NONE, keep the reported component magnitudes without inferring arrows, phase or excitation coefficients. Preserve unknown/Berry forms as labeled source data.
- Add CP2K record curves and CSV, source-aware transition tables/CSV, results-only spectrum/export controls and portable project serialization for CP2K results.
- Add synthetic fixtures/project, inspected Qt previews and 32 CP2K regressions. The full Linux suite passed 583 tests and 78 subtests. The five supplied files pass isolated single-file loads, GUI/CSV and project round-trip checks. VASP E0-only behavior and prior features remain covered.

[CP2K guide (Chinese)](docs/FEATURES_v2.4.0_CP2K_CN.md) · [Validation](docs/VALIDATION_v2.4.0.md)

## 2.3.1 — 2026-10-30

- Use only VASP E0 from `E0=` in OSZICAR or `energy(sigma->0)` in OUTCAR. Remove fallback to TOTEN/F or energy without entropy, and remove energy-kind selection.
- Label result pages, overview columns and curves as E0. Curve CSV contains one energy column, energy_E0_eV, alongside frame/source-line and force fields. Missing E0 remains blank in CSV and a gap in the plotted curve. A structure without E0 keeps its geometry and any available force records.
- Open old .lele snapshots using the same E0-only policy, including saved mode references. Preserve energies already cleared by geometry editing. Retain original output text and source metadata independently of displayed energy.
- Add 9 E0 regressions. The full Linux suite passed 551 tests and 78 subtests.

[VASP E0 tests (Chinese)](docs/VASP_E0_v2.3.1_CN.md)

## 2.3.0 — 2026-10-29

- **Crystal → Pair rules** supports minimum and maximum distances by element pair, wildcards, switches for individual rows, separate controls for ordinary bonds and directed coordination, and an option to use only listed pairs. More specific rows win, then the last row. Explicit Apply rebuilds all document frames, keeps manual bond overrides and supports undo. Geometry editing still preserves frozen bonds.
- **Analysis → Coordination / polyhedron analysis** reports coordination numbers, periodic ligand distances and image shifts, hull volumes, Baur distortion, Hoppe ECoN and, where applicable, quadratic elongation and angle variance for tetrahedra and octahedra. Export summaries, ligands and frame-linked trajectory curves to CSV, retaining zero coordination and gaps when atom sequences or metric applicability differ.
- Add portable .lele project snapshots with all loaded structures and parsed scientific results, edited topology, atom appearance, per-document display options/cameras, cuts, alignment, geometry parameters and paused active modes. Retain source-text previews up to 180 KB. Source files are optional on restore. Open appends restored documents, preserving work already in the session.
- Use atomic writes and a fixed data-class registry with JSON and numeric NPY arrays. Loading does not use pickle or extract files. Validate before updating the open session. Preserve existing PNG shortcuts.
- Fix transient out-of-range frame access during settings synchronization when changing from a long trajectory to a shorter file. Keep the text preview in sync for programmatic document changes.
- Add a portable two-document example, native/Qt previews and 45 regressions. The full Linux suite passed 542 tests and 78 subtests. Actual VASP snapshot checks preserve all coordinates, cells, energies and modes without source files. The synthetic saved/restored native view is pixel-identical.

[User guide (Chinese)](docs/FEATURES_v2.3.0_CN.md) · [Validation](docs/VALIDATION_v2.3.0.md)

## 2.2.0 — 2026-10-29

- Add Crystal → HKL planes with Miller indices, signed offsets in d or Å, below/above cuts, finite-thickness slabs, multiple-plane intersections, translucent plane faces/edges, automatic centering and normal camera views.
- Use reciprocal-cell normals for skew lattices. Clip atom glyphs, ordinary bonds, polyhedra and scalar isosurfaces in the same display coordinates, including Boundary copies and trajectory alignment. Filter labels and atom selection by the retained center region. Source coordinates/exports stay intact.
- Add Polyhedral style and a VESTA-inspired preset. Search explicit central and ligand elements using covalent radii or a distance range. Complete periodic ligand shells and repeat center polyhedra with Boundary. Render translucent hull faces, true face edges and optional corner atoms with original atom IDs.
- Render planar ligand shells as polygons. Omit collinear shells. Exclude coplanar triangulation diagonals from edges. Use center atom colors and retain ordinary manual/frozen bonds in every style, independently of coordination rules.
- Keep crystal controls Qt-only until preload. Restore cut and polyhedron settings per open document, and include them in PNG/GIF rendering.
- Add synthetic SrTiO3 examples, native preview images and 32 crystal regressions. The full Linux suite passed 497 tests and 78 subtests. See the validation report for real-input checks and Windows acceptance limitations.

[User guide (Chinese)](docs/FEATURES_v2.2.0_CN.md) · [Validation](docs/VALIDATION_v2.2.0.md)

## 2.1.0 — 2026-10-29

- Add standalone VASP OUTCAR, XDATCAR and OSZICAR readers, including renamed OUTCAR_opt/OUTCAR_freq files. Do not read neighbouring calculation files.
- Retain ionic structures, cells, species blocks (including repeated elements), Cartesian force metrics, σ→0 energies, TOTEN and energies without entropy. Exclude electronic SCF summaries from ionic records and preserve source lines.
- Open energy-only output in the results page, preserve geometry-only navigation, and never match missing coordinates/energies to unrelated records.
- Read real and imaginary VASP modes with their printed reference geometry. Convert dynamical-matrix eigenvectors using POMASS. Prefer the already divided table when printed. Distinguish finite-displacement structures from optimization.
- Add an energy-definition selector and CSV export retaining all three VASP energy values, source records and optional geometry links. Starting with v2.3.1, VASP plots and exports use only E0. Support variable-cell XDATCAR headers and retain complete frames from partially written files.
- Add 28 dedicated parser/UI regressions and synthetic example files. Validate the three supplied real files against ASE independently. See validation notes.

[User guide (Chinese)](docs/FEATURES_v2.1.0_CN.md) · [Validation](docs/VALIDATION_v2.1.0.md)

## 2.0.3 — 2026-10-29

- Add Ctrl+H and Edit-page/menu controls for an undoable dashed hydrogen bond between two selected atoms. Keep Ctrl+B and covalent fragment connectivity independent. Manual links work without enabling automatic candidates.
- Avoid duplicate automatic/manual lines and allow Ctrl+H to suppress an existing automatic candidate. Preserve manual image paths during edits, deletion, copy/paste, Boundary display, alignment and supercell construction.
- Retain an independent camera and full RenderOptions for each open document. Restore view direction, zoom, pan, projection, colors, labels, axes, fields, dipoles, Boundary and preset/custom state together with their controls.
- Route geometry, frequency, result-navigation and energy-only entries through the same document activation. Fit a new file once. Returning to a file no longer resets its saved camera. Settings remain session-local.
- Add 16 regressions covering manual bonds and multi-document round trips. The full Linux suite passed 437 tests and 72 subtests. Deliver the full source archive. Windows EXE requires a rebuild.

[User guide (Chinese)](docs/FEATURES_v2.0.3_CN.md) · [Validation](docs/VALIDATION_v2.0.3.md)

## 2.0.2 — 2026-10-29

- Search non-reduced periodic lattices using Minkowski reduction and a cutoff-derived neighbor list. Map image shifts back to the input basis. Correct minimum images for fully and partially periodic structures.
- Apply display rotation and translation to unit-cell outlines, Boundary copies and fragment preview geometry without changing source coordinates.
- Remove the obsolete hardcoded version from the Windows Python error.
- Capture connectivity before geometry edits. Fragment gestures, coordinate changes, deletion, copy/paste and supercell construction preserve the graph. Undo restores it. Periodic bonds retain their original image connection.
- Keep Ctrl+B as an explicit bond command and add Edit → Rebuild bonds from distances for an undoable rebuild with the current cutoff and manual overrides.
- Retain the seven independent acceptance probes and add 23 regressions. The full Linux suite passed 421 tests and 72 subtests. The unchanged external acceptance probes also passed (7/7). No Windows EXE was built.

[User guide (Chinese)](docs/FEATURES_v2.0.2_CN.md) · [Validation](docs/VALIDATION_v2.0.2.md)

## 2.0.1 — 2026-10-29

- The compact footer shows Composition for periodic cells, electrons even/odd and abbreviated fields for atom counts, formulas and measurements. Keep detailed charge/parity provenance in the footer tooltip.
- Show only the short-contact count in a clickable footer control. Its dialog lists the source atom pairs, distances and periodic image translations, with a clearly identified geometry snapshot and an explicit empty state.
- Share one distinct-pair minimum-image contact enumeration between counts and details. Image translations refer to the original coordinates.
- Add periodic cell volume as the absolute determinant in Å³ to Results / info, updating with frame changes while omitting it for nonperiodic structures.
- Retain all 2.0.0 features. Windows EXE still requires a Windows rebuild.

[User guide (Chinese)](docs/FEATURES_v2.0.1_CN.md)

## 2.0.0 — 2026-10-28

- Find normal modes by selected atoms' squared Cartesian displacement share. Filter imaginary modes and share thresholds, play modes, export shown rows, and render static displacement arrows with selected-atom and length controls.
- Monitor multiple distances, angles and dihedrals over stage-local trajectories, NEB paths or image histories. Add plane/vector angles and point-to-plane/line distances, explicit periodic images, dihedral unwrapping, statistics and CSV. Curve points navigate to the correct source frame and preserve the sequence.
- Align trajectory display to a reference using all atoms or a selected scaffold. Apply translation and proper rotation without changing source coordinates, cells, energies or structure exports. PNG and GIF reflect the aligned view. Disable alignment before coordinate/bond edits. Incompatible atom orders are displayed unchanged with an explanatory note.
- Show every coordinate-free xTB energy record in the Files tree. Selecting a record shows its cycle, energy in Eh/eV/kcal/mol and source line. It never substitutes an unrelated final structure or a placeholder frame.
- Retain all previously delivered Gaussian/ORCA/xTB and NEB/GOAT/SOC features. Add 33 selection-analysis regressions. The full Linux suite passed 380 tests and 72 subtests. A real 175-cycle energy-only xTB file was checked in UI.

[User guide (Chinese)](docs/FEATURES_v2.0.0_CN.md)

## 1.11.1 — 2026-10-28

- Load xTB energies/orbitals independently of coordinates. Energy-only documents have no placeholder geometry. Show a results/source page with available data.
- Keep coordinate-only files usable without energy. Disable empty curve entries while retaining structure navigation, playback and exports.
- Stop requiring geometry for calculation overviews and file status. Safely handle frame shortcuts and switching between data-only and structure files.
- Keep verified trajectory association optional. Do not fill missing structures from an unrelated or unanchored neighboring file.
- Add ten independent-data regressions and examples. The full suite passed 347 tests and 72 subtests.

[User guide (Chinese)](docs/FEATURES_v1.11.1_CN.md)

## 1.11.0 — 2026-10-28

- Read xTB/g-xTB optimization stdout, explicit final structures and Xmol optimization trajectories, including Hartree energies in XYZ comments.
- Match same-directory trajectory companions by the full cycle-energy sequence, atom order and final coordinates. Keep unmatched cycles energy-only.
- Add xTB energy curves with cycle navigation, source energy units and complete CSV export, including cycles without coordinates. Keep ANC/gradient norms separate from Cartesian maximum/RMS convergence metrics.
- Preserve explicit HOMO/LUMO labels for fractional occupations, blank virtual occupations, original MO numbers, and separate alpha/beta tables and gaps. Retain the printed summary gap independently, merge repeated final tables, and continue opening orbitals only on request.
- Distinguish optimization convergence, Finished run and explicit normal termination. Preserve precise final single-point and trajectory energy values.
- Verify all three supplied real xTB files and add 26 regressions plus synthetic examples and Qt previews. The full suite passed 337 tests and 72 subtests.

[User guide (Chinese)](docs/FEATURES_v1.11.0_CN.md)

## 1.10.0 — 2026-10-28

- Separate ORCA reactant/product preoptimization, NEB, TS refinement and final frequency stages. Retain each stage's convergence and prevent later energies from overwriting an endpoint. Ignore warning banners when collecting input.
- Distinguish exact/model/read Hessians and optimizer updates, preserve parent cycles, and exclude numerical displacement coordinates/energies/properties from optimization histories. Separate optimization modes from final checks.
- Add source-labelled NEB path snapshots, fixed-image histories, force curves, CI and refined-TS access, energy units and CSV export. Match MEP XYZ to printed energy vectors and leave unmatched snapshots energy-only.
- Group result sequences in Files. Navigation, playback and GIF export follow the current stage, path, image history or conformer ensemble.
- Add GOAT final-ensemble and XYZ reading, printed populations/degeneracies, Boltzmann populations at a chosen temperature, aligned same-order RMSD, conformer navigation and CSV export, including energy-only results.
- Add common TDDFT complex triplet/singlet SOC and printed sparse scalar SOC, component heatmaps, mixed-state coefficients, SOC-corrected absorption and CSV export while preserving separate spin-free TD/TDA results.
- Add synthetic examples, twenty workflow regressions and Qt screenshots. Verify actual NEB/Hessian attachments and thirteen public ORCA outputs.

[User guide (Chinese)](docs/FEATURES_v1.10.0_CN.md)

## 1.9.0 — 2026-10-28

- Open HOMO/LUMO only from the Files-page button or Analysis menu.
- Repeat the current selection measurement beside Short contacts, updating on selection, frame changes and coordinate edits.
- Extend common ORCA 4/5/6 outputs to isolated geometry histories, job and compound-job metadata, occupations, SCF cycles, spin and frequency summaries, convergence and clickable frame mapping.
- Read ORCA Cartesian normal modes, imaginary frequencies, IR/Raman tables and distinguish legacy printed T² from integrated km/mol intensities.
- Read permanent/state dipoles and classic/new electronic, velocity and magnetic transition-moment tables. Retain signed contributions and printed weights.
- Match spin-local transition labels to global STATE numbers without duplicating triplets. Preserve original labels in CSV and prevent cross-job property reuse.
- Accept UTF-8 BOM and Windows UTF-16 redirected text output.

[ORCA support and usage (Chinese)](docs/FEATURES_v1.9.0_CN.md)

## 1.8.0 — 2026-10-28

- Accumulate successive box selections and undo each completed addition through the shared selection/edit history. Add Ctrl+A without overriding text editors.
- Draw a high-contrast unfilled dashed outline in a native VTK overlay layer.
- Fade connected bonds faster than atom spheres using squared endpoint opacity.
- Propagate atom color, opacity, visibility and labels to compatible geometry frames and vibration references in the same file. Undo restores display maps independently of positions/bonds and remains valid after geometry undo.
- Read Gaussian/ORCA calculation segments, printed orbital occupations/energies and maximum/RMS convergence. Keep Gaussian charge/multiplicity per segment, including identical geometries belonging to different charge states (A1).
- Open molecular HOMO/LUMO summaries automatically when printed orbital tables are found. Default to eV and show alpha/beta channels separately.
- Add calculation overviews and energy/convergence plots with point-to-frame navigation, scan-endpoint filtering, source thresholds and CSV export.
- Read signed excited-state orbital contributions, preserve forward/backward rows and printed ORCA weights, and expose them in tables and CSVs.
- Add synthetic Gaussian/ORCA examples and actual Qt/VTK rendering previews.

## 1.7.2 — 2026-10-28

- Render bottom-left XYZ/abc letters directly as billboards in the overlay renderer, keeping their anchors and marker size stable during camera gestures.
- Hide Gaussian's unknown-symmetry `-?Sym` placeholder in the excited-state table while retaining real symmetry labels and the original CSV description.
- Let dipole Scale accept typed decimals. Commit on Enter or focus loss and preserve unfinished input during redraws.
- Keep axis and dipole shaft/head widths fixed when vector lengths change.
- Replace platform-dependent filled rubber bands with masked, transparent, dashed selection outlines. Add Ctrl+Shift+B to toggle and Esc to exit.
- Verify atom/bond transparency linkage through the real appearance editor, undo and Boundary copies. Clarify the lower-endpoint opacity rule.
- Change Boundary from fractional clipping to full-cell integer ranges. Repeat every atom in each original-sized cell and draw the internal unit-cell edges. Keep source coordinates, cell vectors and source IDs unchanged.
- Add GUI, native-rendering and geometry regressions plus synthetic previews.

[Display controls (Chinese)](docs/DISPLAY_UPDATES_v1.7.2_CN.md)

## 1.7.1 — 2026-10-28

- Make Ctrl+G build a real, undoable supercell when completing a finite cross-boundary fragment. Map each selected periodic image to its own atom ID.
- Refresh Coordinates, the Atoms panel and atom counts from that expanded frame. Ctrl+I, coordinate edits, copy/paste, deletion and export use its atoms.
- Reuse the existing supercell rules for skew cells, partial periodicity, per-atom display settings, manual bonds, charge, energy and volume detachment.
- Preserve the original frame, selection and attached field for Ctrl+Z. Leave other trajectory frames unchanged and avoid repeating an already complete fragment. Selection wholly inside a cell still creates no geometry edit.
- Update the coordinate-table test double for the shared element-list refresh introduced by the previous A2/A3 repair.

[Fragment selection fix (Chinese)](docs/FIX_PERIODIC_FRAGMENT_v1.7.1_CN.md)

## 1.7.0 — 2026-10-27

- Reimplement the missing 1.4/1.5 feature set while retaining 1.6.0 real supercells.
- Restore 2× supersampling/Lanczos, shared sampled palettes and optional GIF dithering. Preserve atomic cancellation, timing and live camera/playback.
- Restore source-directory save defaults and camera-facing corner-axis letters.
- Preserve ASE eV internally. Display molecular-program energy in kcal/mol and periodic-program energy in eV. Clear stale energy after nonrigid edits.
- Restore Gaussian Raman activities, IR/Raman/UV-Vis simulated spectra and raw transition tables, distinct from sampled spectrum curves.
- Read length/velocity/magnetic transition tables separately. Distinguish SCF, excited permanent and electric transition moments. Add typed arrows, PNGs, dipole CSVs and transition CSVs with units and oscillator-strength checks.
- Filter occluded long automatic bonds while preserving rings and manual links.
- Restore cross-file atom clipboard/paste placement, native rectangle selection, disclosure-only atom-group expansion and fractional Boundary displays with source atom IDs, styles, periodic bonds, picking, PNG and GIF exports.
- Add synthetic examples, native rendering evidence and regressions. The restored features were reimplemented and verified after the original files were lost.
- A follow-up fix detaches stale volumetric fields when pasting atoms and restores them on Undo. Pasting a new element immediately refreshes the selector in Edit.

[Restored features (Chinese)](docs/RESTORED_FEATURES_v1.7.0_CN.md) · [Supercell guide (Chinese)](docs/SUPERCELL_CN.md)

## 1.6.0 — 2026-10-27 (rebuild from 1.3.0)

- Rebuild from the available 1.3.0 source after the intervening local sources became unavailable. The missing 1.4.0/1.5.0 changes are not included.
- Use **Edit → Build supercell** to repeat the active periodic frame along a, b or c, enlarge the unit cell and export the full structure.
- Support skew lattices, optional periodic coordinate wrapping and partial PBC. Preview the new atom count and cap interactive supercells at 50,000 atoms.
- Preserve atom colors, visibility, transparency, labels and POSCAR block metadata. Map manual bonds to their actual periodic image paths.
- Scale known cell charge. Clear source energy and unestablished multiplicity. Detach the old volume and restore it with coordinates and metadata on Undo.
- Keep other trajectory frames unchanged. Add backend, export round-trip, native-rendering and Qt workflow checks plus a Chinese supercell guide.

## 1.3.0 — 2026-10-27

- Add File → Export animation GIF for geometry/optimization trajectories and the selected vibration mode, using the current camera, colors and labels.
- Let users set output width, FPS and looping. Retain the canvas aspect ratio. Add trajectory frame range, stride and forward/backward playback, and vibration amplitude and cycle duration controls.
- Render one complete vibration cycle without a repeated final pose. Avoid repeated trajectory endpoints during forward/backward looping and distribute GIF timing ticks to avoid accumulated frame-rate rounding errors.
- Use a separate native offscreen canvas and stream frames to a temporary file. Show cancellable progress, preserve existing files on cancellation/error, and restore live playback without changing source coordinates or camera.
- Add Pillow as an explicit dependency, preload its encoder after first paint, and verify updated dependencies in Windows launch/build helpers.
- Add decoded-image/native-rendering regressions, options-dialog checks and synthetic export previews. Advance application and package to 1.3.0.

## 1.2.0 — 2026-10-27

- Read Gaussian harmonic frequencies, IR intensities, reduced masses, force constants and Cartesian normal-mode vectors alongside the geometry history. Associate each frequency calculation with its own printed orientation, including combined Opt+Freq and multiple Link1 jobs.
- Group geometry/optimization frames and frequency calculations in the Files tree. List every printed mode, mark imaginary frequencies, and start a reversible vibration preview when a mode is selected with mouse or keyboard.
- Add pause/resume, stop/reset, amplitude and visual speed controls. Retain reference connectivity, camera orientation and source coordinates during animation. Show reference coordinates in the table and structure exports.
- Keep incomplete modes visible with animation disabled. Separate reference geometry from editable optimization frames, and stop vibration on frame/file changes or application closing. Retain per-atom appearance and undo.
- Add a synthetic Opt+Freq example, an animation preview and regression tests. Update application, welcome page, package and launcher version to 1.2.0.

## 1.1.1 — 2026-10-27

- Accept precise decimal and scientific-notation isovalues with up to 12 decimal places, up from four. Allow values down to 1e-12 while retaining the existing arrow step.
- Commit typed values on Enter, Apply or focus loss so intermediate digits do not trigger isosurface reconstruction. Keep keyboard/clipboard editing and the up/down controls available, with an input hint beside the field.
- Update the application, welcome page, package and launcher notices to 1.1.1.

## 1.1.0 — 2026-10-27

- Advance application, welcome page, package metadata and launcher notices to 1.1.0 for the feature release containing the following UI/startup changes.
- Add an Atoms sidebar tab with element groups, original atom indices, per-atom visibility, color, transparency, label modes and custom text. Support applying settings to multiple atoms or an entire element group.
- Keep display overrides on their owning frame, preserve them through undo and reindex them when atoms are deleted. Apply them consistently to periodic replicas, bond/hydrogen-bond drawing, labels, highlights and mouse picking.
- Split the lower inspector into two resizable equal columns. Keep compact, editable coordinates and the existing text/info tabs on the left. Reserve a blank panel on the right. Keep the atom/composition/parity summary across both.
- Show the welcome window before importing NumPy, SciPy, ASE or VTK, then automatically preload libraries/readers in a worker thread after first paint. Prepare the hidden 3D canvas on the GUI thread and report readiness in the status bar. Welcome animation and menus remain available during imports.
- Queue files selected during startup, including command-line files, and open them when ready. Preserve display settings and reuse the prepared backend.
- Keep imports alive safely through application shutdown, handle loading failures and retries, and avoid creating canvases after a window is closed.
- Test first-paint ordering, worker/GUI thread separation, responsiveness, file queues, early closing, settings transfer and backend reuse.

## 1.0.1 — 2026-10-26

- Switch original LELE source, documentation, assets and author-distributed binaries to the MIT License. Update package metadata and distribution notices, and archive the superseded binary-only terms as historical text.
- Add a selectable, clickable GitHub repository URL below the contact email on the welcome page.
- Set the application, package and Windows launcher version to 1.0.1.
- Include the MIT license and source/distribution notice in Windows build outputs.

## 1.0.0 — 2026-10-26

- Display sjzhang0905@hotmail.com immediately below the welcome version. Support copying the address and opening the user's email application.
- Set the application and package version to 1.0.0 and include the author email in package metadata.
- Bring the white welcome page, four-frame step animation, grouped menus, X/Y/Z views, manual plane fitting, atom count, electron parity and standing parrot icon into the GitHub source release, retaining the proprietary license.

## 0.9.5 — 2026-10-26

- Repeat the four-frame standing / left leg / standing / right leg gait, dropping the redundant trailing standing pose. Keep 800 ms per frame and use 32 steps (25.6 seconds) per canvas pass so both loop boundaries remain aligned to complete gaits. Regenerate the animation-only GIF preview.
- Restore electron parity and the frame-specific net-charge control. Display Odd/Even and the charge assumption, without showing the total electron count.
- Extract the first standing pose into a transparent multi-size Windows icon. Set the application/window icon and Windows taskbar identity. Embed the ICO through both local and GitHub Actions Windows builds. Include it in wheels.
- The Windows build script reads the built version from `VERSION.txt`.

## 0.9.4 — 2026-10-26

- Replace the wide command toolbar with File, Edit, View, Analysis and Help menus, preserving existing keyboard shortcuts.
- Replace Front/Top/Side commands with X/Y/Z views from each positive axis. Move orthographic/perspective projection choices into View > Projection and keep their checked state in sync with the camera.
- Put the current frame's total atom count before its cell composition/formula. Remove electron-count display and its charge-counting control from the UI.
- Generate a best-fit plane only through the Fit selected plane button or menu command. Invalidate it after selection, fitted-coordinate, cell, periodic-image option or frame changes. Keep explicit XY alignment and undo.

## 0.9.3 — 2026-10-26

- The parrot now walks in discrete steps, changing pose and position together every 800 ms. Keep the bird stationary between frames.
- Remove the name badge above Lele. Retain the caption below the animation.
- Update timing regression checks and regenerate the welcome previews.

## 0.9.2 — 2026-10-26

- Replace the empty black startup canvas with a pure-white welcome page.
- Show the centralized application name, full name and version above the supplied parrot, named Lele, and the currently supported shortcut reference.
- Animate five right-facing poses at 800 ms per pose with smooth, looping left-to-right travel across the canvas. Stop both clocks when hidden.
- Keep the empty Files tree document-free. Switch to the 3D view and data inspector only after a file loads. Defer VTK initialization until then.
- Support the welcome open button, existing Ctrl+O and file drops. Reflow shortcut columns and allow vertical scrolling in smaller windows.
- Include the artwork in source, wheel and PyInstaller distributions.

## 0.9.1 — 2026-10-26

- Rename the application to **LELE — Local Environment and Lattice Explorer**.
- Rename the Python package to `lele` and the main window to `LELEWindow`.
- Update the launcher, help title, default screenshot name and Windows build output to use LELE. Centralize the runtime name and version.
- Set a stable Qt application name and import valid legacy display presets without overwriting LELE settings.
- Add Python packaging metadata, English/Chinese READMEs, Git rules and GitHub Actions definitions for tests and manual Windows builds.
- Archive earlier release notes and validation records under `docs/history`.
- Establish the `sjzhang0905/lele` source repository and add proprietary, all-rights-reserved source licensing alongside the existing binary terms.
- The source tree continues the fitted-plane, selection, deletion, undo and appearance features of 0.9.0. Surface/heterostructure builders and automated AIMD analysis remain planned extensions.
