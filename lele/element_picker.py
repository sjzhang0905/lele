"""A compact periodic table for placing atoms on the canvas."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QDialogButtonBox, QGridLayout, QLabel, QToolButton
from .dialog_policy import QDialog

PERIODS = (
    'H . . . . . . . . . . . . . . . . He',
    'Li Be . . . . . . . . . . B C N O F Ne',
    'Na Mg . . . . . . . . . . Al Si P S Cl Ar',
    'K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr',
    'Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe',
    'Cs Ba La Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn',
    'Fr Ra Ac Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og',
    '. . . Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu',
    '. . . Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr')

class ElementPicker(QDialog):
    elementChosen = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Add atom — choose an element')
        self.symbol = None
        self.buttons = {}
        self.group = QButtonGroup(self)
        layout = QGridLayout(self)
        layout.setSpacing(2)
        layout.addWidget(QLabel('Choose an element, then click the canvas to place atoms.'), 0, 0, 1, 18)
        for row, period in enumerate(PERIODS, 1):
            for col, symbol in enumerate(period.split()):
                if symbol == '.':
                    continue
                button = QToolButton(self)
                button.setText(symbol)
                button.setCheckable(True)
                button.setMinimumWidth(max(26, button.fontMetrics().horizontalAdvance('Mg') + 6))
                self.group.addButton(button)
                self.buttons[symbol] = button
                layout.addWidget(button, row, col)
        self.group.buttonClicked.connect(lambda button: self.choose(button.text()))
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, self)
        close.rejected.connect(self.close)
        layout.addWidget(close, len(PERIODS) + 1, 0, 1, 18)

    def set_symbol(self, symbol):
        if self.symbol == symbol:
            return
        self.symbol = symbol
        if symbol is None:
            self.group.setExclusive(False)
            checked = self.group.checkedButton()
            if checked is not None:
                checked.setChecked(False)
            self.group.setExclusive(True)
        else:
            self.buttons[symbol].setChecked(True)

    def choose(self, symbol):
        self.set_symbol(symbol)
        self.elementChosen.emit(symbol)
