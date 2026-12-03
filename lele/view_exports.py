"""Image, animation and structure export workflows. Imported only on demand."""
from pathlib import Path
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication
from .dialog_policy import QFileDialog, QInputDialog, QDialog, QMessageBox
from .operations import run_data_task, ui_checkpoint, ui_operation
from .progress_dialog import LeleProgressDialog


def save_png(w,suffix=None):
    if w.frame is None or w._png_exporting:
        return
    w._png_exporting = True
    source_document, source_frame = w.doc, w.frame
    source_index, source_vibration = w.frame_index, w._active_vibration
    timers = [timer for timer in (w.playback, w.vibration_timer) if timer.isActive()]
    for timer in timers:
        timer.stop()
    try:
        path, _ = QFileDialog.getSaveFileName(w, 'Save rendering', w._save_path(suffix if isinstance(suffix,str) else '_view.png'), 'PNG image (*.png)')
        if not path:
            return
        from .png_dialog import PngExportDialog
        from .png_export import export_png
        window = w.vtk.GetRenderWindow()
        dialog = PngExportDialog(w, view_size=window.GetSize())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        settings = dialog.settings()
        with ui_operation(w, 'Saving high-resolution PNG'):
            path = export_png(path, window, settings, mesh_items=w.renderer._keepalive, progress=ui_checkpoint)
        w.statusBar().showMessage(f'Saved image: {path} · {settings.width} × {settings.height} px', 5000)
    except Exception as ex:
        QMessageBox.warning(w, 'Export failed', str(ex))
    finally:
        w._png_exporting = False
        if (not w._closing and w.doc is source_document and w.frame is source_frame
                and w.frame_index == source_index and w._active_vibration == source_vibration):
            for timer in timers:
                timer.start()


def save_gif(w):
    if w.frame is None or w._gif_exporting:
        return
    from .gif_dialog import GifExportDialog
    mode = None
    if w._active_vibration is not None:
        _, analysis_index, mode_index = w._active_vibration
        candidate = w.doc.vibrations[analysis_index].modes[mode_index]
        mode = candidate if candidate.can_animate else None
    dialog = GifExportDialog(w, total_frames=len(w._navigation_indices()),
        mode_label=f'Mode {mode.number} · {mode.frequency_cm1:.4f} cm⁻¹' if mode is not None else '',
        view_size=w.vtk.GetRenderWindow().GetSize(), trajectory_fps=w.fps_spin.value(),
        amplitude=w.vibration_controls.amplitude.value(),
        cycle_seconds=1. / w.vibration_controls.speed.value())
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return
    settings = dialog.settings()
    suffix = f'_mode_{mode.number:03d}' if settings.source == 'vibration' else '_trajectory'
    path, _ = QFileDialog.getSaveFileName(w, 'Save animation GIF',
        w._save_path(suffix + '.gif'), 'GIF animation (*.gif)')
    if not path:
        return
    if not path.lower().endswith('.gif'):
        path += '.gif'
    w._save_gif_file(path, settings)


