"""Analysis window ownership and navigation. Import each dialog on demand."""
from PySide6.QtCore import Qt

from .dialog_policy import show_dialog


class AnalysisActions:
    def show_kpoint_mesh(self):
        if not self.kpoint_action.isEnabled():
            return
        from .kpoint_dialog import KPointDialog
        for dialog in self._analysis_windows:
            if isinstance(dialog, KPointDialog):
                dialog.sync_kpoint_frame()
                show_dialog(dialog)
                return dialog
        return self._show_analysis_window(KPointDialog(self), standalone=True)

    def show_bond_orders(self):
        from .bond_order_dialog import BondOrderDialog, _collect
        from .dialog_policy import QMessageBox
        from .operations import run_data_task
        from .output_text import LoadCancelled
        import numpy as np
        document, index = self.doc, self.frame_index
        if self.frame is None:
            return
        for dialog in self._analysis_windows:
            if isinstance(dialog, BondOrderDialog) and dialog.document is document and dialog.index == index:
                dialog.showNormal()
                dialog.raise_()
                return dialog
        view = self._document_views.get(id(document))
        try:
            collection = view.bond_order_tables.get(index) if view else None
            if collection is None:
                collection = run_data_task(self, 'Reading molecular bond orders',
                    lambda: _collect(document,index), cancellable=True)
                if view is not None and collection[1]:
                    view.bond_order_tables[index] = collection
            else:
                from .bond_order_dialog import validate_saved
                validate_saved(collection,document.frames[index])
        except LoadCancelled:
            return
        except (OSError,ValueError,np.linalg.LinAlgError,MemoryError,OverflowError) as exc:
            QMessageBox.warning(self,'Bond orders unavailable',str(exc))
            return
        return self._show_analysis_window(BondOrderDialog(document,index,collection,self))

    def show_density_of_states(self):
        from .dos_dialog import DensityOfStatesDialog
        # Inputs belong to this dialog. Unloading another document leaves it open.
        return self._show_analysis_window(DensityOfStatesDialog(self), standalone=True)

    def show_bond_statistics(self):
        if self.frame is None:return
        from .bond_statistics_dialog import BondStatistics
        return self._show_analysis_window(BondStatistics(self.frame,self.render_options.bond_cutoff,
            f'{self.doc.path.name} · frame {self.frame_index+1}',self))

    def show_short_contacts(self):
        if self.frame is None:
            return
        from .short_contacts_dialog import ShortContactsDialog
        context = f'{self.doc.path.name} · Frame {self.frame_index+1}'
        if self._active_vibration is not None:
            context = f'{self.doc.path.name} · Frequency reference {self._active_vibration[1]+1}'
        from .contact_cache import refresh_contacts, same_geometry
        if not hasattr(self, '_contact_cache'):
            refresh_contacts(self)
        source = self.frame
        threshold = getattr(self, '_short_contact_threshold', .6)
        try:
            rows = self._contact_cache.details(source, threshold)
        except Exception as exc:
            from .dialog_policy import QMessageBox
            QMessageBox.warning(self, 'Short contacts', str(exc))
            return
        if source is not self.frame or getattr(self, '_closing', False):
            return
        refresh_contacts(self)
        dialog = ShortContactsDialog(source, context, self, threshold, contacts=rows)

        def update_threshold(value):
            self._short_contact_threshold = value
            if same_geometry(dialog.frame, self.frame):
                self._contact_cache.remember(dialog.frame, value, dialog.contacts)
            refresh_contacts(self)

        dialog.thresholdChanged.connect(update_threshold)
        return self._show_analysis_window(dialog)

    def show_vasp_neb(self):
        from .vasp_neb_dialog import show_vasp_neb
        return show_vasp_neb(self)

    def show_multireference(self, document=None):
        from .multireference_workflow import show
        return show(self, document or self.doc)

    def show_ssneb(self, document=None):
        from .ssneb_workflow import show
        return show(self, document)

    def show_cp2k_neb(self, document=None):
        from .cp2k_neb_dialog import show_cp2k_neb
        return show_cp2k_neb(self, document or self.doc)

    def _jump_to_result_sequence(self,document,index,sequence=(),label=''):
        if index is None or not any(doc is document for doc in self.documents):return
        if self.doc is not document:
            self._activate_document(next(i for i, doc in enumerate(self.documents) if doc is document))
        from .workflow_ui import shared_sequence
        self._result_sequence = (document, shared_sequence(self, document, sequence), label) if sequence else None
        self._jump_to_result_frame(document,index)

    def _orca_dialog(self,kind):
        if self.doc is None:return
        from .orca_analysis_dialogs import NebDialog,GoatDialog,SocDialog,HessianDialog
        doc=self.doc
        jump=lambda i,seq,label:self._jump_to_result_sequence(doc,i,seq,label)
        if kind=='neb':
            if not doc.neb_runs:return
            dialog=NebDialog(doc,jump,self)
        elif kind=='goat':
            if not doc.conformer_ensembles:return
            dialog=GoatDialog(doc,jump,self)
        elif kind=='soc':
            from .deferred_analysis import prepare
            if not prepare(self, 'soc'):return
            if not doc.soc_results:
                self.statusBar().showMessage('No complete SOC records were found.', 6000)
                return
            dialog=SocDialog(doc,self)
        else:
            dialog=HessianDialog(doc,jump,lambda ai:self.select_vibration(next(i for i,d in enumerate(self.documents) if d is doc),ai,0),self)
        return self._show_analysis_window(dialog)

    def show_neb_results(self):return self._orca_dialog('neb')
    def show_scan_curve(self):
        doc = self.doc
        if doc is None or doc.calculation_results is None or not getattr(doc.calculation_results, 'scans', []):
            return
        from .orca_scan_dialog import ScanDialog
        return self._show_analysis_window(ScanDialog(doc, lambda index: self._jump_to_scan_frame(doc, index), self))

    def _jump_to_scan_frame(self, doc, index):
        from .analysis_targets import scan_sequence
        target = scan_sequence(doc.calculation_results, index)
        if target is not None:
            return self._jump_to_result_sequence(doc, index, *target)
        return self._jump_to_result_frame(doc, index)

    def show_goat_results(self):return self._orca_dialog('goat')
    def show_soc_results(self):return self._orca_dialog('soc')
    def show_hessian_results(self):return self._orca_dialog('hessian')

    def _show_analysis_window(self, dialog, *, standalone=False):
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog._lele_document = None if standalone else self.doc
        self._analysis_windows.append(dialog)
        dialog.finished.connect(lambda _=0: self._analysis_windows.remove(dialog)
                                if dialog in self._analysis_windows else None)
        show_dialog(dialog)
        return dialog

    def show_atom_legend(self):
        if self.frame is None or self.renderer is None:
            self.statusBar().showMessage('Open a structure before showing its atom legend.',5000);return
        from .atom_legend_dialog import AtomLegendDialog
        return self._show_analysis_window(AtomLegendDialog(self))

    def show_calculation_overview(self):
        if self.doc is None:
            return
        from .deferred_analysis import prepare
        if not prepare(self, 'forces'):
            return
        from .results_dialog import CalculationOverview
        return self._show_analysis_window(CalculationOverview(self.doc, self))

    def show_orbital_energies(self, checked=False, *, document=None):
        doc = document if document is not None else self.doc
        if doc is None:
            return
        from .deferred_analysis import prepare
        if not prepare(self, 'orbitals', document=doc):
            return
        from .orbital_dialog import OrbitalDialog
        return self._show_analysis_window(OrbitalDialog(doc, self))

    def show_transition_results(self):
        if self.doc is None:
            return
        from .deferred_analysis import prepare
        if not prepare(self):return
        if not any(s.transitions for s in self.doc.electronic_spectra):
            self.statusBar().showMessage('No complete excited-state transitions were found.', 6000)
            return
        from .transition_dialog import TransitionDialog
        return self._show_analysis_window(TransitionDialog(self.doc, self))

    def show_nmr_results(self):
        from .deferred_analysis import prepare
        if self.doc is None or not prepare(self, 'nmr'):
            return
        if not self.doc.nmr_results:
            self.statusBar().showMessage('No complete NMR shielding records were found.', 6000)
            return
        from .nmr_dialog import NMRDialog
        doc=self.doc;dialog=NMRDialog(doc,self)
        dialog.atomRequested.connect(lambda result,number:self._locate_nmr_atom(doc,result,number))
        return self._show_analysis_window(dialog)

    def _locate_nmr_atom(self,document,result_index,number):
        if not any(doc is document for doc in self.documents):return
        result=document.nmr_results[result_index];index=result.frame_index;reference=result.reference
        if index is None or reference is None or not 0<=index<len(document.frames):
            self.statusBar().showMessage('No matching source structure for this NMR dataset.',7000);return
        frame=document.frames[index]
        from .analysis_targets import reference_mapping
        mapping = reference_mapping(reference, frame)
        if mapping is None:
            self.statusBar().showMessage('The source structure has been edited; NMR atom locations refer to the original output.',7000);return
        if not 1<=number<=len(frame.symbols):return
        self._jump_to_result_frame(document,index)
        selected = mapping[number-1]
        self.selection=[selected];self.renderer.periodic_preview=None;self._sync_selection_to_table();self.refresh_scene()
        self.sidebar_tabs.setCurrentWidget(self.atom_panel);self.atom_panel.reveal_atom(selected)

    def _jump_to_result_frame(self, document, frame_index):
        index = next((i for i, doc in enumerate(self.documents) if doc is document), None)
        if index is None or not 0 <= frame_index < len(document.frames):
            return
        self.playback.stop()
        self.play_btn.setText('Play')
        self.change_frame(frame_index, switch_doc=index)

    def show_energy_curve(self):
        from .result_availability import dimer_only, has_curve_data
        from .deferred_analysis import prepare
        if not prepare(self, 'forces') or not has_curve_data(self.doc):
            return
        if dimer_only(self.doc):
            return self.show_dimer_results()
        from .convergence_dialog import ConvergenceDialog
        doc = self.doc
        return self._show_analysis_window(ConvergenceDialog(doc,
            lambda index: self._jump_to_result_frame(doc, index), self))

    def show_dimer_results(self):
        from .dimer_dialog import DimerDialog
        doc = self.doc
        return self._show_analysis_window(DimerDialog(doc, lambda i: self._jump_to_result_frame(doc,i), self))

    def show_stm(self):
        from .result_availability import can_simulate_stm
        if self.doc is None or not can_simulate_stm(self.doc):
            return
        from .stm_dialog import STMDialog
        dialog = STMDialog(self.doc, self)
        return self._show_analysis_window(dialog)

    def show_xrd(self):
        from .core import valid_lattice
        if self.frame is None or not all(self.frame.pbc) or not valid_lattice(self.frame):
            return
        from .xrd_dialog import XrdDialog
        dialog = XrdDialog(self.frame.clone(), source_path=self.doc.path, parent=self)
        return self._show_analysis_window(dialog)
