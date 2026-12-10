"""Temporary, non-pickable COHP overlays independent of the bonding model."""
import numpy as np

from .cohp_structure import visible_pairs
from .crystal_planes import inside_cuts


def _caption(drawing, text, size, point=None):
    from vtkmodules.vtkRenderingCore import vtkTextActor
    tag = vtkTextActor()
    tag.SetObjectName('lele-cohp-ef' if point is not None else 'lele-cohp-key')
    tag.SetInput(text)
    tag.PickableOff()
    tag.UseBoundsOff()
    prop = tag.GetTextProperty()
    prop.SetFontFamilyToArial()
    prop.SetFontSize(size)
    prop.SetBold(True)
    prop.SetColor(.060, .21, .31)
    prop.SetBackgroundColor(1., 1., 1.)
    prop.SetBackgroundOpacity(.90)
    coord = tag.GetPositionCoordinate()
    if point is None:
        prop.SetJustificationToRight()
        prop.SetVerticalJustificationToTop()
        coord.SetCoordinateSystemToNormalizedViewport()
        coord.SetValue(.982, .98, 0.)
    else:
        prop.SetJustificationToCentered()
        prop.SetVerticalJustificationToCentered()
        coord.SetCoordinateSystemToWorld()
        coord.SetValue(*point)
    drawing._add_actor(tag)


def _image(drawing, index, position):
    from vtkmodules.vtkFiltersSources import vtkSphereSource
    from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper
    from .renderer import rgb

    source = vtkSphereSource()
    source.SetThetaResolution(18)
    source.SetPhiResolution(18)
    source.SetRadius(max(.12, min(.35, drawing._atom_display_radius(drawing.frame, index))))
    mapper = vtkPolyDataMapper()
    mapper.SetInputConnection(source.GetOutputPort())
    ball = vtkActor()
    ball.SetMapper(mapper)
    ball.SetPosition(*position)
    ball.GetProperty().SetColor(rgb(drawing.atom_color(drawing.frame, index)))
    ball.GetProperty().SetOpacity(.60)
    ball.PickableOff()
    ball.SetObjectName('lele-cohp-image')
    drawing._add_actor(ball)


def draw_cohp_labels(drawing, link):
    pairs = visible_pairs(link, drawing.source_frame, drawing.boundary_display,
                          drawing.options.boundary_preserve_origin)
    lines, images = [], set()
    for bond, p, q, missing in pairs:
        p, q = np.asarray([p, q]) @ drawing.display_rotation + drawing.display_translation
        if drawing.crystal_cuts and not inside_cuts([p, q], drawing.crystal_cuts).all():
            continue
        lines.append((p, q, '#237598'))
        if missing is not None:
            key = (missing, tuple(np.round(q, 7)))
            if key not in images:
                _image(drawing, missing, q)
                images.add(key)
        label = f'{bond.total.ef:.{link.decimals}f}'
        _caption(drawing, label, link.font, (p + q) * .5)
    if lines:
        # The guide remains visible for computed pairs outside LELE's bond cutoff.
        guide = drawing._tube_segments(lines, .031)
        guide.PickableOff()
        guide.SetObjectName('lele-cohp-guide')
        _caption(drawing, '-ICOHP(EF)  [eV]', link.font)
