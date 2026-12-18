"""Optional integration checks, using a local directory of calculation outputs."""
import os
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest

from lele.formats import load_document
from lele.molecular_bonds import MAYER, NAO, MULLIKEN, LOWDIN, printed_orders, reconstructed_orders
from lele.orca_tda import load_state
from lele.state_fields import build_map
from test_periodic_fragment_ui_v171 import gui


@pytest.fixture
def examples():
    if "LELE_MOLECULAR_SAMPLES" not in os.environ:
        pytest.skip("Optional Gaussian/ORCA integration data. See docs/LELE_v6.1.0b1_CN.md")
    return Path(os.environ["LELE_MOLECULAR_SAMPLES"])


def test_molecular_reference_files(examples):
    d = load_document(examples/'Benzonitrile_WBI.out')
    data,messages = printed_orders(d.path,d.frames[0].symbols)
    assert not messages and [rec.method for rec in data]==[NAO]
    assert len(data[0].values)==78 and data[0].values[6,7]==2.8477
    records = reconstructed_orders(load_document(examples/"Benzonitrile_WBI.fchk"))
    assert records[0].method == MAYER and records[0].values[6,7] == pytest.approx(2.99233854)
    d = load_document(examples/"pNA_TDA.log")
    raw,messages = printed_orders(d.path,d.frames[0].symbols)
    derived = reconstructed_orders(load_document(examples/"pNA_TDA.molden"))
    assert not messages and {rec.method:len(rec.values) for rec in raw}=={MAYER:17,LOWDIN:42,MULLIKEN:39}
    for rec in raw:
        match = next(r for r in derived if r.method==rec.method)
        assert max(abs(match.values[p]-v) for p,v in rec.values.items()) < 5.e-5


def test_molecular_tda_all_roots(examples):
    d = load_document(examples/"pNA_TDA.log")
    assert len(d.electronic_spectra)==1 and len(d.electronic_spectra[0].transitions)==15
    args = dict(molden=examples/"pNA_TDA.molden",cis=examples/"pNA_TDA.cis")
    for i,t in enumerate(d.electronic_spectra[0].transitions):
        state = load_state(d,0,i,**args)
        assert state.number == i+1
        assert state.nto()[0].sum()==pytest.approx(1)
        if i < 3:
            assert state.nto()[0][0]==pytest.approx([.99947003,.94954152,.99896572][i],abs=6.e-9)
    result = build_map(d,0,1,**args)
    assert result.metrics['D_A']==pytest.approx(2.80528,abs=.005)
    assert result.metrics['Sr']==pytest.approx(.60156,abs=.006)
    for role in ("electron","hole"):
        assert result.metrics[role+"_integral"] == pytest.approx(1., abs=.003)


def test_molecular_canvas_dialogs(examples,gui,monkeypatch,tmp_path):
    from lele.dialog_policy import QMessageBox, QFileDialog
    from lele.field_export import export_active_cube
    from lele.project_file import load_project
    from PySide6.QtTest import QTest
    def warn(*args,**kwargs):
        pytest.fail(str(args[-1]))
    monkeypatch.setattr(QMessageBox,"warning",warn)
    w = gui.window
    w._add_document_tree(0,w.doc)
    w.resize(1300,840)
    w.show()
    w._attach_loaded_document(load_document(examples/"Benzonitrile_WBI.out"))
    assert w.bond_order_action.isEnabled()
    bonds = w.show_bond_orders()
    assert bonds.method.count() == 4
    assert bonds.model.record.method == NAO
    bonds.labels.setChecked(True)
    assert len(w.renderer.bond_order_rows) > 0
    bonds.table.selectRow(0)
    assert w.selection==[6,7]
    bonds.selected()
    assert bonds.model.rows==[(6,7)]
    bonds.method.setCurrentIndex(1)
    assert bonds.model.record.method==MAYER
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(tmp_path/"b.csv"),""))
    bonds.export()
    assert "2.992338" in (tmp_path/"b.csv").read_text()
    if os.getenv("LELE_CAPTURE"):
        bonds.grab().save(str(Path(os.environ["LELE_CAPTURE"])/"bonds.png"))
    bonds.close()
    assert not w.renderer.bond_order_rows
    doc = load_document(examples/"pNA_TDA.log")
    w._attach_loaded_document(doc)
    uv = w.show_spectrum("UV-Vis")
    gui.app.processEvents()
    assert uv.table.rowCount() == 15
    uv.pick_state(SimpleNamespace(button=1,inaxes=uv._axis,xdata=284.1))
    assert uv.table.currentRow()==1 and uv.spatial.key==(0,1)
    uv.open_details()
    details = uv._linked_details
    assert details.table.currentRow()==1 and details.details.rowCount()==1202
    uv.axis.setCurrentIndex(1)
    assert uv.table.currentRow()==1
    uv.pick_state(SimpleNamespace(button=1,inaxes=uv._axis,xdata=4.410836))
    assert details.table.currentRow()==2 and details.details.rowCount()==701
    details.table.selectRow(1)
    assert uv.table.currentRow()==1
    assert uv.spatial.display(),uv.spatial.status.text()
    assert w.doc.volume is not None and len(w.doc.volumes)==2
    assert w.doc.volumes[0].provenance['state_number']==2
    assert 'Sr' in uv.spatial.status.text()
    assert not w.renderer.field_warnings
    if os.getenv("LELE_CAPTURE"):
        for dialog,file in [(uv,"uv.png"),(details,"transitions.png")]:
            gui.app.processEvents()
            dialog.grab().save(str(Path(os.environ["LELE_CAPTURE"])/file))
    grids = w.doc
    assert uv.spatial.display() and w.doc is grids
    out = tmp_path/"state_metrics.csv"
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(out),""))
    uv.spatial.save()
    assert 'S2' in out.read_text() and 'D_A' in out.read_text()
    paths = [tmp_path/"e.cube",tmp_path/"h.cube"]
    for path,f in zip(paths,grids.volumes):
        grids.volume = f
        export_active_cube(path,grids,grids.frames[0])
    p = iter(paths)
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(next(p)),""))
    uv.spatial.bind_cubes()
    assert uv.spatial.links.cubes[(0,1)]==tuple(paths)
    assert w.doc is not grids and w.doc.volume.provenance["method"]=="Linked CUBEs"
    uv.spatial.clear_cubes()
    uv.spatial.mode.setCurrentIndex(1)
    assert uv.spatial.display(),uv.spatial.status.text()
    assert w.doc.volume.provenance["nto_pair"]==1
    assert w.doc.volume.data.min() < 0 < w.doc.volume.data.max()
    assert len(w.renderer.options.volume_surfaces)==4
    uv.spatial.mode.setCurrentIndex(0)
    uv.spatial.follow.setChecked(True)
    uv.table.selectRow(2)
    QTest.qWait(450)
    assert w.doc.volume.provenance["state_number"]==3
    uv.spatial.follow.setChecked(False)
    target = tmp_path/"state.lele"
    w.save_project_to(target)
    opened = load_project(target)
    saved = opened["documents"][-1]["document"]
    assert len(saved.volumes)==2 and saved.volumes[0].provenance["state_number"]==3
    assert opened["documents"][-1]["state_source_index"]==2
    assert len(opened["documents"][1]["bond_order_tables"][0][1])==4
    details.close()
    uv.close()
    gui.app.processEvents()