def _save_gif_file(w, path, settings):
    from copy import deepcopy
    from .animation_export import export_animation_gif, ExportCancelled
    if w._gif_exporting:
        return False
    export_document=w.doc
    if settings.source=='trajectory':
        from .core import Document
        sequence=w._navigation_indices()
        if sequence!=list(range(len(w.doc.frames))):
            export_document=Document(w.doc.path,w.doc.format_name,[w.doc.frames[i] for i in sequence],w.doc.volume,volumes=w.doc.volumes)
    reference = mode = None
    if settings.source == 'vibration':
        if w._active_vibration is None:
            return False
        _, analysis, index = w._active_vibration
        reference = w.frame.clone()
        mode = deepcopy(w.doc.vibrations[analysis].modes[index])
        count = settings.vibration_frame_count()
    else:
        count = len(settings.trajectory_indices(len(export_document.frames)))
    was_playing, was_vibrating = w.playback.isActive(), w.vibration_timer.isActive()
    vibration = w._active_vibration
    w.playback.stop()
    w.vibration_timer.stop()
    w.play_btn.setText('Play')
    w.vibration_controls.play_button.setText('Play')
    w._gif_close_requested = False
    progress = LeleProgressDialog('Preparing GIF…', 'Cancel', 0, count, w)
    progress.setWindowTitle('Export animation GIF')
    progress.setWindowModality(Qt.WindowModality.ApplicationModal)
    progress.setMinimumDuration(0)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    w._gif_progress = progress
    w._gif_exporting = True
    w._update_gif_action()
    progress.show()
    error = None
    completed = False

    def cancelled():
        QApplication.processEvents()
        return progress.wasCanceled() or w._gif_close_requested

    def update(value, total):
        progress.setLabelText(f'Rendering frame {value} / {total}…')
        progress.setValue(value)

    try:
        export_animation_gif(path, export_document, settings, w.render_options,
            camera=w.scene.GetActiveCamera(), selected=w.selection,
            source_size=w.vtk.GetRenderWindow().GetSize(), reference=reference,
            mode=mode, progress=update, cancelled=cancelled,
            alignment=w._trajectory_alignments.get(id(w.doc)) if w._alignment_enabled() else None,
            mode_arrows=w.vibration_controls.arrows_check.isChecked(),
            mode_arrow_length=w.vibration_controls.arrow_length.value(),
            mode_arrow_indices=tuple(w.selection) if w.vibration_controls.selected_arrows_check.isChecked() else None)
        completed = True
    except ExportCancelled:
        w.statusBar().showMessage('GIF export cancelled.', 5000)
    except Exception as ex:
        error = str(ex)
    finally:
        progress.close()
        progress.deleteLater()
        w._gif_progress = None
        w._gif_exporting = False
        w._update_gif_action()
        if not w._gif_close_requested and not getattr(w, '_closing', False):
            if was_playing:
                w.playback.start(1000 // w.fps_spin.value())
                w.play_btn.setText('Pause')
            if was_vibrating and w._active_vibration == vibration:
                w._vibration_clock.start()
                w.vibration_timer.start()
                w.vibration_controls.play_button.setText('Pause')
        if w._gif_close_requested:
            QTimer.singleShot(0, w.close)
    if completed:
        w.statusBar().showMessage(f'Saved GIF: {path} • {count} frames', 10000)
    elif error is not None:
        QMessageBox.warning(w, 'GIF export failed', error)
    return completed


def export_dialog(w):
    if w.frame is None:
        return
    if not w.frame.symbols:
        w.statusBar().showMessage('No atoms to export. Use Ctrl+Z to restore the deleted atoms.', 5000)
        return
    targets = ['XYZ (.xyz)', 'Gaussian GJF (.gjf)', 'CIF (.cif)',
               'POSCAR Direct (POSCAR)', 'POSCAR Cartesian (POSCAR)']
    choice, ok = QInputDialog.getItem(w, 'Structure export', 'Output format:', targets, 0, False)
    if not ok:
        return
    target = ['xyz', 'gjf', 'cif', 'poscar-direct', 'poscar-cartesian'][targets.index(choice)]
    from .site_occupancy import is_disordered
    occupancy_policy='error'
    if target!='cif' and is_disordered(w.frame):
        from .structure_edit_dialogs import confirm_maximum_occupancy_export
        if not confirm_maximum_occupancy_export(w):return
        occupancy_policy='maximum'
    extension = {'xyz': '.xyz', 'gjf': '.gjf', 'cif': '.cif'}.get(target, '')
    from .export_paths import structure_export_path
    name = str(structure_export_path(w._save_path('_edited' + extension), target))
    path, _ = QFileDialog.getSaveFileName(w, 'Export selected frame', name)
    if not path:
        return
    normalized = str(structure_export_path(path, target))
    if normalized != path and Path(normalized).exists():
        answer = QMessageBox.question(w, 'Replace file?',
            f'{Path(normalized).name} already exists. Replace it?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
    path = normalized
    export_options = {'occupancy_policy': occupancy_policy}
    if target in ('poscar-direct', 'poscar-cartesian'):
        from .structure_edit_dialogs import choose_poscar_grouping
        merge = choose_poscar_grouping(w)
        if merge is None:
            return
        if merge == 'input':
            export_options['grouping'] = merge
        else:
            export_options['merge_same_elements'] = merge
    try:
        from .formats import export_frame
        frame=w.frame
        notices = run_data_task(w,'Exporting structure',lambda:export_frame(frame,path,target,**export_options))
        w.statusBar().showMessage('Exported ' + path + (' | ' + '; '.join(notices) if notices else ''), 10000)
    except Exception as ex:
        QMessageBox.warning(w, 'Export failed', str(ex))
