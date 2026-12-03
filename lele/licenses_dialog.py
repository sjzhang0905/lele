"""Modeless Help window for the project, runtime dependencies and scientific credits."""
from html import escape
from platform import python_version

from PySide6.QtWidgets import (QComboBox, QDialogButtonBox, QLabel, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import APP_REPOSITORY_URL, __version__
from .dialog_policy import QDialog
from .license_info import ALGORITHMS, DEPENDENCIES, QT_URL, bundled_notice, installed_terms
from .welcome_music import NOTICE_HTML


def _link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def _notice(text):
    return '<pre style="white-space:pre-wrap">' + escape(text.strip()) + '</pre>'


def _browser():
    browser = QTextBrowser()
    browser.setOpenExternalLinks(True)
    return browser


class LicensesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Licenses and acknowledgements')
        self.resize(760, 560)
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        project = _browser()
        project.setHtml(f'<h2>LELE {escape(__version__)}</h2>'
                        f'<h3>Welcome music</h3><p>{NOTICE_HTML}</p>'
                        '<h3>LELE software</h3>' +
                        _notice(bundled_notice('LELE.txt')) + _link(APP_REPOSITORY_URL, 'Repository') +
                        f'<h3>Python {escape(python_version())}</h3><p>Python Software Foundation License. '
                        + _link('https://docs.python.org/3/license.html', 'Python license and history') +
                        '</p><h3>Windows executable</h3><p>LELE uses the PyInstaller bootloader. '
                        + _link('https://pyinstaller.org/en/stable/license.html',
                                'PyInstaller license and bootloader exception') + '</p>')
        self.tabs.addTab(project, 'LELE')

        packages = QWidget()
        form = QVBoxLayout(packages)
        label = QLabel('&Package')
        self.package = QComboBox()
        label.setBuddy(self.package)
        self.package.addItems([dep.name for dep in DEPENDENCIES])
        form.addWidget(label)
        form.addWidget(self.package)
        self.package_text = _browser()
        form.addWidget(self.package_text)
        self.tabs.addTab(packages, 'Third-party packages')
        self.package.currentIndexChanged.connect(self._show_dependency)
        self._show_dependency(0)

        algorithms = _browser()
        sections = [f'<h3>{escape(title)}</h3><p>{escape(text)} '
                    + _link(url, 'Source') + '</p>' for title, text, url in ALGORITHMS]
        sections.extend(('<h3>pymatgen scattering coefficients</h3>', _notice(bundled_notice('pymatgen-scattering.txt'))))
        algorithms.setHtml(''.join(sections))
        self.tabs.addTab(algorithms, 'Algorithms and data')
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)

    def _show_dependency(self, index):
        dependency = DEPENDENCIES[index]
        version, expression, notices = installed_terms(dependency)
        heading = f'{dependency.name} {version}' if version else dependency.name
        parts = [f'<h2>{escape(heading)}</h2><p>{escape(dependency.purpose)}</p>',
                 f'<p>{escape(dependency.license)} ', _link(dependency.url, 'Project and license information'), '</p>']
        if expression and expression != dependency.license:
            parts.append(f'<p>Installed distribution license expression<br>{escape(expression)}</p>')
        if version is None:
            parts.append('<p>Version metadata is unavailable in this installation.</p>')
        parts.extend(_notice(text) for text in notices)
        if dependency.name == 'ase' and not any('TERMS AND CONDITIONS' in text for text in notices):
            parts.append(_notice(bundled_notice('LGPL-2.1.txt')))
        if dependency.url == QT_URL:
            parts.append('<h3>Open-source license texts</h3>')
            for name in ('LGPL-3.0.txt', 'GPL-3.0.txt', 'GPL-2.0.txt'):
                parts.append(_notice(bundled_notice(name)))
        self.package_text.setHtml(''.join(parts))
