"""Bond and orbital selectors for the LOBSTER window."""
from PySide6.QtCore import (QAbstractTableModel, QItemSelection, QItemSelectionModel, QModelIndex,
                            QSignalBlocker, QSortFilterProxyModel, Qt, Signal)
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLineEdit, QListWidget,
                               QListWidgetItem, QTableView, QVBoxLayout, QWidget)

from .cohp_curves import orbital_text, shared_pairs
from .spectrum_widgets import button, label, row


class BondModel(QAbstractTableModel):
    headers = ('#', 'Atoms', 'Image', 'd (Å)', '−ICOHP (eV)')

    def __init__(self, bonds, parent):
        super().__init__(parent)
        self.bonds = bonds

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.bonds)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        col = index.column()
        bond = self.bonds[index.row()]
        if role == Qt.ItemDataRole.ToolTipRole:
            return (f'{bond.name} · {bond.distance:.5f} Å · {bond.image}\n'
                    f'−ICOHP(EF)  {bond.total.ef:.5f} eV · {len(bond.orbitals)} orbital pairs')
        if role == Qt.ItemDataRole.TextAlignmentRole and col in (0, 3, 4):
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.DisplayRole:
            return (str(bond.number), bond.pair, bond.image, f'{bond.distance:.5f}',
                    f'{bond.total.ef:.5f}')[col]
        if role == Qt.ItemDataRole.UserRole:
            return (bond.number, bond.pair, bond.image, bond.distance, bond.total.ef)[col]
        return None


class BondPicker(QWidget):
    changed = Signal()
    locate = Signal(int)
    use_canvas = Signal()

    def __init__(self, data):
        super().__init__()
        box = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Filter by atom or element, e.g. Fe30')
        self.search.setClearButtonEnabled(True)
        box.addWidget(self.search)
        self.model = BondModel(data.bonds, self)
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.ItemDataRole.UserRole)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(1)
        self.search.textChanged.connect(self.proxy.setFilterFixedString)
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.setColumnHidden(2, not any(any(b.shift) for b in data.bonds))
        head = self.table.horizontalHeader()
        head.setResizeContentsPrecision(64)
        head.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        head.setStretchLastSection(False)
        head.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        head.setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self.changed.emit())
        self.table.doubleClicked.connect(lambda cell: self.locate.emit(self.proxy.mapToSource(cell).row()))
        box.addWidget(self.table, 1)
        box.addWidget(label('Ctrl / Shift selects several bonds. Double-click a row to locate its atoms.'))
        self.locate_button = button('Locate bond', lambda: self.locate.emit(self.indices()[0]))
        box.addLayout(row(button('Select shown', self.table.selectAll), button('Clear', self.table.clearSelection)))
        box.addLayout(row(button('From canvas', lambda: self.use_canvas.emit(),
                                 'One atom selects its bonds. Several atoms select bonds within the group.'),
                          self.locate_button))

    def indices(self):
        cells = self.table.selectionModel().selectedRows()
        return tuple(sorted(self.proxy.mapToSource(idx).row() for idx in cells))

    def select(self, indices):
        self.search.clear()
        selection = QItemSelection()
        first = None
        for i in indices:
            left = self.proxy.mapFromSource(self.model.index(i, 0))
            right = self.proxy.mapFromSource(self.model.index(i, len(self.model.headers)-1))
            selection.select(left, right)
            if first is None:
                first = left
        self.table.selectionModel().select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
        if first is not None:
            self.table.scrollTo(first)


class OrbitalPicker(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        box = QVBoxLayout(self)
        self.hint = label()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText('Find pairs, e.g. 3d 2px')
        self.items = QListWidget()
        self.items.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.items.setAlternatingRowColors(True)
        box.addWidget(self.hint)
        box.addWidget(self.search)
        box.addWidget(self.items, 1)
        box.addLayout(row(button('Select shown', self.select_shown),
                          button('Clear', self.items.clearSelection)))
        self.keys = ()
        self.search.textChanged.connect(self.filter_pairs)
        self.items.itemSelectionChanged.connect(self.changed)

    def set_bonds(self, bonds):
        previous = set(self.pairs())
        self.keys = shared_pairs(bonds)
        with QSignalBlocker(self.items):
            self.items.clear()
            for p in self.keys:
                text = orbital_text(p)
                if len(bonds) == 1:
                    text += f'     {bonds[0].orbitals[p].ef:+.5f} eV'
                item = QListWidgetItem(text, self.items)
                item.setToolTip(' → '.join(p))
                item.setSelected(p in previous)
            self.filter_pairs(self.search.text())
        self.hint.setText(f'{len(self.keys)} shared pairs in atom order. Ctrl / Shift sums pairs within each bond.'
                          if self.keys else 'No orbital pairs shared by these bonds.')
        if self.keys and len(bonds) == 1:
            self.hint.setText(self.hint.text() + ' Values are −ICOHP(EF).')

    def pairs(self):
        return tuple(p for i, p in enumerate(self.keys)
                     if self.items.item(i).isSelected() and not self.items.item(i).isHidden())

    def filter_pairs(self, query):
        words = query.replace('_', '').replace('^2', '²').casefold().split()
        # Hidden rows must not contribute invisibly to an orbital sum.
        for i, p in enumerate(self.keys):
            item = self.items.item(i)
            hidden = any(w not in orbital_text(p).casefold() for w in words)
            if hidden:
                item.setSelected(False)
            item.setHidden(hidden)

    def select_shown(self):
        with QSignalBlocker(self.items):
            for i in range(len(self.keys)):
                item = self.items.item(i)
                item.setSelected(not item.isHidden())
        self.changed.emit()
