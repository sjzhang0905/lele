"""Cross-check the visible workflows added in 4.7 against independent expectations."""
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PySide6.QtCore import Qt, QItemSelectionModel
from PySide6.QtWidgets import QLabel, QToolButton, QVBoxLayout

from lele.core import Frame
from test_periodic_fragment_ui_v171 import gui
from test_vasp_neb_dialog_v370 import app, documents


def test_cell_optimization_matches_record_numbers_before_or_after_link(tmp_path):
    from lele.cell_reference import read_cell_reference, apply_cell_reference
    from lele.trajectory_link import link_trajectory
    from lele.project_file import save_project, load_project
    from test_trajectory_link_v3170 import cp2k, opt, xyz
    cells = [np.array([[8,0,0],[1,9,0],[0,i,10+i]]) for i in (1,2)]
    output = cp2k(tmp_path,'CELL_OPT',opt(1,-10,.03)+opt(2,-11,.01))
    coords = xyz(tmp_path/'pos.xyz', [('i = 1, E = -10',1.),('i = 2, E = -11',1.2)])
    table = tmp_path/'run-1.cell'
    table.write_text('# Step Time [fs] Ax [Angstrom]\n' + ''.join(
        f"{i+1} 0 {' '.join(map(str,cell.flat))} {np.linalg.det(cell):.5f}\n"
        for i,cell in reversed(list(enumerate(cells)))))
    ref = read_cell_reference(table)
    for first in (True,False):
        doc = link_trajectory(output,coords,cell_reference=ref if first else None)
        if not first: apply_cell_reference(doc,ref)
        assert doc.frames[0].info['trajectory_step'] == 1
        for frame, cell in zip(doc.frames,cells,strict=True):
            np.testing.assert_array_equal(frame.cell,cell)
            assert all(frame.pbc)
        assert doc.frames[1].positions[1,2] == 1.2
        dest = tmp_path/'saved.lele'
        from lele.render_options import RenderOptions
        save_project(dest,dict(documents=[dict(document=doc,options=RenderOptions(),frame_index=1)],current_document=0))
        stored = load_project(dest)['documents'][0]['document']
        np.testing.assert_array_equal(stored.frames[-1].cell,cells[-1])
        broken = dict(ref,cells_by_step={'1':(cells[0]+.1).tolist()})
        with pytest.raises(ValueError,match='step 2'):
            apply_cell_reference(doc,broken)
        np.testing.assert_array_equal(doc.frames[0].cell,cells[0])


@pytest.mark.parametrize('axis_end', [1.2, .2])
def test_fractional_boundary_includes_exact_faces_and_clips_skew_cell(axis_end):
    from lele.boundary import boundary_view
    cell=np.array([[4.,0.,0.],[1.,4.,0.],[1.,1.,5.]])
    frac=np.array([[0,.25,.25],[.2,.5,.5],[.8,.5,.5]])
    frame=Frame(['C','O','N'],frac@cell,cell,(True,)*3)
    view=boundary_view(frame,((0,axis_end),(0,1),(0,1)))
    xs=np.linalg.solve(cell.T,view.frame.positions.T)[0]
    expected=[0,.2,.8,1,1.2] if axis_end>1 else [0,.2]
    np.testing.assert_allclose(sorted(xs),expected,atol=1.e-8)
    lines=np.array(view.cell_lines).reshape(-1,3)@np.linalg.inv(cell)
    assert np.isclose(lines[:,0].max(),axis_end)
    np.testing.assert_allclose(frame.positions,frac@cell)
    assert len(set(zip(view.source_indices,map(tuple,view.shifts)))) == len(xs)


def test_statistics_range_and_periodic_unique_images():
    from lele.bond_statistics import bond_sample
    crystal=Frame(['Cu'],[[6.,0.,0.]],np.eye(3)*2,(True,)*3)
    rows=bond_sample(crystal,'Cu','Cu',2.,2.)
    assert len(rows)==3 and {r[2] for r in rows}=={(-1,0,0),(0,-1,0),(0,0,-1)}
    molecule=Frame(['O','H','H'],[[0,0,0],[0,0,1],[0,1.5,0]])
    assert [r[3] for r in bond_sample(molecule,'O','H',.9,1.5)]==[1.,1.5]
    molecule.bond_snapshot=frozenset({(0,1)})
    assert len(bond_sample(molecule,'H','O',.9,2,bonded=True))==1


def test_bond_dialog_recalculates_and_shows_summary(gui):
    gui.attach(Frame(['O','H','H'],[[0,0,0],[0,0,1],[0,1.5,0]]))
    dlg=gui.window.show_bond_statistics()
    try:
        dlg.first.setCurrentText('O');dlg.second.setCurrentText('H');dlg.refresh()
        assert dlg.model.rowCount()==2 and '1.2500' in dlg.summary.text()
        dlg.high.setValue(1.2);dlg.refresh()
        assert dlg.model.rowCount()==1
    finally:dlg.close()


