"""Portable tests with small synthetic data only."""
from pathlib import Path
from struct import pack
from types import SimpleNamespace
import numpy as np
import pytest
from ase.units import Bohr,Hartree
from lele.core import Frame,Document,Volume
from lele.molecular_bonds import (printed_orders,closed_shell,reconstructed_orders,
                                  MAYER,LOWDIN,MULLIKEN,NAO)
from lele.gaussian_basis import GaussianShell,GaussianWavefunction
from lele.gaussian_properties import ElectronicSpectrum,Transition,TransitionContribution
from lele.orca_tda import read_vector,TDAState
from lele.state_fields import build_map,metrics
from lele.field_export import export_active_cube
from test_periodic_fragment_ui_v171 import gui


def test_wrapped_nbo_and_truncation(tmp_path):
    path = tmp_path/"job.out"
    txt = """ Wiberg bond index matrix in the NAO basis:
 Atom 1 2
 ---- ------ ------
 1. C 0 1.5
 2. N 1.5 0
 3. H 0 0.9900
 Atom 3
 ---- ------
 1. C 0.0000
 2. N .99
 3. H 0
 Wiberg bond index, Totals by atom:
 Atom 1
 1. C 1.5
 Atom-atom overlap-weighted NAO bond order:
 Atom 1
 1. C 1
"""
    path.write_text(txt)
    records,warnings = printed_orders(path,["C","N","H"])
    assert not warnings and len(records)==1
    assert records[0].method==NAO
    assert records[0].values=={(0,1):1.5,(0,2):0.,(1,2):.99}
    path.write_text(txt.split(" 3. H 0\n")[0])
    records,warnings = printed_orders(path,["C","N","H"])
    assert not records and warnings


def test_orca_signed_pairs_sparse_repeated_tables(tmp_path):
    path = tmp_path/"a.log"
    path.write_text("""MULLIKEN OVERLAP CHARGES
----------
B( 0-C , 1-H ): -1.23D-1 B( 0-C, 2-N ): 0.2000
Mayer bond orders larger than 0.100000
B( 0-C , 1-H ) : 0.3200
LOEWDIN BOND ORDERS (THRESH 0.050000)
--------
B(0-C,1-H) : .5550
Mayer bond orders larger than 0.200000
B(0-C,1-H): .9000
""")
    records,issues = printed_orders(path,["C","H","N"])
    assert [d.method for d in records]==[MULLIKEN,MAYER,LOWDIN,MAYER] and not issues
    assert records[0].values[0,1]==pytest.approx(-.123)
    assert records[1].threshold==.1 and (0,2) not in records[1].values
    assert records[2].threshold==.05 and records[3].values=={(0,1):.9}
    assert len(printed_orders(path,["C","H","N"],stop=9)[0])==3
    assert not printed_orders(path,["O","H","N"])[0]


def test_two_center_closed_shell_and_incomplete_rejection():
    overlap=.25
    c=np.array([[1.,1.],[1.,-1.]])/np.sqrt([[2+2*overlap],[2-2*overlap]])
    pos=np.array([[0.,0,0],[1.,0,0]])
    wf=GaussianWavefunction(pos,[GaussianShell(p/Bohr,0,np.ones(1),np.ones(1)) for p in pos],
                            {"restricted":c},[("restricted",1,2.,-.5),("restricted",2,0.,.1)],"test")
    rec=reconstructed_orders(SimpleNamespace(path=Path("h.fchk"),wavefunction=wf))
    assert [v.values[0,1] for v in rec]==pytest.approx([1.,1.,.4])
    wf.coefficients["restricted"]=c[:1,:]
    with pytest.raises(ValueError,match="square"):
        closed_shell(wf)
    wf.coefficients["restricted"]=c
    wf.orbitals[0]=("restricted",1,1.,-.5)
    with pytest.raises(ValueError,match="doubly"):
        closed_shell(wf)


