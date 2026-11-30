"""A compact periodic table for placing atoms on the canvas."""
from PySide6.QtWidgets import QGridLayout, QToolButton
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
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle('Add atom — choose an element')
        self.symbol = None
        layout=QGridLayout(self);layout.setSpacing(2)
        for row,period in enumerate(PERIODS):
            for col,symbol in enumerate(period.split()):
                if symbol=='.':continue
                button=QToolButton();button.setText(symbol)
                button.setMinimumWidth(max(26,button.fontMetrics().horizontalAdvance('Mg')+6))
                button.clicked.connect(lambda checked=False,s=symbol:self.choose(s))
                layout.addWidget(button,row,col)

    def choose(self,symbol):
        self.symbol=symbol
        self.accept()
