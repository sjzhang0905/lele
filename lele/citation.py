"""Project citation shared by the welcome page and Help menu."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel, QVBoxLayout

from . import APP_CITATION, APP_DOI_URL
from .dialog_policy import QDialog, show_dialog


class CitationLabel(QLabel):
    """Keep the DOI on one line when the reference needs to wrap."""

    def __init__(self):
        super().__init__()
        self.setObjectName('citation')
        self.setAccessibleName('Please Cite: ' + APP_CITATION)
        self.setWordWrap(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.setOpenExternalLinks(True)
        self._set_reference(' ')

    def _set_reference(self, separator):
        reference = APP_CITATION.removesuffix(' ' + APP_DOI_URL)
        self.setText(f'<b>Please Cite:</b> {reference}{separator}'
                     f'<a href="{APP_DOI_URL}" style="color: #475F7A;">{APP_DOI_URL}</a>')

    def resizeEvent(self, event):
        bold = QFont(self.font())
        bold.setBold(True)
        width = (QFontMetrics(bold).horizontalAdvance('Please Cite:') +
                 self.fontMetrics().horizontalAdvance(' ' + APP_CITATION))
        wrap = self.contentsRect().width() < width + 2
        if wrap != ('<br>' in self.text()):
            self._set_reference('<br>' if wrap else ' ')
        # A resizable Help dialog must not clip the last line when narrowed.
        if isinstance(self.parentWidget(), QDialog) and event.oldSize().width() != self.width():
            self.setMinimumHeight(0)
            self.setMinimumHeight(self.heightForWidth(self.width()))
        super().resizeEvent(event)


def show_citation(window):
    existing = getattr(window, '_citation_window', None)
    if existing is not None:
        return show_dialog(existing)
    dialog = QDialog(window)
    dialog.setWindowTitle('Cite LELE')
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 18, 20, 16)
    layout.setSpacing(18)
    layout.addWidget(CitationLabel())
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    copy = buttons.addButton('Copy citation', QDialogButtonBox.ButtonRole.ActionRole)
    copy.clicked.connect(lambda: QApplication.clipboard().setText(APP_CITATION))
    buttons.rejected.connect(dialog.close)
    layout.addWidget(buttons)
    dialog.resize(650, layout.totalHeightForWidth(650))
    window._citation_window = dialog
    dialog.finished.connect(lambda _: setattr(window, '_citation_window', None))
    return show_dialog(dialog)
