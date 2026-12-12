"""Window mnemonics. Qt owns registration, visibility, focus and dispatch."""
from PySide6.QtWidgets import QProxyStyle, QStyle, QTabWidget


ADD_ATOM_KEY = 'Ctrl+Shift+A'
MENU_LABELS = ('&File', '&Edit', '&Analysis', '&Help')

# One Alt namespace across all visible tab bars and the four menus.
# Leave Alt+S unused for external screen capture.
TAB_KEYS = {
    'Data': 'D', 'Atoms': 'O', 'Style': 'Y', 'Field': 'I', 'Geometry': 'G',
    'Axes / Color Bar': 'X', 'Labels': 'L', 'Boundary': 'B', 'Scene': 'N', 'View': 'V',
    'Appearance': 'P',
    'Coordinates': 'C', 'Results': 'R',
    'Selected': 'T', 'Fragments': 'M', 'Query': 'Q',
}


def marked_tab(title):
    # The Coordinates tab also carries a "(reference)" suffix in vibration mode.
    key = TAB_KEYS.get(title.removesuffix(' (reference)'))
    if key is None:
        return title
    i = title.upper().index(key)
    return title[:i] + '&' + title[i:]


class _VisibleMnemonics(QProxyStyle):
    """Keep mnemonic underlines visible even before Alt is pressed on Windows."""
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_UnderlineShortcut:
            return 1
        return super().styleHint(hint, option, widget, returnData)


def underline_shortcuts(bar):
    # Limit style overrides to five strips, never the native canvas or editors.
    style = _VisibleMnemonics()
    style.setParent(bar)
    bar.setStyle(style)


class WorkspaceTabs(QTabWidget):
    """Keep logical tab names independent of the native bar's mnemonic markup."""
    def __init__(self, parent=None):
        super().__init__(parent)
        underline_shortcuts(self.tabBar())

    def tabInserted(self, index):
        super().tabInserted(index)
        title = super().tabText(index)
        if title in TAB_KEYS:
            self.setTabText(index, title)

    def setTabText(self, index, title):
        super().setTabText(index, marked_tab(title))

    def tabText(self, index):
        return super().tabText(index).replace('&', '')

    def setTabToolTip(self, index, tip):
        name = self.tabText(index).removesuffix(' (reference)')
        if name in TAB_KEYS:
            tip = f'{tip}  (Alt+{TAB_KEYS[name]})' if tip else f'Alt+{TAB_KEYS[name]}'
        super().setTabToolTip(index, tip)
