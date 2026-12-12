"""Horizontal scalar bars shared by mapped surfaces and field slices."""
from vtkmodules.vtkRenderingAnnotation import vtkScalarBarActor

from .field_mapping import is_esp_field


def legend_lookup(lookup, multiplier):
    if multiplier == 1.:
        return lookup
    scaled = lookup.NewInstance()
    scaled.DeepCopy(lookup)
    if lookup.IsA('vtkColorTransferFunction'):
        node = [0.] * 6
        scaled.RemoveAllPoints()
        for index in range(lookup.GetSize()):
            lookup.GetNodeValue(index, node)
            scaled.AddRGBPoint(node[0] * multiplier, *node[1:])
    else:
        scaled.SetTableRange(*(x * multiplier for x in lookup.GetRange()))
    return scaled


def set_legend_contrast(bar, options, background=None):
    from .backgrounds import background_lightness, option_background
    x, y = bar.GetPosition()
    light = background_lightness(option_background(options, background),
                                 x + bar.GetWidth()/2., y + bar.GetHeight()/2.)
    shade = .1 if light > .5 else .95
    for text in (bar.GetTitleTextProperty(), bar.GetLabelTextProperty()):
        text.SetColor(shade, shade, shade)


def field_legend(volume, lookup, title, row, background, options=None):

    bar = vtkScalarBarActor()
    multiplier = 1.
    if is_esp_field(volume) and (unit := getattr(options, 'esp_legend_unit', '')):
        from .esp_units import recognized, factor
        source = recognized(volume.unit) or getattr(options, 'esp_source_unit', '')
        if recognized(source):
            multiplier = factor(source, unit)
            if title == volume.unit or not title:
                title = unit
            else:
                title = title.rsplit(' [', 1)[0] + f' [{unit}]'
    bar._lele_esp_multiplier = multiplier
    bar.SetLookupTable(legend_lookup(lookup, multiplier))
    bar.SetOrientationToHorizontal()
    width = .38 if is_esp_field(volume) else .76
    center = getattr(options, 'field_legend_x', .5)
    bottom = min(.92, max(0., getattr(options, 'field_legend_y', .02)))
    direction = -1 if bottom > .64 else 1
    bar.SetPosition(max(0., min(1.-width, center-width/2.)), bottom + direction*row*.09)
    bar.SetWidth(width)
    bar.SetHeight(.08)
    bar.SetTitle(title)
    bar.SetNumberOfLabels(5)
    bar.SetLabelFormat('%.3g')
    bar.SetUnconstrainedFontSize(True)
    set_legend_contrast(bar, options, background)
    for text in (bar.GetTitleTextProperty(), bar.GetLabelTextProperty()):
        text.SetFontSize(getattr(options, 'field_legend_font_size', 12))
        text.BoldOff()
        text.ItalicOff()
        text.ShadowOff()
    bar.PickableOff()
    bar.UseBoundsOff()
    return bar
