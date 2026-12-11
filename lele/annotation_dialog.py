"""Content and appearance of a world-space text annotation."""
from copy import deepcopy
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout, QFormLayout, QPlainTextEdit, QDoubleSpinBox, QPushButton, QCheckBox, QDialogButtonBox, QLabel
from .dialog_policy import QDialog, QFileDialog, QColorDialog
from PySide6.QtGui import QColor


class AnnotationDialog(QDialog):
    def __init__(self, annotation, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Canvas text')
        self.resize(430, 310)
        self.annotation = deepcopy(annotation)
        from .annotations import EspExtremum
        extremum = isinstance(annotation, EspExtremum)
        if extremum:
            self.setWindowTitle('ESP extremum label')
        root = QVBoxLayout(self)
        form = QFormLayout();root.addLayout(form)
        self.content = QPlainTextEdit(annotation.text)
        self.content.setMaximumHeight(110)
        self.content.setReadOnly(extremum)
        form.addRow('Extremum value' if extremum else 'Text', self.content)
        if extremum:
            from .esp_units import UnitControls
            self.value_units = UnitControls(form, annotation.value_unit, annotation.display_unit)
            self.value_units.set_source(annotation.value_unit, declared=True)
            self.value_units.source.currentIndexChanged.connect(self._preview_value)
            self.value_units.display.currentIndexChanged.connect(self._preview_value)
        self.height = QDoubleSpinBox();self.height.setRange(.001, 1000.)
        self.height.setDecimals(3);self.height.setSingleStep(.05)
        self.height.setSuffix(' Å');self.height.setValue(annotation.height)
        form.addRow('Character size', self.height)
        self.color = QPushButton(annotation.color);self.color.clicked.connect(self._color)
        form.addRow('Color', self.color)
        self.bold = QCheckBox('Bold');self.bold.setChecked(annotation.bold);form.addRow('', self.bold)
        self.font = QPushButton('Choose font file…');self.font.clicked.connect(self._font)
        self.font.setToolTip(annotation.font_file or 'Optional TTF/OTF font, for example a CJK font.')
        form.addRow('Font', self.font)
        self.offsets = []
        if extremum:
            if annotation.kind:
                form.addRow('Surface extremum', QLabel(annotation.kind.capitalize()))
            form.addRow('Point (Å)', QLabel('   '.join(f'{x:.6g}' for x in annotation.point)))
            row = QHBoxLayout()
            for axis, position, point in zip('XYZ', annotation.position, annotation.point):
                edit = QDoubleSpinBox()
                edit.setDecimals(6)
                edit.setRange(-1e12, 1e12)
                edit.setSingleStep(.1)
                edit.setValue(position - point)
                edit.setAccessibleName(f'Label {axis} offset')
                row.addWidget(QLabel(axis))
                row.addWidget(edit)
                self.offsets.append((edit, edit.value()))
            form.addRow('Label offset (Å)', row)
        hint = ('The value faces the camera. Alt + middle drag moves the label.'
                if extremum else 'Click text to select it. Alt + middle drag moves it.\n'
                                 'Alt + left drag rotates it; Alt + right drag rolls it.')
        root.addWidget(QLabel(hint))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        root.addWidget(buttons);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject)
        self.ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.content.textChanged.connect(self._validate);self._validate()

    def _validate(self):
        self.ok.setEnabled(bool(self.content.toPlainText().strip()) and len(self.content.toPlainText()) <= 10000)

    def _color(self):
        color = QColorDialog.getColor(QColor(self.annotation.color), self, 'Text color')
        if color.isValid():
            self.annotation.color = color.name();self.color.setText(color.name())

    def _font(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Text font', self.annotation.font_file, 'Font files (*.ttf *.otf)')
        if filename:
            self.annotation.font_file = filename;self.font.setToolTip(filename)

    def _preview_value(self):
        self.content.setPlainText(self.result_annotation().text)

    def result_annotation(self):
        result = deepcopy(self.annotation)
        result.text = self.content.toPlainText();result.height = self.height.value();result.bold = self.bold.isChecked()
        if hasattr(self, 'value_units'):
            if self.value_units.source.isEnabled():
                result.value_unit = self.value_units.source.currentData() or result.value_unit
            result.display_unit = self.value_units.display.currentData()
        for i, (edit, original) in enumerate(self.offsets):
            if edit.value() != original:
                result.position[i] = result.point[i] + edit.value()
        result.__post_init__()
        return result
