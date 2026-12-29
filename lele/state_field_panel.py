"""Shared calculation/row-specific controls for transitions and UV-Vis."""
from dataclasses import dataclass, field
from pathlib import Path
from weakref import ref, finalize, WeakSet

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,
    QCheckBox,QSpinBox,QDoubleSpinBox,QComboBox,QMenu)

from .dialog_policy import QFileDialog, QMessageBox, owner_window
from .molecular_bonds import companion
from .operations import run_data_task
from .output_text import LoadCancelled
from .state_fields import StateMap, build_map, export_metrics, metric_row, state_label


@dataclass
class StateLinks:
    # Only transient paths, scalars and weak references, never project commands.
    cubes: dict = field(default_factory=dict)
    inputs: dict = field(default_factory=dict)
    shown: dict = field(default_factory=dict)
    rows: dict = field(default_factory=dict)
    panels: WeakSet = field(default_factory=WeakSet)


# Qt state and file paths must stay outside the project data model.
_sessions = {}


def _session(document):
    key = id(document)
    if key not in _sessions:
        _sessions[key] = StateLinks()
        finalize(document, _sessions.pop, key, None)
    return _sessions[key]


class StateFieldPanel(QWidget):
    def __init__(self,document,parent):
        super().__init__(parent)
        self.doc = document
        self.links = _session(document)
        self.links.panels.add(self)
        self.key = None
        self.busy = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(280)
        self.timer.timeout.connect(self.auto_display)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        bar = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItems(["Electron + hole","Signed NTO pair"])
        self.rank = QSpinBox()
        self.rank.setRange(1,999)
        self.rank.setPrefix("Pair ")
        self.rank.hide()
        self.spacing = QDoubleSpinBox()
        self.spacing.setRange(.04,.50)
        self.spacing.setSingleStep(.02)
        self.spacing.setValue(.16)
        self.spacing.setPrefix("Grid ")
        self.spacing.setSuffix(" Å")
        self.padding = QDoubleSpinBox()
        self.padding.setRange(1.,15.)
        self.padding.setDecimals(1)
        self.padding.setValue(3.5)
        self.padding.setSingleStep(.5)
        self.padding.setPrefix("Margin ")
        self.padding.setSuffix(" Å")
        self.show_button = QPushButton("Show on canvas")
        self.show_button.clicked.connect(self.display)
        self.follow = QCheckBox("Follow selection")
        self.follow.setToolTip("Reopen or compute the selected state when you change rows or click the UV-Vis curve.")
        self.sources = QPushButton("Sources…")
        menu = QMenu(self.sources)
        self.bind_action = menu.addAction("Link electron + hole CUBEs to this state…",self.bind_cubes)
        self.clear_action = menu.addAction("Unlink this CUBE pair",self.clear_cubes)
        self.orca_action = menu.addAction("Choose Molden + .cis for this calculation…",self.choose_orca)
        self.project_action = menu.addAction("Use fields saved in this project")
        self.project_action.setCheckable(True)
        self.project_action.setChecked(True)
        self.project_action.toggled.connect(self.refresh)
        self.sources.setMenu(menu)
        self.export = QPushButton("Metrics CSV…")
        self.export.setToolTip("Latest density metrics for every evaluated state of this output.")
        self.export.clicked.connect(self.save)
        for widget in (self.mode,self.rank,self.spacing,self.padding,self.show_button,self.follow,
                       self.sources,self.export):
            bar.addWidget(widget)
        bar.addStretch()
        layout.addLayout(bar)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.mode.currentIndexChanged.connect(self.refresh)
        for box in (self.spacing,self.padding,self.rank):
            box.valueChanged.connect(self.refresh)
        self.follow.toggled.connect(self.follow_changed)

    def activate(self,calculation,row):
        if (0 <= calculation < len(self.doc.electronic_spectra) and
                0 <= row < len(self.doc.electronic_spectra[calculation].transitions)):
            key = (calculation,row)
        else:
            key = None
        changed = self.key != key
        self.key = key
        self.timer.stop()
        self.setEnabled(key is not None)
        if key is None:
            self.status.setText("Select an excited state.")
            return
        if changed:
            self.summary_key = None
        self.refresh(schedule=changed)

    def current(self):
        calc,row = self.key
        sp = self.doc.electronic_spectra[calc]
        return sp,sp.transitions[row]

    def options(self):
        calc,_ = self.key
        if self.key in self.links.cubes:
            return dict(external=self.links.cubes[self.key])
        if self.project_action.isChecked():
            match = self.saved_fields(self.rank.value() if self.mode.currentIndex() else None)
            if match is not None:
                return dict(saved=id(match))
        if calc in self.links.inputs:
            molden,cis = self.links.inputs[calc]
        else:
            molden = companion(self.doc.path,(".molden",".molden.input"))
            cis = companion(self.doc.path,(".cis",))
        return dict(molden=molden,cis=cis,spacing=self.spacing.value(),padding=self.padding.value(),
                    pair=self.rank.value()-1 if self.mode.currentIndex() else None)

    def saved_fields(self,pair):
        host = owner_window(self)
        sp,t = self.current()
        if sp.reference is None:
            return None
        for doc in reversed(getattr(host,'documents',())):
            view = getattr(host,'_document_views',{}).get(id(doc))
            if (view is None or not view.saved_state or not view.state_source or
                    view.state_source() is not self.doc or doc.modified or doc.volume is None or
                    len(doc.volumes)!=2 or not doc.frames):
                continue
            meta = doc.volumes[0].provenance
            if (meta.get("calculation")!=self.key[0]+1 or meta.get("state_row")!=self.key[1]
                    or meta.get("state_number")!=t.number or meta.get("excitation_ev")!=t.energy_ev
                    or meta.get("nto_pair")!=pair or doc.frames[0].symbols!=sp.reference.symbols
                    or not np.allclose(doc.frames[0].positions,sp.reference.positions,atol=2.e-4,rtol=0)):
                continue
            return doc
        return None

    def signature(self,options):
        def stamp(value):
            if isinstance(value,tuple):
                return tuple(stamp(v) for v in value)
            if isinstance(value,Path):
                try:
                    stat = value.stat()
                    return (str(value),stat.st_mtime_ns,stat.st_size)
                except OSError:
                    return (str(value),None)
            return value
        return self.key,tuple((k,stamp(v)) for k,v in options.items())

    def refresh(self,*_,schedule=True):
        if self.key is None or self.busy:
            return
        sp,t = self.current()
        orca = sp.label.startswith("ORCA") and t.state.lower().startswith("singlet")
        linked = self.key in self.links.cubes
        use_orca = orca and not linked
        for widget in (self.mode,self.spacing,self.padding):
            widget.setVisible(use_orca)
        self.rank.setVisible(use_orca and bool(self.mode.currentIndex()))
        self.clear_action.setEnabled(linked)
        self.orca_action.setEnabled(orca)
        self.bind_action.setEnabled(sp.reference is not None)
        self.export.setEnabled(bool(self.links.rows))
        options = self.options()
        saved = "saved" in options
        self.project_action.setEnabled(saved or self.saved_fields(None) is not None or self.saved_fields(1) is not None)
        self.spacing.setEnabled(not saved)
        self.padding.setEnabled(not saved)
        ready = saved or linked or (use_orca and options.get("molden") and options.get("cis"))
        self.show_button.setEnabled(bool(ready and sp.reference is not None))
        if saved:
            source = "Saved project fields"
        elif linked:
            source = " + ".join(p.name for p in options["external"])
        elif ready:
            source = options["molden"].name+" + "+options["cis"].name
        elif orca:
            source = "Choose Molden + .cis or link electron and hole CUBEs in Sources."
        else:
            source = "Link electron and hole density CUBEs for this state in Sources."
        if sp.reference is None:
            source = "No reference structure to verify a grid against."
        self.status.setText(f"{state_label(t)} · {t.energy_ev:.4f} eV  ·  {source}")
        self.status.setToolTip(source)
        self.timer.stop()
        if schedule and self.follow.isChecked() and self.show_button.isEnabled():
            self.timer.start()

    def follow_changed(self,checked):
        self.timer.stop()
        if checked and self.show_button.isEnabled():
            self.timer.start()

    def auto_display(self):
        if self.isVisible() and self.follow.isChecked() and self.show_button.isEnabled():
            self.display()

    def bind_cubes(self):
        if self.key is None:
            return
        key = self.key
        t = self.current()[1]
        paths = []
        for role in ("electron","hole"):
            directory = paths[0].parent if paths else self.doc.path.parent
            path,_ = QFileDialog.getOpenFileName(self,f"{state_label(t)} · {role} density (unlabelled CUBE = e/Bohr³)",
                                                  str(directory),"CUBE (*.cube *.cub);;All files (*)")
            if not path or self.key != key:
                return
            paths.append(Path(path))
        if self.display(options={"external":tuple(paths)}):
            self.links.cubes[key] = tuple(paths)
            self.refresh(schedule=False)
            self.restore_note()
            self.notify_panels()

    def clear_cubes(self):
        self.links.cubes.pop(self.key,None)
        self.links.rows.pop(self.key,None)
        self.refresh(schedule=False)
        self.notify_panels()

    def choose_orca(self):
        if self.key is None:
            return
        key = self.key
        path,_ = QFileDialog.getOpenFileName(self,"ORCA orbitals from orca_2mkl",str(self.doc.path.parent),
                                             "Molden (*.molden *.molden.input);;All files (*)")
        if not path:
            return
        cis,_ = QFileDialog.getOpenFileName(self,"ORCA TDA vectors",str(Path(path).parent),"ORCA (*.cis);;All files (*)")
        if cis and self.key == key:
            self.links.inputs[key[0]] = (Path(path),Path(cis))
            self.project_action.setChecked(False)
            self.refresh()
            self.notify_panels()

    def notify_panels(self):
        from shiboken6 import isValid
        for panel in self.links.panels:
            if panel is self or not isValid(panel):
                continue
            if panel.key == self.key:
                panel.refresh(schedule=False)
                if getattr(self,'summary_key',None)==self.signature(self.options()) and panel.options()==self.options():
                    panel.summary,panel.detail = self.summary,self.detail
                    panel.restore_note()
            panel.export.setEnabled(bool(self.links.rows))

    def restore_note(self):
        self.status.setText(self.summary)
        self.status.setToolTip(self.detail)

    def display(self,*_,options=None):
        self.timer.stop()
        if self.busy or self.key is None:
            return False
        host = owner_window(self)
        if not hasattr(host,"_document_index") or host._document_index(self.doc) is None:
            self.status.setText("Reopen this calculation in the main window.")
            return False
        key = self.key
        if options is None:
            options = self.options()
        signature = self.signature(options)
        self.busy = True
        try:
            cached = self.links.shown.get(signature)
            existing = cached[0]() if cached else None
            idx = None if existing is None else host._document_index(existing)
            if idx is not None and not existing.modified and existing.volume is not None:
                host.change_frame(0,switch_doc=idx)
                self.summary,self.detail,record = cached[1:]
            else:
                if "saved" in options:
                    derived = self.saved_fields(self.rank.value() if self.mode.currentIndex() else None)
                    if derived is None or id(derived)!=options["saved"]:
                        raise ValueError("This project field is no longer available.")
                    meta = derived.volumes[0].provenance
                    result = StateMap(derived,[],derived.format_name,meta.get("metrics",{}),
                                      tuple(meta.get("nto_weights",())))
                    host.change_frame(0,switch_doc=host._document_index(derived))
                else:
                    from .deferred_analysis import prepare
                    if not options.get('external') and not prepare(host, 'orbitals', document=self.doc):
                        return
                    result = run_data_task(self,"Preparing state-specific fields",
                            lambda:build_map(self.doc,*key,**options),cancellable=True)
                    if key != self.key or signature != self.signature(options):
                        raise ValueError("State or input file changed during calculation. Select the state again.")
                    derived = result.document
                    view = host._new_document_view(derived,surface_layers=result.layers)
                    view.state_source = ref(self.doc)
                    host._document_views[id(derived)] = view
                    host._document_labels[id(derived)] = result.label
                    host._attach_loaded_document(derived)
                _,t = self.current()
                record = metric_row(result,t) if result.metrics else None
                lines = derived.note.splitlines()
                self.summary = state_label(t)+"  ·  "+"  ·  ".join(lines[2:] if record else lines[1:])
                self.detail = derived.note
                if result.weights:
                    self.detail += "\nNTO weights\n"+"\n".join(
                        f"{i+1}   {n:.8f}" for i,n in enumerate(result.weights) if n > 1.e-9)
                self.links.shown[signature] = (ref(derived),self.summary,self.detail,record)
            if record:
                self.links.rows[key] = record
            self.summary_key = signature
            self.restore_note()
            self.export.setEnabled(bool(self.links.rows))
            self.notify_panels()
            return True
        except LoadCancelled:
            self.status.setText("Cancelled. No new fields were added.")
        except (ValueError,OSError,IndexError,MemoryError,np.linalg.LinAlgError,OverflowError,KeyError,TypeError) as exc:
            self.status.setText(f"Cannot show this state · {exc}")
            self.status.setToolTip(str(exc))
        finally:
            self.busy = False
        return False

    def save(self):
        path,_ = QFileDialog.getSaveFileName(self,"Save evaluated density metrics",
                str(self.doc.path.with_name(self.doc.path.stem+"_state_metrics.csv")),"CSV (*.csv)")
        if path:
            try:
                export_metrics(path,[record for _,record in sorted(self.links.rows.items())])
            except OSError as exc:
                QMessageBox.warning(self,"Export failed",str(exc))
