"""ESP display units for the potential energy of a positive elementary charge."""
UNITS = ('eV', 'a.u.', 'kcal/mol', 'kJ/mol')


def recognized(unit):
    key = str(unit or '').strip().casefold().rstrip('.')
    aliases = {'v': 'eV', 'ev/e': 'eV', 'hartree/e': 'a.u.', 'hartree': 'a.u.',
               'ha': 'a.u.', 'au': 'a.u.', 'a.u': 'a.u.'}
    return aliases.get(key) or next((u for u in UNITS if u.casefold() == key), '')


def factor(source, destination):
    from ase.units import Hartree, kcal, kJ, mol
    factors = {'eV': 1., 'a.u.': Hartree, 'kcal/mol': kcal / mol, 'kJ/mol': kJ / mol}
    if not recognized(source) or destination not in UNITS:
        raise ValueError('Choose the original ESP value unit before converting.')
    return factors[recognized(source)] / factors[destination]


class UnitControls:
    """Choose an original unit for undeclared data and a separate display unit."""
    def __init__(self, form, source='', display='', *, file_units=False):
        from PySide6.QtWidgets import QComboBox
        self.source = QComboBox()
        self.source.setAccessibleName('ESP source unit')
        self.source.addItem('As supplied', '')
        self.display = QComboBox()
        self.display.setAccessibleName('ESP display unit')
        self.display.addItem('Source units', '')
        for unit in UNITS:
            self.source.addItem(unit, unit)
            self.display.addItem(unit, unit)
        form.addRow('ESP source unit', self.source)
        form.addRow('ESP display unit', self.display)
        self.file_units = file_units
        self.source.currentIndexChanged.connect(self._sync)
        self.set_source(source)
        self.display.setCurrentIndex(max(0, self.display.findData(display)))

    def set_source(self, source, *, declared=False):
        self.source.setCurrentIndex(max(0, self.source.findData(recognized(source))))
        self.source.setEnabled(not declared or not recognized(source))
        self._sync()

    def _sync(self):
        available = self.file_units or bool(self.source.currentData())
        if not available:
            self.display.setCurrentIndex(0)
        self.display.setEnabled(available)
        self.display.setToolTip('For an unlabelled ESP file, first select the unit of its values.')
