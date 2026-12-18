"""Unbonded atom samples on a dedicated legend canvas, independent of a model."""
from copy import deepcopy
from .backgrounds import apply_background, background_lightness, rgb, scene_background
from vtkmodules.vtkFiltersSources import vtkSphereSource
from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper,vtkTextActor
from .atom_appearance import appearance,atom_is_drawn
from .core import radius


def legend_samples(owner):
    """Snapshot the first visible sample of each element in source order."""
    frame=getattr(owner,'source_frame',owner.frame)
    if frame is None:return []
    visible={int(i) for i,_ in owner.displayed_atoms()};samples=[];seen=set()
    from .site_occupancy import site_species
    for i,symbol in enumerate(frame.symbols):
        if i not in visible or not atom_is_drawn(frame,i):continue
        for species,fraction in site_species(frame,i).items():
            if species in seen or fraction<=0:continue
            seen.add(species)
            size=(max(.09,radius(species)*owner.options.atom_scale)
                  if owner.options.style=='Wireframe' else owner._atom_radius(species))
            size *= appearance(frame,i).size_scale
            color=appearance(frame,i).color or owner._display_color(species)
            samples.append(dict(symbol=species,source_index=i,color=color,
                                opacity=appearance(frame,i).opacity,radius=size))
    return samples


class AtomLegend:
    """A complete standalone VTK scene: spheres and element labels only."""
    def __init__(self,renderer):
        self.vertical=False
        self.font_scale=2.;self.text_x=0.;self.text_y=.20
        self.center_x=.5;self.center_y=.5
        self.renderer=renderer;self.samples=[];self.actors=[];self.labels=[];self.spheres=[]
        from .lighting import create_lights
        self._lights = create_lights(renderer)
        cam=renderer.GetActiveCamera();cam.ParallelProjectionOn()
        cam.SetPosition(0,0,10);cam.SetFocalPoint(0,0,0);cam.SetViewUp(0,1,0);cam.SetParallelScale(2.)
        renderer.AddObserver('StartEvent',lambda *_:self.layout())

    def set_samples(self,samples,options):
        from .lighting import apply_surface_finish, update_lights
        update_lights(self._lights, options)
        self.renderer.RemoveAllViewProps();self.actors=[];self.labels=[];self.spheres=[]
        self.samples = deepcopy(samples)
        apply_background(self.renderer, options)
        for sample in self.samples:
            sphere=vtkSphereSource();sphere.SetThetaResolution(40);sphere.SetPhiResolution(32)
            mapper=vtkPolyDataMapper();mapper.SetInputConnection(sphere.GetOutputPort())
            actor=vtkActor();actor.SetMapper(mapper);actor.PickableOff()
            prop=actor.GetProperty();prop.SetColor(rgb(sample['color']));prop.SetOpacity(sample['opacity'])
            apply_surface_finish(prop, options)
            self.renderer.AddActor(actor);self.actors.append(actor);self.spheres.append(sphere)
            label=vtkTextActor();label.SetInput(sample['symbol']);label.PickableOff()
            label.SetObjectName('lele-atom-legend-label')
            label.GetPositionCoordinate().SetCoordinateSystemToNormalizedViewport()
            label.GetTextProperty().SetJustificationToCentered();label.GetTextProperty().SetBold(True)
            self.renderer.AddViewProp(label);self.labels.append(label)
        self.layout()

    def layout(self):
        if not self.samples:return
        background = scene_background(self.renderer)
        window=self.renderer.GetRenderWindow()
        width,height=window.GetSize() if window is not None else (800,300)
        width=max(1,width);height=max(1,height);aspect=width/height
        span = 4 * aspect
        count = len(self.samples)
        if self.vertical:
            spacing = min(2.4, 3.76 / count)
            radius = min(.62, spacing * .34, span * .19)
            font = min(24, height * spacing / 12, width * .095)
        else:
            spacing = min(2.4, .96 * span / count)
            radius = min(.62, spacing * .32)
            font = min(24, height * .075, width / count * .26)
        scale = radius / max(sample['radius'] for sample in self.samples)
        for k,(sample,actor,label,sphere) in enumerate(zip(self.samples,self.actors,self.labels,self.spheres)):
            offset = (k - (count - 1) / 2) * spacing
            prop = label.GetTextProperty()
            if self.vertical:
                x, y = -1.22 * radius, -offset
                prop.SetJustificationToLeft()
                prop.SetVerticalJustificationToCentered()
                label.SetPosition(self.center_x + .22 * radius / span + self.text_x,
                                  self.center_y + y / 4 + (self.text_y - .20))
            else:
                x, y = offset, .35
                prop.SetJustificationToCentered()
                prop.SetVerticalJustificationToBottom()
                label.SetPosition(self.center_x + x / span + self.text_x,
                                  self.text_y + self.center_y - .5)
            actor.SetPosition(x + (self.center_x - .5)*span, y + 4*(self.center_y - .5), 0)
            sphere.SetRadius(sample['radius']*scale)
            light = background_lightness(background, *label.GetPosition()) > .48
            label.GetTextProperty().SetColor(*((.10,.13,.18) if light else (.93,.95,.98)))
            prop.SetFontSize(max(1, round(self.font_scale * font)))
        self.renderer.ResetCameraClippingRange()