def test_add_atom_from_table_repeats_and_undoes(gui):
    from lele.element_picker import ElementPicker
    w=gui.window
    dlg=ElementPicker(w)
    buttons={b.text():b for b in dlg.findChildren(QToolButton)}
    assert len(buttons)==118
    buttons['Cu'].click()
    w._start_element_placement(dlg.symbol)
    with patch.object(w,'_placement_point',return_value=np.array([1.2,2.4,3.6])):
        old=len(w.frame.symbols)
        w._place_element(100,90);w._place_element(110,82)
    assert w.frame.symbols[old:]==['Cu','Cu']
    np.testing.assert_allclose(w.frame.positions[-1],[1.2,2.4,3.6])
    w.cancel_pointer_action()
    assert not w._adding_element
    w.undo_edit()
    assert len(w.frame.symbols)==old+1


def test_small_dialog_scrolls_to_last_item(app):
    from lele.dialog_policy import QDialog
    d=QDialog()
    layout=QVBoxLayout(d)
    for i in range(45):
        label=QLabel(str(i));label.setMinimumHeight(35);layout.addWidget(label)
    d.show();app.processEvents()
    try:
        assert d.height() < d.screen().availableGeometry().height()
        scroll=d._lele_scroll_area
        assert scroll.verticalScrollBar().maximum()>0
        scroll.ensureWidgetVisible(label);app.processEvents()
        assert scroll.verticalScrollBar().value()>0
    finally:d.close()


def test_caterpillar_as_editable_document_and_view_matched_cropped_gif(gui,tmp_path):
    from PIL import Image, ImageSequence
    from lele.vasp_neb import build_neb_path, natural_path_key
    from lele.vasp_neb_dialog import VaspNebDialog
    from lele.animation_export import GifSettings
    from lele.atom_appearance import AtomAppearance
    docs=sorted(documents(),key=natural_path_key)
    w=gui.window
    for doc in docs:w._attach_loaded_document(doc)
    w.frame.atom_appearance[2]=AtomAppearance(color='#774400')
    w.selection=[2]
    dlg=VaspNebDialog(build_neb_path(docs),w,w)
    try:
        assert not dlg.image_colors.isChecked()
        snapshot=dlg._display_snapshot()
        first,last=snapshot[0],snapshot[2]
        np.testing.assert_array_equal(first.positions[:-1],last.positions[:-1])
        assert not np.array_equal(first.positions[-1],last.positions[-1])
        assert first.atom_appearance[len(first.symbols)-1].color=='#774400'
        assert last.atom_appearance[len(last.symbols)-1].color=='#774400'
        before=docs[1].frames[0].positions.copy()
        dlg.scene.ResetCamera()
        camera=dlg.scene.GetActiveCamera()
        camera.Azimuth(17)
        pos=camera.GetPosition()
        filename=tmp_path/'path.gif'
        dlg.write_migration_gif(filename,GifSettings(width=280,height=160,last_frame=3,supersample=1,cropped=True))
        with Image.open(filename) as gif:
            images=[im.convert('RGB') for im in ImageSequence.Iterator(gif)]
            assert len(images)==3 and len({im.size for im in images})==1
            assert gif.size[0]<280 or gif.size[1]<160
            assert not np.array_equal(np.asarray(images[0]),np.asarray(images[-1]))
        doc=dlg.send_to_main()
        assert w.doc is doc and len(doc.frames)==1
        assert len(w.frame.symbols)==len(first.symbols)+2
        assert len(w.frame.info['neb_path_guides'])==2
        np.testing.assert_allclose(w.scene.GetActiveCamera().GetPosition(),pos)
        w.frame.positions[-1,0]+=1
        np.testing.assert_array_equal(docs[1].frames[0].positions,before)
    finally:dlg.close()


def test_color_scale_uses_requested_position_and_font():
    from vtkmodules.vtkCommonCore import vtkLookupTable
    from lele.core import Volume
    from lele.field_legend import field_legend
    from lele.render_options import RenderOptions
    opts=RenderOptions(field_legend_font_size=24,field_legend_x=.45,field_legend_y=.8)
    field=Volume(np.zeros((2,2,2)),np.zeros(3),np.eye(3),'test')
    bar=field_legend(field,vtkLookupTable(),'density',1,'#FFFFFF',opts)
    np.testing.assert_allclose(bar.GetPosition(),[.45-bar.GetWidth()/2,.71])
    assert bar.GetLabelTextProperty().GetFontSize()==24


