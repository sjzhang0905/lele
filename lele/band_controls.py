"""Controls for the state inspector, projections and display range."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLineEdit,
                               QPlainTextEdit, QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from .dos_controls import OrbitalPicker
from .spectrum_widgets import button, combo, label, row


def number(low, high, value, digits=0, step=1):
    w = QDoubleSpinBox() if digits else QSpinBox()
    if digits:
        w.setDecimals(digits)
    w.setRange(low, high)
    w.setSingleStep(step)
    w.setValue(value)
    w.setKeyboardTracking(False)
    return w


def tab(tabs, title):
    widget = QWidget()
    box = QVBoxLayout(widget)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(widget)
    tabs.addTab(scroll, title)
    return box


def inspector(d):
    box = tab(d.tabs, 'States')
    box.addWidget(label('Click a band to select its main atoms. At an overlap, choose a state from the list.'))
    d.vbutton = button('Inspect VBM', lambda: d.inspect_edge(d.gap.v))
    d.cbutton = button('Inspect CBM', lambda: d.inspect_edge(d.gap.c))
    box.addLayout(row(d.vbutton, d.cbutton))
    d.nearby = QComboBox()
    d.nearby.setPlaceholderText('Click a band or inspect an edge')
    d.nearby.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    d.nearby.setMinimumContentsLength(14)
    d.nearby.activated.connect(d.pick_choice)
    box.addWidget(d.nearby)
    d.detail = label()
    box.addWidget(d.detail)
    d.coverage = number(1, 100, 70)
    d.coverage.setSuffix(' %')
    box.addLayout(row('Select at least', d.coverage, 'of projected weight'))
    d.group = QCheckBox('Combine bands within')
    d.tolerance = number(0.001, 100, 1., 3, .1)
    d.tolerance.setSuffix(' meV')
    d.tolerance.setEnabled(False)
    box.addLayout(row(d.group, d.tolerance))
    d.group.setToolTip('Sum weights before normalization. Only the same k point and spin are included.')
    d.group.toggled.connect(d.tolerance.setEnabled)
    for signal in (d.coverage.valueChanged, d.group.toggled, d.tolerance.valueChanged):
        signal.connect(d.apply_state)
    d.ranking = QPlainTextEdit()
    d.ranking.setReadOnly(True)
    d.ranking.setMinimumHeight(100)
    d.ranking.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    d.ranking.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
    d.ranking.setPlaceholderText('Atomic contributions at the selected k point')
    box.addWidget(d.ranking,1)
    d.main_button = button('Select main atoms', d.apply_state)
    d.main_button.setEnabled(False)
    box.addLayout(row(d.main_button, button('Clear pick', d.clear_pick)))
    box.addWidget(label('Shares use the checked orbitals. Ties are included. '
                        'For near-degenerate states, inspect the combined weights.'))


def projection(d):
    box = tab(d.tabs, 'Projections')
    box.addWidget(label('Select sites on the canvas or enter elements and original POSCAR indices.'))
    d.sites = QLineEdit()
    d.sites.setPlaceholderText('e.g. 1-3, 7, O')
    d.sites.returnPressed.connect(d.pick_sites)
    box.addLayout(row(d.sites, button('Select', d.pick_sites)))
    d.orb = OrbitalPicker(d.data.orbitals)
    for check in d.orb.checks.values():
        check.setChecked(True)
        check.toggled.connect(d.queue)
    box.addWidget(d.orb)
    box.addWidget(label('Line thickness uses the fraction of total projected weight from the '
        'selected atoms and orbitals. With only an orbital filter, all atoms contribute. '
        'Changing orbitals updates the ranking. Use Select main atoms to apply it.'))
    box.addStretch()


def settings(d):
    from .plot_canvas import PlotSize
    box = tab(d.tabs, 'Plot')
    d.plot_size = PlotSize()
    box.addWidget(d.plot_size)
    form = QFormLayout()
    d.zero = combo([('fermi','E − EF'), ('vbm','E − VBM'), ('raw','File energy')])
    d.zero.model().item(0).setEnabled(d.data.fermi is not None)
    d.spin = (combo([(None,'Both spins'), (0,'↑ Spin up'), (1,'↓ Spin down')])
              if len(d.data.spins)==2 else combo([(None,d.data.spins[0])]))
    form.addRow('Channel', d.spin)
    form.addRow('Energy', d.zero)
    d.low, d.high = (number(-1.e6, 1.e6, x, 4, .5) for x in (-4.,4.))
    form.addRow('Min (eV)', d.low)
    form.addRow('Max (eV)', d.high)
    for widget in (d.low, d.high):
        widget.valueChanged.connect(d.queue)
    form.addRow(row(button('±4 eV', lambda: d.range_preset(4)),
                    button('±10 eV', lambda: d.range_preset(10)),
                    button('Full range', lambda: d.range_preset(None))))
    d.colored = QCheckBox('Color by band (single channel)')
    d.edges = QCheckBox('Path gap and VBM → CBM arrow')
    d.ef_line = QCheckBox('Fermi line')
    d.ef_line.setEnabled(d.data.fermi is not None)
    d.legend = QCheckBox('Show plot legend')
    d.legend.toggled.connect(d.queue)
    form.addRow(d.legend)
    for w in (d.colored, d.edges, d.ef_line):
        w.setChecked(w.isEnabled())
        w.toggled.connect(d.queue)
        form.addRow(w)
    d.font_size = number(7,24,10)
    d.stroke = number(.2,5.,1.15,2,.1)
    d.sigma = number(0., 100., 0., 2, .25)
    d.sigma.setToolTip('Display smoothing in k-point samples within each path segment. Gaps and reported energies use the original data.')
    d.boost = number(.1,12.,4.2,1,.2)
    for name,w in [('Font size',d.font_size),('Line width',d.stroke),('Added width',d.boost),('Gaussian σ (k points)',d.sigma)]:
        form.addRow(name,w)
        w.valueChanged.connect(d.queue)
    box.addLayout(form)
    box.addWidget(label('Edges are determined from occupations on the sampled path. '
        'The spin filter also applies to the gap and the VBM reference. '
        'Grey lines show little or no selected weight.'))
    box.addStretch()
    d.spin.currentIndexChanged.connect(d.channel_changed)
    d.zero.currentIndexChanged.connect(d.reset_zero)
