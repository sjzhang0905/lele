"""Project DOI, layout, link targets and the modeless citation window."""
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QUrl, Slot
from PySide6.QtGui import QDesktopServices, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from lele import (APP_CITATION, APP_CONTACT_EMAIL, APP_CONTACT_EMAIL_SECONDARY,
                  APP_DOI_URL, APP_MANUAL_URL, APP_REPOSITORY_URL, __version__)
from lele.app import LELEWindow
from lele.citation import CitationLabel
from lele.welcome import WelcomePage
from test_periodic_fragment_ui_v171 import gui


REFERENCE = ('Zhang, S. (2026). LELE (Local Environment and Lattice Explorer) '
             '[Computer software]. Zenodo. https://doi.org/10.5281/zenodo.25386997')


def visible_text(label):
    document = QTextDocument()
    document.setHtml(label.text())
    return ' '.join(document.toPlainText().split())


def test_project_reference_and_badges_use_the_same_doi():
    root = Path(__file__).resolve().parents[1]
    doi = '10.5281/zenodo.25386997'
    assert APP_DOI_URL == 'https://doi.org/' + doi and APP_CITATION == REFERENCE
    for filename in ('README.md', 'README_CN.md'):
        text = (root / filename).read_text(encoding='utf-8')
        assert text.count(f'(https://zenodo.org/badge/DOI/{doi}.svg)]({APP_DOI_URL})') == 1
    cff = (root / 'CITATION.cff').read_text(encoding='utf-8')
    assert f'doi: "{doi}"' in cff and APP_REPOSITORY_URL in cff


def test_welcome_reflows_and_footer_stays_pinned():
    app = QApplication.instance() or QApplication([])
    page = WelcomePage()
    try:
        paints = []
        page.firstPainted.connect(lambda: paints.append(True))
        page.resize(1190, 800)
        page.show()
        for width in (1190, 735, 540, 420, 320, 960, 1250):
            page.resize(width, 530)
            for _ in range(3):
                app.processEvents()
            title, version = page.title_label.geometry(), page.version_label.geometry()
            assert page.version_label.text() == f'Version {__version__}'
            assert title.right() < version.left()
            assert abs(title.bottom() - version.bottom()) <= 1
            title_base = title.bottom() - page.title_label.fontMetrics().descent()
            version_base = version.bottom() - page.version_label.contentsMargins().bottom() - page.version_label.fontMetrics().descent()
            assert abs(title_base - version_base) <= 1
            assert abs(title.left() + version.right() + 1 - page.body.width()) <= 1
            assert page.horizontalScrollBar().maximum() == 0
            label = page.citation_label
            assert visible_text(label) == 'Please Cite: ' + REFERENCE
            assert label.height() >= label.heightForWidth(label.width())
            assert label.geometry().top() > page.full_name_label.geometry().bottom()
            assert label.geometry().bottom() < page.parrot_walk.y()
            links = [QRect(l.mapTo(page, QPoint()), l.size()) for l in page.footer_links]
            assert len(links) == 4
            assert not any(a.intersects(b) for a, b in combinations(links, 2))
            assert all(r.top() > page.viewport().geometry().bottom() and page.rect().contains(r)
                       and not r.intersects(page.music.geometry()) for r in links)
            if width >= 960:
                assert len({r.center().y() for r in links}) == 1
                gaps = [b.left() - a.right() - 1 for a, b in zip(links, links[1:])]
                assert min(gaps) > 0 and max(gaps) - min(gaps) <= 1
                assert abs(links[0].left() + links[-1].right() + 1 - page.width()) <= 1
            bar = page.verticalScrollBar()
            bar.setValue(bar.maximum())
            app.processEvents()
            assert links == [QRect(l.mapTo(page, QPoint()), l.size()) for l in page.footer_links]
            bar.setValue(0)
        assert paints == [True]
        page.resize(735, 510)
        page.music._play_error(None, 'Audio error')
        for _ in range(3):
            app.processEvents()
        assert page.music.issue.isVisible()
        assert not page.music.geometry().intersects(page.link_bar.geometry())
    finally:
        page.close()


def test_doi_and_all_four_links_activate_without_opening_a_browser():
    app = QApplication.instance() or QApplication([])
    page = WelcomePage()
    opened = []

    class Handler(QObject):
        @Slot(QUrl)
        def receive(self, url):
            opened.append(url.toString())

    handler = Handler()
    for scheme in ('https', 'mailto'):
        QDesktopServices.setUrlHandler(scheme, handler, 'receive')
    try:
        page.resize(1120, 750)
        page.show()
        page.activateWindow()
        app.processEvents()
        for width in (1120, 700, 510):
            page.resize(width, 750)
            for _ in range(3):
                app.processEvents()
            for link, target in zip(page.footer_links, ('mailto:' + APP_CONTACT_EMAIL,
                                                        'mailto:' + APP_CONTACT_EMAIL_SECONDARY,
                                                        APP_REPOSITORY_URL, APP_MANUAL_URL)):
                QTest.mouseClick(link, Qt.MouseButton.LeftButton, pos=link.rect().center())
                assert opened.pop() == target
            label = page.citation_label
            # In a mixed text/link label Qt tabs from the text to its anchor.
            label.setFocus(Qt.FocusReason.TabFocusReason)
            if label.selectedText() != APP_DOI_URL:
                QTest.keyClick(label, Qt.Key.Key_Tab)
            QTest.keyClick(label, Qt.Key.Key_Return)
            assert opened == [APP_DOI_URL]
            opened.clear()
            x = label.width() // 2
            if '<br>' not in label.text():
                x += label.fontMetrics().horizontalAdvance('Please Cite: ' + REFERENCE.removesuffix(APP_DOI_URL)) // 2
            QTest.mouseClick(label, Qt.MouseButton.LeftButton, pos=QPoint(x, label.height() - 8))
            assert opened == [APP_DOI_URL]
            opened.clear()
    finally:
        for scheme in ('https', 'mailto'):
            QDesktopServices.unsetUrlHandler(scheme)
        page.close()


def check_dialog(window, app):
    actions = [a for a in window.help_menu.actions() if a.text() == 'Citation…']
    assert len(actions) == 1 and actions[0].isEnabled()
    actions[0].trigger()
    app.processEvents()
    dialog = window._citation_window
    try:
        assert dialog.isVisible() and not dialog.isModal()
        actions[0].trigger()
        assert window._citation_window is dialog
        label = dialog.findChild(CitationLabel)
        assert visible_text(label) == 'Please Cite: ' + REFERENCE
        assert label.openExternalLinks() and f'href="{APP_DOI_URL}"' in label.text()
        dialog.resize(380, 100)
        for _ in range(3):
            app.processEvents()
        assert label.height() >= label.heightForWidth(label.width())
        button = next(b for b in dialog.findChildren(QPushButton) if b.text() == 'Copy citation')
        button.click()
        assert app.clipboard().text() == REFERENCE
    finally:
        dialog.close()
        app.processEvents()
    assert window._citation_window is None


def test_citation_available_at_startup_before_backend():
    app = QApplication.instance() or QApplication([])
    with patch.object(LELEWindow, '_start_backend_loading', lambda w: None):
        w = LELEWindow()
        try:
            w.show()
            app.processEvents()
            assert w.doc is None
            check_dialog(w, app)
            check_dialog(w, app)
        finally:
            w.close()


def test_citation_available_while_viewing_structure(gui):
    assert gui.window.doc is not None
    check_dialog(gui.window, gui.app)