def test_picker_batch_exports_selected_rows_and_rejects_existing_files(gui,tmp_path):
    from lele.field_export import cube_scalar_units
    from lele.formats import load_document
    from lele.orbital_picker import OrbitalPicker, initial_choice
    from lele.wavecar_export import export_bands
    from test_wavecar_field_ui_v321 import wave_document
    from lele.dialog_policy import QFileDialog
    w=gui.window
    doc=wave_document(tmp_path)
    w._attach_loaded_document(doc)
    w.wavecar_kind.setCurrentIndex(w.wavecar_kind.findData('real'))
    picker=OrbitalPicker(doc,initial_choice(None,doc.wavecar),w)
    picker.spins.setCurrentIndex(1);picker.kpoints.setCurrentIndex(1)
    select=picker.table.selectionModel()
    for row in (0,1):
        select.select(picker.model.index(row,0),QItemSelectionModel.SelectionFlag.Select|QItemSelectionModel.SelectionFlag.Rows)
    assert len(select.selectedRows())==2 and picker.batch_button.isEnabled()
    with patch.object(QFileDialog,'getExistingDirectory',return_value=str(tmp_path)):
        picker.batch_button.click()
    cubes=sorted(tmp_path.glob('WAVECAR_s2_k002_*_real.cube'))
    assert len(cubes)==2
    for band,p in enumerate(cubes):
        original=doc.wavecar.volume(1,1,band,'real')
        factor,unit,_=cube_scalar_units(original.unit)
        saved=load_document(p)
        assert saved.volume.unit==unit
        np.testing.assert_allclose(saved.volume.data,original.data*factor,atol=1.e-8)
    contents=cubes[0].read_bytes()
    with pytest.raises(FileExistsError):
        export_bands(doc.wavecar,doc.frames[0],tmp_path,1,1,[1,0],'real')
    assert cubes[0].read_bytes()==contents and not doc.modified
    picker.close()


def test_failed_batch_publishes_no_partial_cubes(tmp_path):
    from lele.wavecar_export import export_bands
    from test_wavecar_field_ui_v321 import wave_document
    doc=wave_document(tmp_path)
    wave=doc.wavecar
    def calculate(*,spin,kpoint,band,kind):
        if band==1:raise ValueError('invalid record')
        return original(spin,kpoint,band,kind)
    original=wave.volume
    with patch.object(wave,'volume',calculate),pytest.raises(ValueError,match='invalid record'):
        export_bands(wave,doc.frames[0],tmp_path,0,0,[0,1],'density')
    assert not list(tmp_path.glob('*.cube')) and not list(tmp_path.glob('.lele-bands-*'))


def test_fractional_boundary_widget_and_saved_scene(gui,tmp_path):
    from lele.project_file import save_project,load_project
    frame=Frame(['Cu','H'],[[.25,1,1],[1.5,1,1]],np.diag([2.,4.,5.]),(True,)*3)
    gui.attach(frame)
    w=gui.window
    bounds=((0.,1.2),(0.,1.),(0.,1.))
    w.boundary_panel.set_values(bounds)
    w._apply_boundary(w.boundary_panel.bounds())
    assert w.render_options.boundary_bounds==bounds
    view=w.renderer.boundary_display
    assert max(view.frame.positions[:,0])==2.25
    save_project(tmp_path/'ranges.lele',dict(documents=[dict(document=w.doc,options=w.render_options,frame_index=0)],current_document=0))
    saved=load_project(tmp_path/'ranges.lele')['documents'][0]['options']
    assert saved.boundary_bounds==bounds


def test_skew_periodic_statistics_agree_with_brute_force_and_offsets():
    from itertools import product
    from lele.bond_statistics import bond_sample
    from lele.core import Frame
    cell=np.array([[2.,0.,0.],[1.8,1.2,0.],[0,0,0.]])
    frame=Frame(['Fe','O','H'],[[.1,.1,3],[5.,3.5,3.2],[0,0,15]],cell,(True,True,False))
    actual=bond_sample(frame,'Fe','O',.2,3.5)
    expected={}
    for i,j in product(range(-9,10),repeat=2):
        shift=(i,j,0)
        d=np.linalg.norm(frame.positions[1]-frame.positions[0]+np.asarray(shift)@cell)
        if .2<=d<=3.5:expected[shift]=d
    assert {row[2] for row in actual}==expected.keys()
    assert all(np.isclose(d,expected[s]) for _,_,s,d in actual)


def test_finite_field_clipping_planes_follow_fractional_skew_boundary(tmp_path):
    from test_boundary_surface_v354 import ordinary_cube,render
    doc=ordinary_cube(tmp_path,skew=True)
    draw=render(doc,volume_signs='Positive',boundary_bounds=((0,1.2),(0,1),(0,1)))
    frame=doc.frames[0]
    checks=[(np.array([1.19,.5,.5])@frame.cell,True),(np.array([1.21,.5,.5])@frame.cell,False)]
    for actor in draw.field_actors:
        planes=actor.GetMapper().GetClippingPlanes()
        assert planes.GetNumberOfItems()==6
        for point,inside in checks:
            assert all(planes.GetItem(i).EvaluateFunction(point)>=-1e-8 for i in range(6))==inside
