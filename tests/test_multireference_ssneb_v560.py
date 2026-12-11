"""Multireference method boundaries, variable-cell paths and their normal desktop routes."""
from pathlib import Path

import numpy as np
import pytest
from ase.units import Hartree
from lele.formats import load_document
from lele.project_file import load_project, save_project
from lele.render_options import RenderOptions
from lele.ssneb import build_ssneb_path
from test_periodic_fragment_ui_v171 import gui


def cas_log(normal=True):
    body = """O   R   C   A
ORCA-CASSCF
CARTESIAN COORDINATES (ANGSTROEM)
--------------------------------
Ni  0.0 0.0 0.0

Number of active electrons ... 8
Number of active orbitals ... 5
   Active       10 -   14 (5 orbitals)
MACRO-ITERATION 1:
BLOCK 0 MULT= 3 NROOTS=1
ROOT 0: E= -99.5 Eh
 1.00000 [ 0]: 22211
 N(occ)= 1.60 1.60 1.60 1.60 1.60
 E(CAS)= -99.89 Eh DE= 0.000
 ---- THE CAS-SCF GRADIENT HAS CONVERGED ----
"""
    if not normal:
        return body+'ORCA finished by error termination in CASSCF\n'
    return body+"""CASSCF RESULTS
CAS-SCF STATES FOR BLOCK 0 MULT= 3 NROOTS=1
ROOT 0: E= -100.000000 Eh
 0.999 [ 3]: 22211
CAS-SCF STATES FOR BLOCK 1 MULT= 1 NROOTS=1
ROOT 0: E= -99.980000 Eh
 1.000 [ 4]: 22202
NEVPT2 Results
 MULT 3, ROOT 0
 Total Energy (E0+dE) : E = -102.20
 MULT 1, ROOT 0
 Total Energy (E0+dE) : E = -102.22
FINAL SINGLE POINT ENERGY -102.21
****ORCA TERMINATED NORMALLY****
"""


def model_input():
    entries = '\n'.join(f'{i} {j} "{i*0.5 if i==j else 0:.4f}"' for i in range(5) for j in range(i+1))
    return '%lft\nNEl= 8\nShell_PQN= 0, 0, 3, 0\nPARAMETERS\nF2dd= 8.4\nend\nFUNCTIONS\n'+entries+'\nend\nend\n*xyz Charge Multiplicity\nAtom 0 0 0\n*\n'


def outcar(image, steps):
    setup = '' if image in (0,3) else ' LNEBCELL = .TRUE.\n IMAGES = 2\n'
    text = ' vasp.6.4.1\n POTCAR: PAW_PBE Si\n ions per type = 1\n IBRION = 3\n'+setup
    for s in steps:
        energy = -10+[0, 2, 1, -1][image]+.001*s
        c = 5+.2*image+.01*s
        text += f""" Iteration {s}(  1)
 direct lattice vectors                 reciprocal lattice vectors
 4 0 0    0 0 0
 0.2 4 0  0 0 0
 0 0 {c}  0 0 0
 POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------
 {image*.1}  0  0   .01  0  0

 FREE ENERGIE OF THE ION-ELECTRON SYSTEM (eV)
 free  energy   TOTEN  = {energy:.8f} eV
 energy  without entropy= {energy+.2:.8f}  energy(sigma->0) = {energy+.1:.8f}
"""
        if image in (1,2):
            text += (f' NEB: distance to prev, next image, angle between 9.0 9.0 100\n'
                     f' NEBCELL: distance to prev, next image, angle between {image} {image+1} 110\n'
                     ' NEBCELL: par spring, perp REAL, dneb 0.03 0.02 0\n')
    return text


def band_files(folder, endpoint=False, grouped=False):
    paths = []
    for n in reversed(range(4 if endpoint else 3)):
        steps = (1,2,4) if n==1 else (2,4) if n==2 else (7,8)
        path = folder/(f'{n:02}/OUTCAR' if grouped else f'OUTCAR{n}')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(outcar(n,steps))
        paths.append(path)
    return paths


def roundtrip(tmp_path, doc):
    project = tmp_path/'state.lele'
    save_project(project,dict(documents=[dict(document=doc,options=RenderOptions(),frame_index=0)],current_document=0))
    doc.path.unlink(missing_ok=True)
    return load_project(project)['documents'][0]['document']


