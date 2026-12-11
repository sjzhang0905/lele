"""Import a table of extrema into the file chosen in the Files tree."""
from dataclasses import replace
from pathlib import Path
from .esp_units import UnitControls

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout)

from .color_controls import color_value, set_color_swatch
from .dialog_policy import QColorDialog, QDialog, QFileDialog
from .esp_extrema import read_extrema_file
from .operations import run_data_task
from .output_text import LoadCancelled


class EspExtremaDialog(QDialog):
    independent_files = True

    def __init__(self, document, display_name, text_color, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Add ESP extrema')
        self.resize(495, 255)
        self.rows = self.info = None
        self.directory = str(document.path.parent)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)
        form.addRow('Target', QLabel(display_name))
        row = QHBoxLayout()
        self.path = QLineEdit()
        self.path.setReadOnly(True)
        self.path.setPlaceholderText('XYZ value table or extrema PDB')
        browse = QPushButton('Browse…')
        browse.clicked.connect(self.browse)
        row.addWidget(self.path, 1)
        row.addWidget(browse)
        form.addRow('Extrema file', row)
        self.unit = QComboBox()
        self.unit.addItem('Angstrom (Å)', 'Å')
        self.unit.addItem('Bohr', 'Bohr')
        form.addRow('Coordinate unit', self.unit)
        self.value_units = UnitControls(form)
        self.height = QDoubleSpinBox()
        self.height.setDecimals(3)
        self.height.setRange(.001, 1000.)
        self.height.setSingleStep(.05)
        self.height.setValue(.35)
        self.height.setSuffix(' Å')
        form.addRow('Text size', self.height)
        self.color = QPushButton()
        set_color_swatch(self.color, text_color, 'Extremum text color')
        self.color.clicked.connect(self.choose_color)
        form.addRow('Text color', self.color)
        self.note = QLabel('Choose an XYZ value table or a PDB with ESP values in the B-factor field.')
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.add_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.add_button.setText('Add extrema')
        self.add_button.setEnabled(False)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_color(self):
        color = QColorDialog.getColor(QColor(color_value(self.color)), self, 'Extremum text color')
        if color.isValid():
            set_color_swatch(self.color, color.name(), 'Extremum text color')

    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Choose ESP extrema', self.directory,
                                              'Extrema (*.pdb *.PDB *.dat *.txt *.csv);;All files (*)')
        if path:
            self.load_file(path)

    def load_file(self, path):
        self.path.setText(str(path))
        self.directory = str(Path(path).parent)
        self.rows = self.info = None
        pdb = Path(path).suffix.lower() == '.pdb'
        self.unit.setEnabled(not pdb)
        if pdb:
            self.unit.setCurrentIndex(0)
        self.add_button.setEnabled(False)
        try:
            self.rows, self.info = run_data_task(self, 'Reading ESP extrema', lambda: read_extrema_file(path),
                                                 cancellable=True)
        except LoadCancelled:
            self.note.setText('Import cancelled.')
            return
        except (ValueError, OSError) as exc:
            self.note.setText(str(exc))
            return
        self.value_units.set_source(self.info.value_unit, declared=True)
        values = self.rows[:, 3]
        n = self.info.decimals
        units = self.info.value_unit or 'in the original units'
        note = f'{len(values)} points · values from {values.min():.{n}f} to {values.max():.{n}f} {units}.'
        if pdb:
            note += ' PDB coordinates in Å. Values from the B-factor column.'
            if any(self.info.kinds):
                note += f' {self.info.kinds.count("maximum")} maxima, {self.info.kinds.count("minimum")} minima.'
        self.note.setText(note)
        self.add_button.setEnabled(True)

    def accept(self):
        if self.info is not None:
            source = self.info.value_unit
            if self.value_units.source.isEnabled():
                source = self.value_units.source.currentData() or source
            self.info = replace(self.info, value_unit=source, display_unit=self.value_units.display.currentData())
        super().accept()


def choose_extrema_units(parent, values):
    from .esp_units import recognized
    dialog = QDialog(parent)
    dialog.setWindowTitle('ESP extrema units')
    form = QFormLayout(dialog)
    known = [recognized(item.value_unit) for item in values]
    display = {item.display_unit for item in values}
    controls = UnitControls(form, display=next(iter(display)) if len(display) == 1 else '',
                            file_units=all(known))
    if all(known):
        if len(set(known)) == 1:
            controls.set_source(known[0], declared=True)
        controls.source.setEnabled(False)
    else:
        controls.source.setToolTip('The selected source unit applies only to points with unknown units.')
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    try:
        if dialog.exec() == QDialog.DialogCode.Accepted:
            return controls.source.currentData(), controls.display.currentData()
    finally:
        dialog.deleteLater()