def test_checked_binary_vector_and_nto(tmp_path):
    path=tmp_path/"a.cis"
    head=pack("<9i",1,0,1,2,3,-1,-1,-1,-1)
    header=pack("<6idd",4,0,1,0,0,0,.2,0.)
    x=np.array([[0.,.8],[.6,0.]],dtype="<f8")
    data=head+header+x.tobytes()
    path.write_bytes(data)
    t=Transition(1,"Singlet",.2*Hartree,228.,1.,
                 contributions=[TransitionContribution(0,3,.8)])
    xx,i,a=read_vector(path,t,4,2)
    wf=SimpleNamespace(coefficients={"alpha":np.eye(4)})
    wt,e,h=TDAState(None,wf,xx,i,a,(),1,.2*Hartree).nto()
    assert wt==pytest.approx([.64,.36])
    assert np.allclose(h[:,:2].T@np.diag(np.sqrt(wt))@e[:,2:],x)
    with pytest.raises(ValueError,match="count"):
        read_vector(path,t,4,2,expected_roots=2)
    t.contributions[0].coefficient=-.8
    with pytest.raises(ValueError,match="amplitude"):
        read_vector(path,t,4,2)
    t.energy_ev=2
    with pytest.raises(ValueError,match="energy"):
        read_vector(path,t,4,2)
    for b in (data[:-3],head[:10],data+data,pack("<i",2147483647)+data[4:]):
        path.write_bytes(b)
        with pytest.raises(ValueError):
            read_vector(path,t,4,2)


def test_affine_density_units_and_overlap():
    a=np.zeros((3,2,3))
    a[0,0,0]=1
    lattice=np.array([[.4,.3,0.],[0.,1,0.],[0.,0.,2.]])
    origin=np.array([2.,3.,4.])
    e=Volume(a/.8,origin,lattice,unit='e/Å³')
    h=Volume(np.roll(a,2,axis=0)*Bohr**3/.8,origin,lattice,unit='e/Bohr³')
    stats=metrics([e,h])
    assert stats['electron_integral']==pytest.approx(1.)
    assert stats['hole_integral']==pytest.approx(1.)
    assert stats['D_A']==pytest.approx(1.) and stats['Sr']==0.
    assert stats["hole_x_A"]==pytest.approx(2.8)
    assert metrics([e,e])['Sr']==pytest.approx(1.)
    h.origin=h.origin+.005
    with pytest.raises(ValueError,match="same grid"):
        metrics([e,h])
    h.origin=e.origin
    h.data[1,1,1]=-.02
    with pytest.raises(ValueError,match="non-negative"):
        metrics([e,h])


def gaussian_pair(tmp_path):
    frame=Frame(["C","O"],[[0,0,0],[1.2,0,0]])
    t=Transition(2,"Singlet-A",4.,310.,.5)
    src=Document(tmp_path/"missing.log","Gaussian output",[frame],
                 electronic_spectra=[ElectronicSpectrum(frame.clone(),[t])])
    paths=[]
    for k,role in enumerate(("Electron","Hole")):
        data=np.zeros((6,6,6))
        data[2+k,2,2]=1.
        field=Volume(data,np.zeros(3),np.eye(3)*Bohr,role,"e/Bohr³",provenance=dict(pair_role=role,state_number=2))
        p=tmp_path/f"{k}.cube"
        export_active_cube(p,Document(p,"CUBE",[frame],field),frame)
        paths.append(p)
    return src,paths


def test_external_gaussian_maps_and_reversed_roles(tmp_path):
    src,paths=gaussian_pair(tmp_path)
    result=build_map(src,0,0,external=paths)
    assert len(result.layers)==2 and result.metrics["D_A"]==pytest.approx(Bohr)
    assert result.document.volumes[0].provenance["state_label"]=="S2"
    with pytest.raises(ValueError,match="metadata"):
        build_map(src,0,0,external=paths[::-1])
    with pytest.raises(ValueError,match="distinct"):
        build_map(src,0,0,external=[paths[0]]*2)
    src.electronic_spectra[0].reference.positions[0,0]+=.01
    with pytest.raises(ValueError,match="coordinates"):
        build_map(src,0,0,external=paths)


def test_offline_project_relinks_gaussian_pair(tmp_path,gui):
    w=gui.window
    w._add_document_tree(0,w.doc)
    src,paths=gaussian_pair(tmp_path)
    w._attach_loaded_document(src)
    dialog=w.show_transition_results()
    assert dialog.spatial.display(options=dict(external=tuple(paths)))
    path=tmp_path/"a.lele"
    assert w.save_project_to(path)
    dialog.close()
    for p in paths:
        p.unlink()
    count=len(w.documents)
    assert w._load_project_path(path)
    w.change_frame(0,switch_doc=count+1)
    new=w.show_transition_results()
    assert new.spatial.show_button.isEnabled()
    assert new.spatial.display(),new.spatial.status.text()
    assert w.current_doc==count+2 and len(w.documents)==count*2
    assert w.doc.volume.provenance["state_number"]==2
    new.close()