def test_normal_log_corrects_order_without_mixing_initial_and_sa(tmp_path):
    p = tmp_path/'output.log'
    p.write_text(cas_log())
    doc = load_document(p)
    data, = doc.multireference
    rows = data.state_rows()
    assert [r[2] for r in rows if r[0]=='CASSCF'] == [3,1]
    assert [r[2] for r in rows if r[0]=='NEVPT2'] == [1,3]
    assert [r[5] for r in rows if r[0]=='NEVPT2'] == pytest.approx([0,.02*Hartree])
    assert data.roots['CASSCF'][0].configurations == [('22211',.999)]
    assert data.averages['Final single point'] == -102.21
    assert roundtrip(tmp_path,doc).multireference[0].state_rows() == rows


def test_gradient_converged_but_aborted_and_compound_jobs(tmp_path):
    path = tmp_path/'cas.out'
    path.write_text('JOB NUMBER 1\n'+cas_log(False)+'JOB NUMBER 2\n'+cas_log())
    a,b = load_document(path).multireference
    assert 'error termination' in a.status and 'CASSCF' not in a.roots
    assert a.setup['CAS-SCF gradient'].startswith('Converged')
    assert b.status=='Normal termination' and len(b.roots['CASSCF'])==2


def test_inputs_and_model_placeholder(tmp_path):
    p = tmp_path/'input.inp'
    p.write_text('! def2-SVP\n%casscf\n nel 8\n norb 5\n mult 3,1\n nroots 10,15\nend\n* xyzfile 0 3 "aligned sample.xyz"\n')
    assert load_document(p).frames == []
    (tmp_path/'aligned sample.xyz').write_text('1\nsample\nNi 1 0 0\n')
    doc = load_document(p)
    assert doc.frames[0].info['converter_mult'] == 3
    assert doc.multireference[0].setup['Requested roots']=='10,15'
    model = tmp_path/'model.lft.inp'
    model.write_text(model_input())
    d = load_document(model)
    assert not d.frames
    field = d.multireference[0].ligand_fields['LFT input model']
    assert [r[1] for r in field.levels] == [0,.5,1.,1.5,2.]
    assert field.matrix_unit=='eV' and field.parameters['F2dd (eV)']==8.4
    assert field.angular_amplitude(3,1,0,0) == pytest.approx(-field.angular_amplitude(3,0,1,0))


def test_property_joins_state_arrays_and_honors_units(tmp_path):
    from ase.units import Bohr
    from lele.orca_multireference_files import _array
    assert _array([' &A [&Type "ArrayOfDoubles", &Dim (2,3)]',' 0 1','','0 4 3','1 2 1',' 2','','0 7','1 8'],'A') == [[4,3,7],[2,1,8]]
    p = tmp_path/'case.property.txt'
    body = '$Geometry\n &GeometryIndex 1\n &CartesianCoordinates [&Type "Coordinates", &Dim(1,4), &Units "Bohr"]\n Ni 1 0 0\n$End\n$CAS_SCF_Energies\n &GeometryIndex 1\n'
    for field,values in {'Block':[1,0],'Mult':[1,3],'Root':[0,0],'totalEnergy':[-8.2,-8.1]}.items():
        body += f' &{field} [&Type "Array", &Dim (2,1)]\n 0\n\n0 {values[0]}\n1 {values[1]}\n'
    p.write_text(body+'$End\n')
    doc = load_document(p)
    assert doc.frames[0].positions[0,0]==pytest.approx(Bohr)
    assert [(s.block,s.mult,s.energy) for s in doc.multireference[0].roots['CASSCF']]==[(1,1,-8.2),(0,3,-8.1)]


@pytest.mark.parametrize('grouped', [True,False])
@pytest.mark.parametrize('endpoint', [True,False])
def test_ssneb_uses_common_steps_endpoint_and_nebcell_metric(tmp_path, grouped, endpoint):
    paths = band_files(tmp_path,endpoint,grouped)
    band = build_ssneb_path([load_document(p) for p in paths])
    doc = band.document()
    assert band.steps==(2,4) and band.missing==([] if endpoint else [3])
    d = band.path_data(2)
    assert [f.info['vasp_ionic_step'] for f in d['frames']] == ([8,2,2,8] if endpoint else [8,2,2])
    np.testing.assert_allclose(d['distance'], [0,1,3,6] if endpoint else [0,1,3])
    np.testing.assert_allclose(d['volume'],16*np.array([5+.2*n+.01*s for n,s in enumerate([8,2,2,8][:len(d['frames'])])]))
    if endpoint:
        assert d['barriers'] == pytest.approx((1.994,2.994))
    else:
        assert d['barriers'] is None
    assert band.path_data(4,'E0')['energy'][1]-band.path_data(4,'TOTEN')['energy'][1]==pytest.approx(.1)
    assert not np.shares_memory(doc.frames[0].positions,band.at(0,4).positions)
    restored=roundtrip(tmp_path,doc)
    np.testing.assert_equal(restored.ssneb.path_data(2)['volume'],d['volume'])


