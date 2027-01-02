#!/usr/bin/env python3
"""Native VTK rendering of molecular structures and scalar volumetric fields.

Used by the PySide6 desktop application. It is not tied to ChemStructConverter.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
import numpy as np

# vtkRenderingOpenGL2 must be imported to register OpenGL implementations.
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401
import vtkmodules.vtkInteractionStyle  # noqa: F401
from vtkmodules.vtkCommonCore import vtkPoints, vtkUnsignedCharArray, vtkFloatArray
from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray, vtkStructuredGrid, vtkImageData
from vtkmodules.vtkFiltersSources import vtkSphereSource, vtkArrowSource, vtkPlaneSource
from vtkmodules.vtkFiltersCore import vtkTubeFilter, vtkContourFilter
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkGlyph3DMapper, vtkRenderer, vtkBillboardTextActor3D, vtkPropAssembly, vtkFollower
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonMath import vtkMatrix4x4
from vtkmodules.vtkCommonTransforms import vtkTransform

from .core import Frame, Volume, visible_bonds, unit_cell_edges, radius, atom_label_texts, axis_vectors
from .hydrogen_bonds import hydrogen_bond_links
from .periodic_geometry import periodic_basis, normalized_positions
from .style_presets import element_palette_color
from .render_options import RenderOptions, MIN_ISOVALUE
from .backgrounds import apply_background, rgb
from .atom_appearance import appearance, atom_is_drawn
from .crystal_rendering import CrystalRendering
from .output_text import load_progress,progress_items


def volume_surface_specs(options):
    """Resolve signed contour styles without modifying the sampled scalar field.

    An explicit nonempty layer list replaces the basic positive/negative pair.
    Zero is a legitimate custom isolevel (e.g. an orbital nodal surface).
    """
    if options.volume_signs == 'None':
        return []
    custom = getattr(options, 'volume_surfaces', [])
    if custom:
        specs = [dict(item) for item in custom if item.get('visible', True)]
    else:
        positive = max(MIN_ISOVALUE, abs(float(options.volume_iso)))
        negative = (max(MIN_ISOVALUE, abs(float(getattr(options, 'volume_negative_iso', positive))))
                    if getattr(options, 'volume_independent_negative', False) else positive)
        opacity = float(options.volume_opacity)
        negative_opacity = (float(getattr(options, 'volume_negative_opacity', opacity))
                            if getattr(options, 'volume_independent_opacity', False) else opacity)
        style = getattr(options, 'volume_representation', 'Surface')
        specs = []
        if options.volume_signs in ('Both', 'Negative'):
            specs.append(dict(value=-negative, color=getattr(options, 'volume_negative_color', '#00C2FF'),
                              opacity=negative_opacity, style=style))
        if options.volume_signs in ('Both', 'Positive'):
            specs.append(dict(value=positive, color=getattr(options, 'volume_positive_color', '#80E666'),
                              opacity=opacity, style=style))
    for spec in specs:
        from .field_mapping import validate_layer_mapping
        validate_layer_mapping(spec)
        value = float(spec['value']); opacity = float(spec.get('opacity', options.volume_opacity))
        if not np.isfinite(value) or not np.isfinite(opacity) or not 0 <= opacity <= 1:
            raise ValueError('Isosurface values must be finite and opacity must lie between 0 and 1.')
        color = spec.get('color', '#80E666' if value >= 0 else '#00C2FF')
        if not isinstance(color, str) or len(color) != 7 or not color.startswith('#'):
            raise ValueError('Isosurface colors must use #RRGGBB format.')
        try: rgb(color)
        except ValueError: raise ValueError('Invalid isosurface color.') from None
        style = spec.get('style', 'Surface')
        if style not in ('Surface', 'Wireframe', 'Points'):
            raise ValueError('Unknown isosurface representation: '+str(style))
        spec.update(value=value, opacity=opacity, color=color, style=style)
    return specs


@lru_cache(maxsize=1024)
def uchar_rgb(hex_color):
    return tuple(int(round(x * 255)) for x in rgb(hex_color))


class MoleculeRenderer(CrystalRendering):
    def __init__(self, renderer: vtkRenderer):
        self.renderer = renderer
        self.options = RenderOptions()
        apply_background(self.renderer, self.options)
        from .lighting import create_lights
        self._lights = create_lights(renderer)
        self.apply_lighting()
        self.dynamic = []
        self._finished_properties = []
        self.frame: Frame | None = None
        self.source_frame: Frame | None = None
        self.cohp = None
        self.volume: Volume | None = None
        self.field_warnings = []
        self.field_actors = []
        self.field_scalar_bars = []
        self.selected: list[int] = []
        self.selected_image_positions = None
        self.measured_segment = None
        self._length_sites = set()
        self._length_images = {}
        self.last_pick_position = None
        self.periodic_preview = None
        self.boundary_display = None
        self._boundary_cache = None
        self._scalar_grids = {}
        self.dipole_vector = None
        self.dipole_label = 'μ'
        self.corner_labels = []
        self._corner_label_renderer = None
        self._corner_label_observer = None
        self._corner_label_positions = []
        self._corner_label_fonts = []
        self._corner_layout_view = None
        self.fitted_plane = None
        # A vibrational preview retains equilibrium connectivity as atoms move.
        self.fixed_bonds = None
        self.alignment = None
        self.alignment_note = ''
        self.display_rotation = np.eye(3)
        self.display_translation = np.zeros(3)
        self.mode_vectors = None
        self.mode_vector_length = 1.
        self.mode_vector_indices = None
        self.mode_arrow_actors = []
        self.atom_highlights = []
        self.fragment_geometry_actors = []
        self.drag_atom_points = []
        self.drag_bond_points = []
        self.drag_site_sectors = []
        self.label_indices = []
        self.highlight_indices = []
        self._fragment_rotation_preview = None
        self._outline_mapper = None
        self._keepalive = []
        self._label_actors = []
        self._label_positions = []
        self._label_radii = []
        self._init_crystal_rendering()
        # Project labels toward the camera before every draw: at ball centres in
        # screen space, but in front of the ball surface so they stay visible.
        self.renderer.AddObserver('StartEvent', self._place_labels)

    def begin_document(self, options):
        """Bind a view and discard display geometry derived from the preceding file."""
        self.options = options
        self._selection_base = None
        self._boundary_cache = None
        self.periodic_preview = self.fixed_bonds = None
        self.alignment = None

    def apply_lighting(self):
        """Apply current document lighting without rebuilding any geometry."""
        from .lighting import update_lights
        update_lights(self._lights, self.options)

    def atom_center(self):
        """Mean Cartesian site position in the current display orientation, before Boundary copies."""
        if self.frame is not None and len(self.frame.positions):
            return self.frame.positions.mean(axis=0)
        return None

    def clear(self):
        self._selection_base = None
        preview = getattr(self, '_fragment_pan_preview', None)
        if preview is not None:
            preview.close()
        if self._fragment_rotation_preview is not None:
            self._fragment_rotation_preview.close()
        self.drag_atom_points.clear()
        self.drag_bond_points.clear()
        self.drag_site_sectors.clear()
        self.label_indices.clear()
        self.highlight_indices.clear()
        for actor in self.dynamic:
            self.renderer.RemoveViewProp(actor)
        self.dynamic.clear()
        self._finished_properties.clear()
        self._keepalive.clear()
        self._scalar_grids.clear()
        self.atom_highlights.clear()
        self.fragment_geometry_actors.clear()
        self._label_actors.clear()
        self._label_positions.clear()
        self._label_radii.clear()
        self.field_warnings.clear()
        self.field_actors.clear()
        self.field_scalar_bars.clear()

    def _add_actor(self, actor):
        self._attach_crystal_clips(actor)
        self.renderer.AddActor(actor)
        self.dynamic.append(actor)
        return actor

    def set_scene(self, frame: Frame, volume: Volume | None = None, reset_camera: bool = False, *, volumes=None):
        report=load_progress('Preparing atoms and boundaries',8)
        source_frame = frame
        source_volume = volume
        fields = list(volumes) if volumes is not None else ([] if volume is None else [volume])
        active_index = next((i for i,v in enumerate(fields) if v is volume), -1)
        if volume is not None and active_index < 0:
            fields.append(volume);active_index=len(fields)-1
        self.source_frame = source_frame
        self.display_rotation = np.eye(3)
        self.display_translation = np.zeros(3)
        self.alignment_note = ''
        if self.alignment is not None:
            try:
                frame, self.display_rotation, self.display_translation = self.alignment.apply(frame)
                if volume is not None:
                    volume = Volume(volume.data, volume.origin @ self.display_rotation + self.display_translation,
                                    volume.voxel_vectors @ self.display_rotation, volume.label, volume.unit, volume.periodic,
                                    provenance=volume.provenance)
            except ValueError as exc:
                self.alignment_note = 'Display alignment unavailable for this frame: ' + str(exc)
        self.frame, self.volume = frame, volume
        active = {(id(v.data), v.periodic) for v in fields} if (
            volume is not None and self.options.show_volume and self.options.volume_signs != 'None') else set()
        retained = {key: item for key, item in self._scalar_grids.items() if key in active}
        self.clear()
        self._scalar_grids = retained
        self.mode_arrow_actors = []
        apply_background(self.renderer, self.options)
        self.apply_lighting()
        self.boundary_display = None
        boundary = self.options.boundary_enabled and periodic_basis(frame) is not None
        # An explicit fragment preview takes precedence over the default
        # single-cell boundary, which adds no requested display replicas.
        if self.periodic_preview is not None and np.array_equal(self.options.boundary_bounds, ((0,1),)*3):
            boundary = False
        original_fixed = self.fixed_bonds
        if boundary:
            from .boundary import BoundaryLimitError, boundary_view
            from .lattice_tiles import ONE_CELL
            from .element_rules import frame_rules, rule_signature
            source = source_frame
            key=(id(source),source.positions.tobytes(),source.cell.tobytes(),source.pbc,
                 tuple(tuple(x) for x in self.options.boundary_bounds),self.options.bond_cutoff,
                 self.options.boundary_preserve_origin,tuple(source.info.get('cell_origin_fractional',(0,0,0))),
                 source.info.get('bond_model', 'Chemcraft pair ranges'),
                 tuple(sorted(source.image_appearance.items())),
                 tuple(sorted(source.atom_appearance.items())),tuple(sorted(source.bond_added)),tuple(sorted(source.bond_removed)),
                 source.bond_snapshot,source.periodic_bond_snapshot,
                 tuple(sorted(source.hbond_added.items())), tuple(sorted(source.hbond_removed)),
                 rule_signature(*frame_rules(source)))
            if self._boundary_cache is None or self._boundary_cache[0]!=key:
                try:
                    display = boundary_view(source, self.options.boundary_bounds, self.options.bond_cutoff,
                                            preserve_origin=self.options.boundary_preserve_origin)
                except BoundaryLimitError:
                    if not np.array_equal(self.options.boundary_bounds, ONE_CELL):
                        raise
                    # Draw the source once when even the outer face images exceed the display budget.
                    display = None
                self._boundary_cache = (key, display)
            self.boundary_display = self._boundary_cache[1]
            boundary = self.boundary_display is not None
            if boundary:
                if self.alignment is not None:
                    self.boundary_display = self.boundary_display.transformed(self.display_rotation, self.display_translation)
                frame = self.boundary_display.frame
                self.fixed_bonds = self.boundary_display.bonds
        # Only allocate a lookup for scenes with independent image styles.
        # Resolve rendered centers after display alignment, including boundaries
        # containing multiple copies of the same source atom.
        self._image_rows = {}
        if boundary and source_frame.image_appearance:
            ids = self.boundary_display.source_indices
            self._image_rows = {(int(ids[row]), tuple(frame.positions[row].round(8))): row
                                for row in frame.atom_appearance}
        self._prepare_crystal_geometry()
        report(1)
        polyhedral = self.options.style == 'Polyhedral'
        show_atoms = (not polyhedral or self.options.polyhedra_show_atoms or
                      any(s.representation!='Global' for s in frame.atom_appearance.values()))
        fragment_start = len(self.dynamic)
        if show_atoms:
            self._atoms(frame)
            if self.periodic_preview is not None and not boundary:
                self._periodic_copy_atoms(frame)
            if self._polyhedra_atoms_frame is not None:self._atoms(self._polyhedra_atoms_frame)
        if polyhedral:self._render_polyhedra()
        report(2)
        self._length_segments = []
        self._length_sites = set(self.selected) if self.options.bond_lengths else set()
        self._length_images = {}
        if self._length_sites and self.selected_image_positions is not None:
            for atom, point in self.selected_image_positions:
                displayed = np.asarray(point) @ self.display_rotation + self.display_translation
                self._length_images.setdefault(atom, []).append(displayed)
        if self.options.bonds:
            self._bonds(frame)
            if self.periodic_preview is not None and not boundary:
                self._periodic_fragment_bonds(frame)
        if self.measured_segment is not None:
            p, q = self.measured_segment
            self._length_segments.append((p @ self.display_rotation + self.display_translation,
                                          q @ self.display_rotation + self.display_translation))
        if self._length_segments:
            from .bond_length_labels import add_length_labels
            add_length_labels(self, self._length_segments)
        orders = getattr(self, 'bond_order_rows', ())
        if orders and not boundary and all(0 <= i < j < len(frame.symbols) or
                                            0 <= j < i < len(frame.symbols) for i,j,_ in orders):
            from .bond_length_labels import add_length_labels
            add_length_labels(self, [(frame.positions[i],frame.positions[j]) for i,j,_ in orders],
                              values=[v for _,_,v in orders])
        if self.options.hydrogen_bonds or frame.hbond_added:
            self._hydrogen_bonds(frame, automatic=self.options.hydrogen_bonds)
        if frame.info.get('neb_path_guides') or frame.info.get('neb_cell_lines'):
            from .caterpillar_display import draw_guides
            draw_guides(self, frame)
        self.fragment_geometry_actors.extend(self.dynamic[fragment_start:])
        report(3)
        if self.options.unit_cell:
            if boundary:
                self._cell_lines(self.boundary_display.cell_lines)
            elif self.periodic_preview is not None and self.periodic_preview.extra_tiles:
                self._periodic_supercell_outline(frame)
            else:
                self._cell(frame)
        fragment_start = len(self.dynamic)
        if show_atoms:
            self._labels(frame)
            if self._polyhedra_atoms_frame is not None:
                self._labels(self._polyhedra_atoms_frame, [i for i, _ in self.polyhedra_extra_atoms])
        self.fragment_geometry_actors.extend(self.dynamic[fragment_start:])
        self.fixed_bonds = original_fixed
        report(4)
        self._clipping_suspended = True
        if self.dipole_vector is not None and self.options.dipole_mode!='Off':self._dipole_arrows(self.frame)
        if self.options.axes_position == 'Origin':
            self._world_axes(self.frame)
        self._clipping_suspended = False
        if volume is not None and self.options.show_volume:
            from .field_mapping import transformed_fields
            from .surface_rendering import draw_fields
            fields = transformed_fields(fields, source_volume, self.display_rotation, self.display_translation)
            draw_fields(self, volume, fields, active_index)
        fragment_start = len(self.dynamic)
        self._highlights()
        self.fragment_geometry_actors.extend(self.dynamic[fragment_start:])
        report(5)
        if self.fitted_plane is not None:
            self._selection_plane()
        if self.mode_vectors is not None:
            self._mode_arrows(self.mode_vectors, self.mode_vector_indices)
        elif 'vtst_dimer_mode' in source_frame.info:
            self._mode_arrows(source_frame.info['vtst_dimer_mode'], None)
        self._render_lattice_planes()
        if self.cohp is not None:
            from .cohp_canvas import draw_cohp_labels
            draw_cohp_labels(self, self.cohp)
        report(6)
        if reset_camera:
            self.renderer.ResetCamera()
            self.renderer.ResetCameraClippingRange()
        self._place_labels()
        if source_frame.info.get('optimization_converged'):
            from vtkmodules.vtkRenderingCore import vtkTextActor
            text=vtkTextActor();text.SetInput('converged');text.PickableOff();text.UseBoundsOff()
            text.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport();text.SetPosition(.025,.94)
            text.GetTextProperty().SetFontSize(18);text.GetTextProperty().SetBold(True)
            text.GetTextProperty().SetColor(.13,.63,.34)
            self.renderer.AddViewProp(text);self.dynamic.append(text)
        report(8)

    def _selection_plane(self):
        """Show the complete fitted section, optionally colored by its field."""
        self._render_fitted_plane()

    def _display_color(self, symbol, *, for_bond=False):
        return element_palette_color(self.options,symbol,for_bond=for_bond)

    def _finish(self, prop):
        from .lighting import apply_surface_finish
        apply_surface_finish(prop, self.options)
        self._finished_properties.append(prop)

    def refresh_surface_finish(self):
        from .lighting import apply_surface_finish
        for prop in self._finished_properties:
            apply_surface_finish(prop, self.options)

    def atom_color(self, frame, index, *, for_bond=False):
        override = appearance(frame, index).color
        if override is not None and not (for_bond and self.options.bond_palette == 'Neutral gray'):
            return override
        return self._display_color(frame.symbols[index], for_bond=for_bond)

    @staticmethod
    def _connection_opacity(frame, indices):
        """Fade connections faster than their least opaque endpoint."""
        if any(not atom_is_drawn(frame, i) for i in indices):
            return 0.0
        return float(min(appearance(frame, i).opacity for i in indices)**2)

    def _atoms(self, frame):
        groups = defaultdict(list)
        from .site_occupancy import site_species
        # A frame-local lookup keeps edits to per-document palettes immediate.
        plain = not frame.atom_appearance and frame.info.get('site_occupancies') is None
        palette = {}
        for i, symbol in enumerate(progress_items(frame.symbols,'Preparing atom display')):
            if plain:
                if self.options.style != 'Wireframe':
                    if symbol not in palette:
                        palette[symbol] = self._display_color(symbol)
                    groups[symbol, palette[symbol], 1., self.options.style].append(i)
                continue
            mode=self._atom_style(frame,i)
            if atom_is_drawn(frame, i) and mode!='Wireframe' and not self._polyhedral_atom_hidden(frame,i):
                values=site_species(frame,i)
                if len(values)!=1 or abs(next(iter(values.values()),0.)-1.)>1.e-8:
                    self._occupied_site(frame,i,values)
                    continue
                groups[(symbol, self.atom_color(frame, i), appearance(frame, i).opacity,mode)].append(i)
        if not groups:
            return
        source = vtkSphereSource()
        source.SetRadius(1.0)
        source.SetThetaResolution(20)
        source.SetPhiResolution(16)
        source.Update()
        self._keepalive.append(source)
        for (sym, color, opacity,mode), indices in groups.items():
            pts = vtkPoints()
            sizes = vtkFloatArray()
            sizes.SetName('atom_radius')
            indices = np.asarray(indices, dtype=np.intp)
            pts.SetData(numpy_to_vtk(frame.positions[indices].astype(np.float32), deep=True))
            if plain:
                sizes.SetNumberOfTuples(len(indices))
                sizes.FillComponent(0, self._atom_radius(sym, mode))
            else:
                for i in indices:
                    sizes.InsertNextValue(self._atom_display_radius(frame,i))
            pdata = vtkPolyData()
            pdata.SetPoints(pts)
            pdata.GetPointData().AddArray(sizes)
            # Without explicit glyph RGB, VTK uses vtkProperty.GetColor(),
            # a mix of diffuse and specular colors, as the instance's base color.
            colors = vtkUnsignedCharArray()
            colors.SetName('atom_rgb')
            colors.SetNumberOfComponents(3)
            colors.SetNumberOfTuples(len(indices))
            for component, value in enumerate(uchar_rgb(color)):
                colors.FillComponent(component, value)
            pdata.GetPointData().SetScalars(colors)
            mapper = vtkGlyph3DMapper()
            mapper.SetInputData(pdata)
            mapper.SetSourceConnection(source.GetOutputPort())
            mapper.SetScaleArray('atom_radius')
            mapper.SetScaleModeToScaleByMagnitude()
            mapper.SetScaleFactor(1.0)
            mapper.ScalingOn()
            mapper.SetScalarModeToUsePointData()
            mapper.SetColorModeToDirectScalars()
            mapper.ScalarVisibilityOn()
            actor = vtkActor()
            actor.SetMapper(mapper)
            actor.GetProperty().SetColor(rgb(color))
            actor.GetProperty().SetOpacity(opacity)
            self._finish(actor.GetProperty())
            self._add_actor(actor)
            self._keepalive.append((pts, pdata, sizes, mapper))
            self.drag_atom_points.append((pts, indices))

    def _occupied_site(self,frame,index,values):
        start=0.;scale=self._atom_display_radius(frame,index)
        sectors=list(values.items())
        vacancy=max(0.,1-sum(values.values()))
        if vacancy>1.e-8:sectors.append((None,vacancy))
        for symbol,fraction in sectors:
            if fraction<=1.e-12:continue
            end=min(360.,start+360.*fraction)
            sphere=vtkSphereSource();sphere.SetRadius(scale);sphere.SetCenter(*frame.positions[index])
            sphere.SetStartTheta(start);sphere.SetEndTheta(end);sphere.SetThetaResolution(max(6,round(48*fraction)));sphere.SetPhiResolution(28)
            mapper=vtkPolyDataMapper();mapper.SetInputConnection(sphere.GetOutputPort())
            actor=vtkActor();actor.SetMapper(mapper)
            if symbol is None:color='#CFD6DF';opacity=.12
            else:
                color=appearance(frame,index).color or self._display_color(symbol);opacity=1.
            actor.GetProperty().SetColor(rgb(color));actor.GetProperty().SetOpacity(appearance(frame,index).opacity*opacity)
            self._finish(actor.GetProperty());self._add_actor(actor);self._keepalive.append((sphere,mapper))
            self.drag_site_sectors.append((index, sphere))
            start=end

    def _tube_segments(self, segments, tube_radius, opacity=1.0, *, endpoints=None):
        if not segments:
            return None
        points = vtkPoints()
        lines = vtkCellArray()
        colors = vtkUnsignedCharArray()
        colors.SetName('segment_rgb')
        colors.SetNumberOfComponents(3)
        for p, q, col in segments:
            a = points.InsertNextPoint(*[float(x) for x in p])
            b = points.InsertNextPoint(*[float(x) for x in q])
            lines.InsertNextCell(2)
            lines.InsertCellPoint(a)
            lines.InsertCellPoint(b)
            color = uchar_rgb(col)
            colors.InsertNextTuple3(*color)
            colors.InsertNextTuple3(*color)
        if endpoints is not None:
            records = np.asarray(endpoints)
            self.drag_bond_points.append((points, records[:, :2].astype(np.intp), records[:, 2:]))
        return self._tube_actor(points, lines, colors, tube_radius, opacity)

    def _tube_actor(self, points, lines, colors, tube_radius, opacity):
        geometry = vtkPolyData()
        geometry.SetPoints(points)
        geometry.SetLines(lines)
        geometry.GetPointData().SetScalars(colors)
        tube = vtkTubeFilter()
        tube.SetInputData(geometry)
        tube.SetRadius(max(.008, float(tube_radius)))
        tube.SetNumberOfSides(9)
        tube.CappingOn()
        tube.Update()
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(tube.GetOutputPort())
        mapper.SetScalarModeToUsePointData()
        mapper.SetColorModeToDirectScalars()
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.GetProperty().SetOpacity(opacity)
        self._finish(actor.GetProperty())
        self._keepalive.append((points, lines, geometry, tube, mapper, colors))
        return self._add_actor(actor)

    def _uniform_bonds(self, frame, pairs):
        """Send a complete array of split, colored bonds through the same VTK tube filter."""
        if self.options.style == 'Space filling':
            return
        ids = np.asarray(pairs, dtype=np.intp)
        ends = frame.positions[ids]
        # Compute midpoints in the source precision, then match vtkPoints' float format.
        vertices = np.empty((len(ids), 4, 3), np.float32)
        vertices[:, 0], vertices[:, 3] = ends[:, 0], ends[:, 1]
        vertices[:, 1] = vertices[:, 2] = (ends[:, 0] + ends[:, 1]) * .5
        points = vtkPoints()
        points.SetData(numpy_to_vtk(vertices.reshape(-1, 3), deep=True))
        lines = vtkCellArray()
        lines.SetData(2, numpy_to_vtk(np.arange(len(ids)*4, dtype=np.int32), deep=True))
        palette = {s: uchar_rgb(self._display_color(s, for_bond=True)) for s in set(frame.symbols)}
        per_site = np.asarray([palette[s] for s in frame.symbols], dtype=np.uint8)
        colors = numpy_to_vtk(per_site[ids.ravel()].repeat(2, axis=0), deep=True)
        colors.SetName('segment_rgb')
        fractions = np.tile(((0., .5), (.5, 1.)), (len(ids), 1))
        self.drag_bond_points.append((points, ids.repeat(2, axis=0), fractions))
        width = self.options.bond_scale * (.5 if self.options.style == 'Wireframe' else 1.)
        return self._tube_actor(points, lines, colors, width, 1.)

    def _label_selected_bond(self, frame, a, b, p, q):
        display = self.boundary_display
        i, j = (display.source_indices[a], display.source_indices[b]) if display is not None else (a, b)
        if i not in self._length_sites or j not in self._length_sites:
            return
        if self._length_images:
            for atom, endpoint in ((i, p), (j, q)):
                if not any(np.allclose(endpoint, point, rtol=0, atol=1e-6)
                           for point in self._length_images.get(atom, ())):
                    return
        elif i == j:
            return
        if any(self._atom_style(frame, atom) != 'Space filling' for atom in (a, b)):
            self._length_segments.append((p, q))

    def _bonds(self, frame):
        groups = defaultdict(list)
        endpoints = defaultdict(list)
        pairs = self.fixed_bonds if self.fixed_bonds is not None else visible_bonds(frame, self.options.bond_cutoff)
        if not frame.atom_appearance and not self._length_sites and len(pairs) >= 32:
            self._uniform_bonds(frame, pairs)
            return
        for a, b in pairs:
            opacity = self._connection_opacity(frame, (a, b))
            if opacity == 0:
                continue
            p, q = frame.positions[a], frame.positions[b]
            if self._length_sites:
                self._label_selected_bond(frame, a, b, p, q)
            m = (p + q) * 0.5
            for i,start,end in ((a,p,m),(b,m,q)):
                mode=self._atom_style(frame,i)
                if mode=='Space filling':continue
                width=self.options.bond_scale*(.5 if mode=='Wireframe' else 1.)
                groups[opacity,width].append((start,end,self.atom_color(frame,i,for_bond=True)))
                endpoints[opacity, width].append((a, b, 0., .5) if i == a else (a, b, .5, 1.))
        for (opacity,width), segments in groups.items():
            self._tube_segments(segments, width, opacity, endpoints=endpoints[opacity, width])

    def _periodic_copy_atoms(self, frame):
        """Render extra unit-cell replicas; do not change stored coordinates."""
        preview = self.periodic_preview
        cell = periodic_basis(frame)
        if preview is None or cell is None:
            return
        base, _ = normalized_positions(self.source_frame)
        source_cell = self.source_frame.cell
        for tile in preview.extra_tiles:
            offset = np.asarray(tile, dtype=float) @ source_cell
            positions = (base + offset) @ self.display_rotation + self.display_translation
            phantom = Frame(list(frame.symbols), positions, frame.cell, frame.pbc,
                            info=frame.info,
                            atom_appearance=frame.atom_appearance)
            self._atoms(phantom)
            # Extra cells are visual context; their atoms are not new indices.

    def _periodic_supercell_outline(self, frame):
        """One outer supercell box, with no seam cutting the fragment."""
        preview = self.periodic_preview
        if preview is None:
            return
        minimum = np.asarray(preview.supercell_min, dtype=float)
        extent = np.asarray(preview.supercell_extent, dtype=float)
        origin = minimum @ frame.cell + self.display_translation
        enlarged_cell = frame.cell * extent[:, None]
        self._cell_lines([(p + origin, q + origin) for p, q in unit_cell_edges(enlarged_cell, frame.pbc)])

    def _periodic_fragment_bonds(self, frame):
        preview = self.periodic_preview
        if preview is None:
            return
        groups = defaultdict(list)
        for i, j in preview.edges:
            opacity = self._connection_opacity(frame, (i, j))
            if opacity == 0:
                continue
            p = preview.image_positions[i] @ self.display_rotation + self.display_translation
            q = preview.image_positions[j] @ self.display_rotation + self.display_translation
            if self._length_sites:
                self._label_selected_bond(frame, i, j, p, q)
            midpoint = (p + q) / 2
            for atom,start,end in ((i,p,midpoint),(j,midpoint,q)):
                mode=self._atom_style(frame,atom)
                if mode=='Space filling':continue
                width=self.options.bond_scale*(.5 if mode=='Wireframe' else 1.)*1.08
                groups[opacity,width].append((start,end,self.atom_color(frame,atom,for_bond=True)))
        for (opacity,width), segments in groups.items():
            self._tube_segments(segments, width, opacity)

    def _hydrogen_bonds(self, frame, *, automatic=True):
        """Dashed manual links and optional geometric candidates."""
        groups = defaultdict(list)
        endpoints = defaultdict(list)
        for link in hydrogen_bond_links(frame, automatic):
            if self.boundary_display is not None and not link.manual:
                from .core import canonical_pair
                sources = self.boundary_display.source_indices
                pair = canonical_pair(sources[link.first], sources[link.second])
                if pair in self.source_frame.hbond_added or pair in self.source_frame.hbond_removed:
                    continue
            opacity = self._connection_opacity(frame, link.atoms)
            if opacity == 0:
                continue
            start, end = link.start, link.end
            length = float(np.linalg.norm(end-start))
            if length < 1.e-8:
                continue
            margin = min(.20, .24/length)
            count = max(2,min(36,round(length*(1-2*margin)/.29)))
            stride = (1-2*margin)/count
            for k in range(count):
                f0 = margin + (k+.21)*stride
                f1 = margin + (k+.79)*stride
                groups[opacity].append((start+(end-start)*f0, start+(end-start)*f1, '#4199AA'))
                endpoints[opacity].append((link.first, link.second, f0, f1))
        for opacity, segments in groups.items():
            self._tube_segments(segments, max(.018, min(.061, self.options.bond_scale * .31)), opacity,
                                endpoints=endpoints[opacity])

    def _cell(self, frame):
        if not any(frame.pbc):
            return
        edges = unit_cell_edges(frame.cell, frame.pbc)
        origin = self.display_translation + np.asarray(frame.info.get('cell_origin_fractional',(0,0,0))) @ frame.cell
        self._cell_lines([(p + origin, q + origin) for p, q in edges])

    def _cell_lines(self, edges):
        """Draw the lattice as unlit black lines, independent of surface finishes."""
        if not len(edges):
            return
        vertices = np.asarray(edges, dtype=np.float64).reshape(-1, 3)
        points = vtkPoints()
        points.SetData(numpy_to_vtk(vertices, deep=True))
        lines = vtkCellArray()
        lines.SetData(2, numpy_to_vtk(np.arange(len(vertices), dtype=np.int32), deep=True))
        geometry = vtkPolyData()
        geometry.SetPoints(points)
        geometry.SetLines(lines)
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(geometry)
        mapper.ScalarVisibilityOff()
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.PickableOff()
        prop = actor.GetProperty()
        prop.SetColor(0., 0., 0.)
        prop.LightingOff()
        prop.SetLineWidth(1.5)
        self._add_actor(actor)

    def _atom_style(self,frame,index):
        override=appearance(frame,index).representation
        return self.options.style if override=='Global' else override

    def _polyhedral_atom_hidden(self,frame,index):
        return (self.options.style=='Polyhedral' and not self.options.polyhedra_show_atoms
                and appearance(frame,index).representation=='Global')

    def _atom_radius(self, symbol, mode=None):
        mode = self.options.style if mode is None else mode
        if mode == 'Wireframe':
            return max(.008, self.options.bond_scale * .50)
        if mode == 'Space filling':
            from .display_reference import vesta_radius
            return vesta_radius(symbol, self.options.space_filling_radii) * self.options.space_filling_scale
        if mode == 'Sticks':
            return max(0.085, self.options.bond_scale * 1.18)
        size = max(0.09, radius(symbol) * self.options.atom_scale)
        if (mode == 'Ball and stick' and symbol == 'H'
                and self.options.atom_palette in ('Default', 'Sibyl')):
            size *= 1.15
        return size

    def _atom_display_radius(self, frame, index):
        """Radius of this source site, including its independent size override."""
        return (self._atom_radius(frame.symbols[index], self._atom_style(frame,index))
                * appearance(frame,index).size_scale)

    def _labels(self, frame, source_indices=None):
        from .crystal_planes import inside_cuts
        names = {}
        for i, (symbol, pos) in enumerate(zip(frame.symbols, frame.positions)):
            if not atom_is_drawn(frame, i) or self._polyhedral_atom_hidden(frame,i):
                continue
            if self.crystal_cuts and not inside_cuts([pos], self.crystal_cuts)[0]:continue
            style = appearance(frame, i)
            mode = self.options.labels if style.label_mode == 'Global' else style.label_mode
            if mode == 'None':
                continue
            if mode == 'Custom':
                text = style.label_text
            else:
                if mode not in names:
                    source=self.frame if self.boundary_display is not None or source_indices is not None else frame
                    names[mode] = atom_label_texts(source.symbols, mode, source.info.get('poscar_groups'),
                                                   info=source.info)
                source_index=(source_indices[i] if source_indices is not None else
                              int(self.boundary_display.source_indices[i]) if self.boundary_display is not None else i)
                text = names[mode][source_index]
            if not text:
                continue
            t = vtkBillboardTextActor3D()
            t.SetInput(text)
            t.PickableOff()
            prop = t.GetTextProperty()
            prop.SetFontSize(int(self.options.label_font_size))
            prop.SetBold(bool(self.options.label_bold))
            prop.SetColor(rgb(self.options.label_color))
            prop.SetOpacity(style.opacity)
            prop.SetJustificationToCentered()
            prop.SetVerticalJustificationToCentered()
            if self.options.label_font_file:
                prop.SetFontFamilyAsString('File')
                prop.SetFontFile(self.options.label_font_file)
            else:
                prop.SetFontFamilyAsString(self.options.label_font)
            self._add_actor(t)
            self.label_indices.append(i)
            self._label_actors.append(t)
            self._label_positions.append(np.asarray(pos, dtype=float).copy())
            self._label_radii.append(self._atom_display_radius(frame,i))

    def _place_labels(self, *_args):
        if not self._label_actors:
            return
        cam = self.renderer.GetActiveCamera()
        cp = np.asarray(cam.GetPosition(), dtype=float)
        parallel = bool(cam.GetParallelProjection())
        towards_cam = -np.asarray(cam.GetDirectionOfProjection(), dtype=float)
        for actor, pos, rad in zip(self._label_actors, self._label_positions, self._label_radii):
            direction = towards_cam if parallel else cp - pos
            n = np.linalg.norm(direction)
            if n > 1.e-12:
                direction = direction / n
            else:
                direction = np.array([0., 0., 1.])
            actor.SetPosition(*(float(x) for x in pos + direction * rad * 1.025))

    @staticmethod
    def _arrow_actor(vector, color):
        """Arrow extending precisely from world zero along vector."""
        vec = np.asarray(vector, dtype=float)
        length = np.linalg.norm(vec)
        if length < 1.e-9:
            return None, None
        xdir = vec / length
        tmp = np.array([0., 0., 1.]) if abs(xdir[2]) < .92 else np.array([0., 1., 0.])
        ydir = np.cross(tmp, xdir)
        ydir /= np.linalg.norm(ydir)
        zdir = np.cross(xdir, ydir)
        # Stretch only along the arrow. The transverse basis stays unit-sized,
        # so changing a vector's length does not enlarge its shaft or arrowhead.
        matrix = vtkMatrix4x4()
        for row in range(3):
            matrix.SetElement(row, 0, float(vec[row]))
            matrix.SetElement(row, 1, float(ydir[row]))
            matrix.SetElement(row, 2, float(zdir[row]))
        source = vtkArrowSource()
        source.SetShaftRadius(.022)
        source.SetTipRadius(.09)
        source.SetTipLength(min(.22, .22 / length))
        mapper = vtkPolyDataMapper()
        mapper.SetInputConnection(source.GetOutputPort())
        actor = vtkActor()
        actor.SetMapper(mapper)
        actor.SetUserMatrix(matrix)
        actor.GetProperty().SetColor(rgb(color))
        actor.PickableOff()
        return actor, (source, mapper, matrix)

    AXIS_COLORS = ('#E84B4B', '#32A466', '#3F7BE0')

    def _world_axes(self, frame):
        for (name, vec), c in zip(axis_vectors(frame, self.options.axes_basis,
                                               self.options.axes_length), self.AXIS_COLORS):
            actor, resources = self._arrow_actor(vec, c)
            if actor is None:
                continue
            actor.SetObjectName('lele-coordinate-axis')
            self._add_actor(actor)
            self._keepalive.append(resources)
            label = vtkBillboardTextActor3D()
            label.SetObjectName('lele-coordinate-axis')
            label.SetInput(name)
            label.SetPosition(*(float(x) for x in vec * 1.08))
            label.GetTextProperty().SetFontSize(18)
            label.GetTextProperty().SetBold(True)
            label.GetTextProperty().SetJustificationToCentered()
            label.GetTextProperty().SetVerticalJustificationToCentered()
            label.GetTextProperty().SetColor(rgb(c))
            label.PickableOff()
            self._add_actor(label)

    def make_corner_marker(self, frame):
        """Rotating axis directions with letters that always face the viewer.

        The marker contains arrows only. Attach its billboards directly to
        the overlay renderer so assembly paths cannot change their 3-D anchors.
        """
        assembly = vtkPropAssembly()
        assembly.SetObjectName('lele-coordinate-axis')
        self.detach_corner_labels()
        self.corner_labels=[]
        self._corner_label_positions=[]
        self._corner_label_fonts=[]
        for (name, vec), c in zip(axis_vectors(frame, self.options.axes_basis,
                                               self.options.axes_length, corner=True), self.AXIS_COLORS):
            actor, resources = self._arrow_actor(vec, c)
            if actor is None:
                continue
            assembly.AddPart(actor)
            self._keepalive.append(resources)
            label = vtkBillboardTextActor3D()
            label.SetObjectName('lele-coordinate-axis')
            label.SetInput(name)
            label.GetTextProperty().SetColor(rgb(c))
            label.GetTextProperty().SetFontSize(self.options.label_font_size)
            label.GetTextProperty().SetBold(True)
            label.GetTextProperty().SetJustificationToCentered()
            label.GetTextProperty().SetVerticalJustificationToCentered()
            label.SetPosition(*(float(x) for x in vec * 1.15))
            self._corner_label_positions.append(label.GetPosition())
            self._corner_label_fonts.append(label.GetTextProperty().GetFontSize())
            # Pixel-sized text must not feed back into the marker camera's
            # world bounds as the view rotates or the glyph texture updates.
            label.UseBoundsOff()
            label.PickableOff()
            self.corner_labels.append(label)
        assembly.PickableOff()
        return assembly

    def detach_corner_labels(self):
        if self._corner_label_renderer is not None:
            if self._corner_label_observer is not None:
                self._corner_label_renderer.RemoveObserver(self._corner_label_observer)
            for label in self.corner_labels:
                self._corner_label_renderer.RemoveActor(label)
        self._corner_label_renderer = None
        self._corner_label_observer = None
        self._corner_layout_view = None

    def attach_corner_labels(self, renderer):
        self.detach_corner_labels()
        self._corner_label_renderer = renderer
        for label in self.corner_labels:
            renderer.AddActor(label)
        self._corner_label_observer = renderer.AddObserver('StartEvent', self._layout_corner_labels)

    def _layout_corner_labels(self, *_args):
        """Keep complete corner glyphs inside the viewport as the camera rotates."""
        renderer = self._corner_label_renderer
        window = renderer.GetRenderWindow() if renderer is not None else None
        if window is None or not self.corner_labels:
            return
        width, height = window.GetSize()
        if width < 1 or height < 1:
            return
        from vtkmodules.vtkRenderingCore import vtkTextRenderer
        camera = self.renderer.GetActiveCamera()
        view = (camera.GetPosition(), camera.GetFocalPoint(), camera.GetViewUp(),
                camera.GetParallelScale(), camera.GetViewAngle(), camera.GetParallelProjection(),
                window.GetSize(), renderer.GetViewport(), tuple(self._corner_label_fonts))
        if view != self._corner_layout_view:
            for label, position, font in zip(self.corner_labels, self._corner_label_positions,
                                             self._corner_label_fonts):
                label.SetPosition(position)
                label.GetTextProperty().SetFontSize(font)
            self._corner_layout_view = view
        left, bottom, right, top = renderer.GetViewport()
        left, right = left * width, right * width
        bottom, top = bottom * height, top * height
        text_renderer = vtkTextRenderer.GetInstance()
        for label in self.corner_labels:
            prop = label.GetTextProperty()
            bounds = [0, 0, 0, 0]
            if not text_renderer.GetBoundingBox(prop, label.GetInput(), bounds, window.GetDPI()):
                continue
            available = (max(1., right-left-6), max(1., top-bottom-6))
            fit = min(1., available[0]/max(1, bounds[1]-bounds[0]+1),
                      available[1]/max(1, bounds[3]-bounds[2]+1))
            if fit < 1.:
                prop.SetFontSize(max(1, int(prop.GetFontSize()*fit)))
                text_renderer.GetBoundingBox(prop, label.GetInput(), bounds, window.GetDPI())
            renderer.SetWorldPoint(*label.GetPosition(), 1.)
            renderer.WorldToDisplay()
            x, y, z = renderer.GetDisplayPoint()
            target_x = min(max(x, left+3-bounds[0]), right-3-bounds[1])
            target_y = min(max(y, bottom+3-bounds[2]), top-3-bounds[3])
            if abs(target_x-x) > .01 or abs(target_y-y) > .01:
                renderer.SetDisplayPoint(target_x, target_y, z)
                renderer.DisplayToWorld()
                point = renderer.GetWorldPoint()
                if abs(point[3]) > 1.e-12:
                    label.SetPosition(*(value/point[3] for value in point[:3]))

    def _dipole_arrows(self,frame):
        if not frame.symbols:return
        vector=np.asarray(self.dipole_vector) @ self.display_rotation;center=frame.positions.mean(axis=0);arrows=[]
        if self.options.dipole_mode in ('Total','Total + components'):arrows.append((self.dipole_label,vector,'#a32ab5',True))
        if self.options.dipole_mode in ('Components','Total + components'):
            for k,color in enumerate(self.AXIS_COLORS):
                part=np.zeros(3);part[k]=vector[k];arrows.append((self.dipole_label+'xyz'[k],part,color,False))
        for name,value,color,total in arrows:
            direction=value*self.options.dipole_scale;actor,resources=self._arrow_actor(direction,color)
            if actor is None:continue
            for k in range(3):resources[2].SetElement(k,3,float(center[k]))
            self._add_actor(actor);self._keepalive.append(resources)
            label=vtkBillboardTextActor3D();magnitude=np.linalg.norm(value) if total else value[np.argmax(np.abs(value))]
            label.SetInput(f'{name} {magnitude:.3f} D');label.SetPosition(*(center+direction*1.1))
            label.GetTextProperty().SetColor(rgb(color));label.GetTextProperty().SetFontSize(self.options.label_font_size)
            label.PickableOff();self._add_actor(label)

    def _mode_arrows(self, vectors, selected):
        data = np.asarray(vectors, dtype=float)
        if data.shape != self.frame.positions.shape or not np.isfinite(data).all(): return
        frame=self.frame
        if self.boundary_display is not None:
            display=self.boundary_display;ids=display.source_indices;frame=display.frame
            data=data[ids]
            phonon=self.source_frame.info.get('_qe_phonon_preview')
            if phonon is not None:
                from .periodic_geometry import normalized_positions
                reference=self.source_frame.clone();reference.positions=np.asarray(phonon['reference_positions'])
                _,floors=normalized_positions(reference)
                phase=2*np.pi*((display.shifts-floors[ids])@phonon['q_fractional'])+phonon['arrow_phase']
                data=phonon['real'][ids]*np.cos(phase)[:,None]-phonon['imaginary'][ids]*np.sin(phase)[:,None]
            indices=range(len(data)) if selected is None else [i for i,source in enumerate(ids) if source in selected]
        else:indices=range(len(data)) if selected is None else selected
        peak = float(np.linalg.norm(data, axis=1).max())
        if peak < 1.e-15: return
        for i in indices:
            if not 0 <= i < len(data) or not atom_is_drawn(frame, i): continue
            vector = data[i] @ self.display_rotation * (self.mode_vector_length / peak)
            actor, resources = self._arrow_actor(vector, '#008a95')
            if actor is None: continue
            for k in range(3): resources[2].SetElement(k, 3, float(frame.positions[i, k]))
            actor.PickableOff()
            actor.GetProperty().SetOpacity(appearance(frame, i).opacity)
            self._add_actor(actor); self._keepalive.append(resources); self.mode_arrow_actors.append(actor)

    def _volume(self, volume):
        # Backwards-compatible single-field renderer used by utilities/tests.
        from .surface_rendering import draw_volume
        draw_volume(self, volume, volume_surface_specs(self.options))

    def display_site(self, index, position):
        """Return the appearance-bearing frame and row for a displayed atom."""
        if self.boundary_display is not None and getattr(self, '_image_rows', None):
            row = self._image_rows.get((index, tuple(np.asarray(position).round(8))))
            if row is not None:
                return self.boundary_display.frame, row
        return self.frame, index

    def _highlights(self):
        if self.frame is None:
            return
        if self.selected_image_positions is not None:
            selected = set(self.selected)
            locations = [(i, np.asarray(p) @ self.display_rotation + self.display_translation)
                         for i, p in self.selected_image_positions if i in selected]
        elif self.boundary_display is not None:
            selected=set(self.selected)
            locations=[(i,p) for i,p in self.displayed_atoms() if i in selected]
        else:
            locations=[]
            for i in self.selected:
                if not 0 <= i < len(self.frame.symbols): continue
                location = self.frame.positions[i]
                if self.periodic_preview is not None and i in self.periodic_preview.image_positions:
                    location = self.periodic_preview.image_positions[i] @ self.display_rotation + self.display_translation
                locations.append((i, location))
        for i,location in locations:
            if not (0 <= i < len(self.frame.symbols)):
                continue
            local, row = self.display_site(i, location)
            if not atom_is_drawn(local, row):
                continue
            actor = vtkFollower();actor.SetCamera(self.renderer.GetActiveCamera())
            actor.SetMapper(self._selection_outline_mapper())
            actor.SetPosition(*[float(x) for x in location])
            mode = self._atom_style(local, row)
            size = max(.12, self._atom_display_radius(local, row) * 1.15)
            if mode == 'Sticks':
                size = self._atom_display_radius(local, row) * 1.2
            actor.SetScale(size)
            actor.GetProperty().SetColor(.08, .78, .27)
            actor.GetProperty().SetOpacity(appearance(local, row).opacity)
            actor.GetProperty().SetLineWidth(9.0);actor.GetProperty().LightingOff()
            actor.PickableOff()
            self._add_actor(actor)
            self.atom_highlights.append(actor)
            self.highlight_indices.append(i)

    def _selection_outline_mapper(self):
        if self._outline_mapper is not None:
            return self._outline_mapper
        # One camera-facing closed silhouette, never a wire mesh across
        # the sphere or its center label. Repeat the first point ID to
        # close the solid polyline without a seam at 0/2*pi.
        points=vtkPoints();lines=vtkCellArray()
        angles=np.linspace(0.,2*np.pi,128,endpoint=False)
        lines.InsertNextCell(len(angles)+1)
        for angle in angles:
            lines.InsertCellPoint(points.InsertNextPoint(np.cos(angle),np.sin(angle),0.))
        lines.InsertCellPoint(0)
        outline=vtkPolyData();outline.SetPoints(points);outline.SetLines(lines)
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(outline)
        self._outline_mapper = mapper
        return mapper

    def _select_fragment_highlights(self, indices):
        self.replace_highlights(indices)

    def replace_highlights(self, indices, image_positions=None):
        """Replace the screen-facing rings without touching scene geometry."""
        indices = list(indices)
        if self.selected == indices and self.selected_image_positions is None and image_positions is None:
            return
        old = set(self.atom_highlights)
        for actor in old:
            self.renderer.RemoveViewProp(actor)
        self.dynamic[:] = [actor for actor in self.dynamic if actor not in old]
        self.fragment_geometry_actors[:] = [actor for actor in self.fragment_geometry_actors if actor not in old]
        self.atom_highlights.clear()
        self.highlight_indices.clear()
        self.selected = indices
        self.selected_image_positions = None if image_positions is None else list(image_positions)
        self._highlights()
        self.fragment_geometry_actors.extend(self.atom_highlights)

    def _pick_candidates(self, display_x, display_y, right):
        """Cull distant centers in bulk. The final hit and depth tests stay in VTK."""
        atoms = self.displayed_atoms()
        if len(atoms) < 96:
            return atoms
        view = self.renderer
        camera = view.GetActiveCamera()
        window = view.GetRenderWindow()
        if (window is None or window.GetStereoRender() or window.GetTileScale() != (1, 1)
                or view.GetViewport() != (0., 0., 1., 1.) or view.GetPixelAspect() != (1., 1.)
                or camera.GetUseOffAxisProjection() or camera.GetUseExplicitProjectionTransformMatrix()):
            return atoms
        size = np.asarray(window.GetSize(), float)
        if np.any(size <= 0):
            return atoms
        matrix = camera.GetCompositeProjectionTransformMatrix(view.GetTiledAspectRatio(), 0., 1.)
        transform = np.array([[matrix.GetElement(i, j) for j in range(4)] for i in range(4)])
        frame = self.frame
        if frame.atom_appearance or getattr(self, '_image_rows', None):
            radii = np.array([self._atom_display_radius(*self.display_site(i, p)) for i, p in atoms])
        else:
            radii_by_symbol = {s: self._atom_radius(s) for s in set(frame.symbols)}
            radii = np.array([radii_by_symbol[frame.symbols[i]] for i, _ in atoms])
        positions = np.asarray([p for _, p in atoms])
        # Project both points like the exact picker, including perspective.
        # Keep singular projections and a pixel of slack around all hits.
        def pixels(points):
            projected = points @ transform[:3, :3].T + transform[:3, 3]
            w = points @ transform[3, :3] + transform[3, 3]
            return (projected[:, :2] / w[:, None] + 1.) * (.5 * size)
        with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
            centers = pixels(positions)
            outer = pixels(positions + radii[:, None] * right)
            radius_px = np.maximum(9., np.linalg.norm(outer - centers, axis=1))
            distance = np.linalg.norm(centers - (display_x, display_y), axis=1)
            far = (distance > 1.1 * radius_px + 1.) & np.isfinite(distance)
        return [atoms[i] for i in np.flatnonzero(~far)]

    def pick_index(self, display_x: int, display_y: int, width: int = 0, height: int = 0):
        """Pick visible atom sphere in VTK *bottom-left-origin* display pixels.

        Uses the true projected sphere radius rather than a hardcoded 18 px
        centre-only test. Prioritize frontmost atom for overlapping balls.
        """
        self.last_pick_position = None
        frame = self.frame
        if frame is None:
            return None
        camera = self.renderer.GetActiveCamera()
        d = np.asarray(camera.GetDirectionOfProjection(), dtype=float)
        up = np.asarray(camera.GetViewUp(), dtype=float)
        right = np.cross(d, up)
        length = float(np.linalg.norm(right))
        right = right / length if length > 1.e-12 else np.array([1., 0., 0.])
        hits = []
        candidates = self._pick_candidates(display_x, display_y, right)
        for i, pos in candidates:
            local, row = self.display_site(i, pos)
            if not atom_is_drawn(local, row):
                continue
            p = np.asarray(pos, dtype=float)
            self.renderer.SetWorldPoint(*[float(x) for x in p], 1.)
            self.renderer.WorldToDisplay()
            sx, sy, sz = self.renderer.GetDisplayPoint()
            mode = self._atom_style(local, row)
            rad = self._atom_display_radius(local, row)
            self.renderer.SetWorldPoint(*[float(x) for x in p + right * rad], 1.)
            self.renderer.WorldToDisplay()
            xx, yy, _ = self.renderer.GetDisplayPoint()
            px_radius = max(6., float(np.hypot(xx - sx, yy - sy)))
            if mode == 'Wireframe':
                px_radius = 9.
            dist = float(np.hypot(sx - display_x, sy - display_y))
            if dist <= px_radius * 1.10:
                # VTK display depth: nearer is smaller; subtract an estimate
                # of the sphere's front-facing depth for visual overlap.
                eye_depth = float(np.linalg.norm(np.asarray(camera.GetPosition()) - p) - rad)
                if camera.GetParallelProjection():
                    eye_depth = float(np.dot(p - np.asarray(camera.GetPosition()), d) - rad)
                hits.append((eye_depth, dist / px_radius, i, p.copy()))
        if not hits:
            return None
        hit = min(hits, key=lambda item: item[:3])
        self.last_pick_position = hit[3]
        return hit[2]

    def displayed_atoms(self):
        return self._crystal_visible_atoms()


def set_isometric_view(renderer: vtkRenderer):
    """Apply true orthographic isometry without modifying atoms or cell.

    The camera looks along the Cartesian (1, 1, 1) diagonal.  The view-up
    is perpendicular to this direction, preserving 120-degree projected axes.
    """
    cam = renderer.GetActiveCamera()
    # Reset scene bounds first so the camera's focal point matches the actual
    # visible model, even after loading a file with an offset origin.
    renderer.ComputeVisiblePropBounds()
    renderer.ResetCamera()
    centre = np.asarray(cam.GetFocalPoint(), dtype=float)
    span = max(10., float(cam.GetDistance()))
    look = np.array([1., 1., 1.]) / np.sqrt(3.)
    up = np.array([-1., -1., 2.]) / np.sqrt(6.)
    cam.SetFocalPoint(*centre)
    cam.SetPosition(*(centre + span * look))
    cam.SetViewUp(*up)
    cam.SetParallelProjection(True)
    cam.OrthogonalizeViewUp()
    renderer.ResetCamera()
    renderer.ResetCameraClippingRange()
