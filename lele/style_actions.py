"""Display controls and preset storage. A style change keeps document identity."""
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, QStandardPaths
from PySide6.QtGui import QColor

from .color_controls import set_color_swatch
from .dialog_policy import QColorDialog, QInputDialog, QMessageBox
from .operations import ui_checkpoint, ui_operation
from .settings import read_style_presets, update_style_preset
from .style_presets import BUILTIN_PRESETS, CUSTOM_KEY, STYLE_KEYS, apply_preset, snapshot


class StyleActions:
    def _set_standard_label_font(self, text):
        self.render_options.label_font_file = ''
        self._set_option('label_font', text)

    def pick_label_colour(self):
        picked = QColorDialog.getColor(QColor(self.render_options.label_color),
                                       self, 'Atom label text color')
        if picked.isValid():
            self._set_option('label_color', picked.name())

    @staticmethod
    def _style_storage_path():
        base = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation)
        return Path(base) / 'style_presets.json'

    def _read_user_style_presets(self):
        return read_style_presets(self._style_storage_path())

    def _sync_style_widgets(self):
        opts = self.render_options
        controls = [self.style_combo, self.atom_slider, self.bond_slider,
                    self.atom_palette_combo, self.bond_palette_combo,
                    self.finish_combo, self.highlight_slider, self.highlight_brightness_slider,
                    self.bond_check, self.sf_radii_combo]
        blockers = [QSignalBlocker(widget) for widget in controls]
        try:
            self.style_combo.setCurrentText(opts.style)
            self.atom_slider.setCenter(100 if opts.style == 'Space filling' else 45)
            self.atom_slider.setValue(round((opts.space_filling_scale if opts.style == 'Space filling' else opts.atom_scale) * 100))
            self.sf_radii_combo.setCurrentText(opts.space_filling_radii)
            self.sf_radii_combo.setEnabled(opts.style == 'Space filling')
            self.bond_slider.setValue(opts.bond_scale * 100)
            self.atom_palette_combo.setCurrentText(opts.atom_palette)
            self.bond_palette_combo.setCurrentText(opts.bond_palette)
            self.finish_combo.setCurrentText(opts.surface_finish)
            self.highlight_slider.setValue(round(opts.highlight_size))
            self.highlight_brightness_slider.setValue(round(opts.highlight_brightness))
            self.bond_check.setChecked(opts.bonds)
        finally:
            del blockers
        self._sync_color_controls()

    def _sync_color_controls(self, *_):
        opts = self.render_options
        if hasattr(self, 'bg_btn'):
            set_color_swatch(self.bg_btn, opts.background, 'Background color')
        if hasattr(self, 'label_color_btn'):
            set_color_swatch(self.label_color_btn, opts.label_color, 'Label text color')
        if hasattr(self, 'element_color_btn'):
            from .style_presets import element_palette_color
            symbol = self.element_combo.currentText()
            set_color_swatch(self.element_color_btn,
                             element_palette_color(opts, symbol) if symbol else None,
                             (symbol + ' color') if symbol else 'Element color')
            self.element_color_btn.setEnabled(bool(symbol))

    def _choose_style_preset(self, _index):
        key = self.preset_combo.currentData()
        if key == CUSTOM_KEY:
            values = self._custom_style_state
        elif key in BUILTIN_PRESETS:
            values = BUILTIN_PRESETS[key]
        else:
            values = self._user_style_presets.get(key)
        if values is None:
            return
        apply_preset(self.render_options, values)
        self._sync_style_widgets()
        if self.frame is not None:
            self.refresh_scene()

    def _save_style_preset(self):
        name, ok = QInputDialog.getText(self, 'Save display preset', 'Preset name:')
        name = name.strip()
        if not ok or not name:
            return
        if name == CUSTOM_KEY or name in BUILTIN_PRESETS:
            QMessageBox.warning(self, 'Reserved name', 'Please choose a different preset name.')
            return
        if name in self._user_style_presets:
            result = QMessageBox.question(self, 'Overwrite preset',
                                          f'Replace saved preset "{name}"?')
            if result != QMessageBox.StandardButton.Yes:
                return
        values = snapshot(self.render_options)
        try:
            update_style_preset(self._style_storage_path(), name, values)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Save failed', str(exc))
            return
        self._user_style_presets[name] = values
        self.delete_style_button.setEnabled(True)
        index = self.preset_combo.findData(name)
        if index < 0:
            self.preset_combo.addItem(f'My style: {name}', name)
            index = self.preset_combo.findData(name)
        self.preset_combo.setCurrentIndex(index)
        self.statusBar().showMessage(f'Saved display preset: {name}', 3500)

    def _delete_style_preset(self):
        names = list(self._user_style_presets)
        if not names:
            return
        active = self.preset_combo.currentData()
        name, ok = QInputDialog.getItem(self, 'Delete saved preset', 'Choose a preset to delete:',
                                        names, names.index(active) if active in names else 0, False)
        if not ok or name not in self._user_style_presets:
            return
        try:
            update_style_preset(self._style_storage_path(), name, None)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, 'Delete failed', str(exc))
            return
        del self._user_style_presets[name]
        for view in self._document_views.values():
            if view.preset == name:
                view.preset = CUSTOM_KEY
                view.custom_style = snapshot(view.options)
        with QSignalBlocker(self.preset_combo):
            if self.preset_combo.currentData() == name:
                self._custom_style_state = snapshot(self.render_options)
                self.preset_combo.setCurrentIndex(self.preset_combo.findData(CUSTOM_KEY))
            self.preset_combo.removeItem(self.preset_combo.findData(name))
        self.delete_style_button.setEnabled(bool(self._user_style_presets))
        self.statusBar().showMessage(f'Deleted display preset: {name}', 3500)

    def _set_option(self, option, value):
        if option in ('bond_cutoff', 'bond_model'):
            self._change_bond_search(option, value)
            return
        setattr(self.render_options, option, value)
        if option == 'style':
            self._sync_style_widgets()
        if option in STYLE_KEYS:
            self._custom_style_state = snapshot(self.render_options)
            with QSignalBlocker(self.preset_combo):
                self.preset_combo.setCurrentIndex(self.preset_combo.findData(CUSTOM_KEY))
        if option in ('background', 'label_color', 'element_colors', 'atom_palette'):
            self._sync_color_controls()
        if option in ('highlight_size', 'highlight_brightness', 'surface_finish'):
            if self.renderer is not None and self.frame is not None:
                self.renderer.refresh_surface_finish()
                self.vtk.GetRenderWindow().Render()
            return
        if self.frame is not None:
            self.refresh_scene()

    def _change_bond_search(self, option, value):
        from .document_display import change_bond_search
        frames = [frame for _, frame in self._rule_targets(self.doc, self.current_doc)] if self.doc else []
        def report(index, total):
            ui_checkpoint('Rebuilding automatic bonds', value=index, total=total)
        with ui_operation(self, 'Rebuilding automatic bonds'):
            changed = change_bond_search(self.render_options, option, value, frames, report)
        cutoff = self.render_options.bond_cutoff
        with QSignalBlocker(self.cutoff_slider):
            from .document_display import chemcraft_cutoff
            self.cutoff_slider.setCenter(118 if self.render_options.bond_model == 'Covalent radii' else round(100*chemcraft_cutoff(self.frame)))
            self.cutoff_slider.setValue(round(cutoff * 100))
        with QSignalBlocker(self.cutoff_spin):
            self.cutoff_spin.setValue(cutoff)
        if changed and self.doc is not None:
            note = 'Automatic bonds rebuilt for the new cutoff; manual bonds retained.'
            if self.render_options.element_pair_rules:
                note += ' Explicit element-pair rules keep their own distance ranges.'
            self.statusBar().showMessage(note, 6500)
        if self.renderer is not None:
            self.renderer.periodic_preview = self.renderer.fixed_bonds = None
        if self.frame is not None:
            self.refresh_scene()

    def pick_element_colour(self):
        symbol = self.element_combo.currentText()
        if not symbol:
            return
        colors = self.render_options.element_colors
        from .style_presets import element_palette_color
        picked = QColorDialog.getColor(QColor(element_palette_color(self.render_options,symbol)),
                                       self, f'{symbol} color')
        if picked.isValid():
            self._set_option('element_colors', {**colors, symbol: picked.name()})

    def pick_background(self):
        current = QColor(self.render_options.background)
        picked = QColorDialog.getColor(current, self, 'Background color')
        if picked.isValid():
            self._set_option('background', picked.name())

    def _set_light_enabled(self, index, enabled):
        values = list(self.render_options.light_enabled)
        values[index] = bool(enabled)
        self.render_options.light_enabled = tuple(values)
        if self.renderer is not None:
            self.renderer.apply_lighting()
            self.vtk.GetRenderWindow().Render()