def test_interior_gap_conflicting_images_composition_and_duplicate(tmp_path):
    p=tmp_path/'OUTCAR1'
    p.write_text(outcar(1,(1,3)))
    (tmp_path/'OUTCAR0').write_text(outcar(0,(5,)))
    end=tmp_path/'OUTCAR3'
    end.write_text(outcar(3,(8,)))
    paths = [p, tmp_path/'OUTCAR0', end]
    band=build_ssneb_path([load_document(f) for f in paths])
    data=band.path_data(1)
    assert band.missing==[2] and np.isnan(data['distance'][-1]) and data['barriers'] is None
    end.write_text(outcar(3,(8,)).replace('PAW_PBE Si','PAW_PBE C'))
    with pytest.raises(ValueError,match='atom order'):
        build_ssneb_path([load_document(f) for f in paths])
    end.write_text(outcar(2,(1,)).replace('IMAGES = 2','IMAGES = 3'))
    with pytest.raises(ValueError,match='consistent'):
        build_ssneb_path([load_document(f) for f in paths])
    nested=tmp_path/'01'
    nested.mkdir()
    (nested/'OUTCAR').write_text(p.read_text())
    with pytest.raises(ValueError,match='Duplicate'):
        build_ssneb_path([load_document(f) for f in [p, nested/'OUTCAR']])


def test_desktop_association_and_ssneb_canvas(gui,tmp_path,monkeypatch):
    w=gui.window
    xyz=tmp_path/'Ni.xyz'
    xyz.write_text('1\n\nNi 0 0 0\n')
    w._open_path_now(xyz)
    mol=w.doc
    log=tmp_path/'cas.out'
    log.write_text(cas_log())
    model=tmp_path/'model.lft.inp'
    model.write_text(model_input())
    assert w._associate_loaded_file(mol,[log,model])
    dialog=w._analysis_windows[-1]
    assert len(dialog.rows)==4 and dialog.source.count()==2
    dialog.source.setCurrentIndex(1)
    dialog.view.setCurrentIndex(dialog.view.findText('LFT input model · angular d orbital (3D)'))
    dialog.level.setCurrentIndex(3)
    assert len(dialog.rows)==5 and dialog.fig.axes[0].name=='3d'
    from lele.multireference_workflow import show
    assert show(w,mol) is dialog
    assert w._associate_loaded_file(mol,[model,model])
    assert dialog not in w._analysis_windows
    dialog=w._analysis_windows[-1]
    assert dialog.source.count()==2
    dialog.close()
    from lele.neb_input_dialog import VaspNebInputDialog
    def accept(chooser):
        chooser.build()
        return chooser.result()
    monkeypatch.setattr(VaspNebInputDialog, 'exec', accept)
    for p in band_files(tmp_path):
        w._open_path_now(p)
    dialog=w.show_ssneb()
    source=w.doc
    assert dialog.open_image(2) is source and w.frame.info['ssneb_image']==2
    dialog.step.setCurrentIndex(0)
    snapshot=dialog.open_image(1)
    assert w.doc is snapshot and w.frame.info['ssneb_step']==2
    assert w.frame.cell[2,2] == pytest.approx(5.22)
    assert dialog.open_image(2) is snapshot
    dialog.view.setCurrentIndex(3)
    assert dialog.fig.axes[0].name=='3d'
    dialog.close()



def test_ailft_uncertainties_do_not_replace_parameters(tmp_path):
    path = tmp_path/'fit.out'
    path.write_text(cas_log().split('FINAL SINGLE POINT ENERGY')[0]+"""
AILFT MATRIX ELEMENTS (CASSCF)
Slater-Condon Parameters (electronic repulsion) :
F2dd = 0.4 a.u. = 10.88 eV = 87789.8 cm**-1
Block 1
AI-Root 0: E(AI)= 0.10 eV -> LF-Root 0: 0.11 eV S= 0.99 Delta= -0.01 eV
Total RMS error g= 0.01 eV
Confidence intervals (95%) computed from the square root of the
diagonal elements of the covariance matrix:
F2dd = 20.0 a.u. = 544.23 eV = 4389492.6 cm**-1
****ORCA TERMINATED NORMALLY****
""")
    field = load_document(path).multireference[0].ligand_fields['CASSCF']
    assert field.parameters['F2dd (eV)']==10.88
    assert field.fitted_states==[(1,0,.1,0,.11,.99,-.01)]
    assert field.rms_ev==.01
