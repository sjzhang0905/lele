"""Canvas labels for displayed bonds, using their actual periodic image endpoints."""
import numpy as np


def add_length_labels(draw, segments):
    from vtkmodules.vtkCommonCore import vtkPoints, vtkStringArray
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from vtkmodules.vtkRenderingLabel import vtkLabeledDataMapper
    from vtkmodules.vtkRenderingCore import vtkActor2D
    from .renderer import rgb

    if not segments:
        return
    positions = np.array([(p + q) * .5 for p, q in segments])
    visible = np.ones(len(positions), dtype=bool)
    if draw.crystal_cuts:
        from .crystal_planes import inside_cuts
        visible = inside_cuts(positions, draw.crystal_cuts)
    points = vtkPoints()
    labels = vtkStringArray()
    labels.SetName('Bond lengths')
    seen = set()
    for point, (p, q), show in zip(positions, segments, visible):
        if not show:
            continue
        distance = np.linalg.norm(q - p)
        key = (*np.round(point, 7), round(distance, 7))
        if key in seen:
            continue
        seen.add(key)
        points.InsertNextPoint(*point)
        labels.InsertNextValue(f'{distance:.3f} Å')
    data = vtkPolyData()
    data.SetPoints(points)
    data.GetPointData().AddArray(labels)
    mapper = vtkLabeledDataMapper()
    mapper.SetInputData(data)
    mapper.SetLabelModeToLabelFieldData()
    mapper.SetFieldDataName(labels.GetName())
    prop = mapper.GetLabelTextProperty()
    prop.SetColor(rgb(draw.options.label_color))
    prop.SetFontSize(draw.options.label_font_size)
    prop.SetBold(draw.options.label_bold)
    prop.SetJustificationToCentered()
    prop.SetVerticalJustificationToBottom()
    actor = vtkActor2D()
    actor.SetMapper(mapper)
    actor.PickableOff()
    draw.renderer.AddViewProp(actor)
    draw.dynamic.append(actor)
