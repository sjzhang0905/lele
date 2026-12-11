"""Fill the coordinate table from a Frame. No reference to the main window."""
from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem


class CoordinateTable(QTableWidget):
    """An atom-index permutation also covers rows with no Qt items yet."""
    orderChanged = Signal()

    def __init__(self):
        super().__init__(0, 4)
        self._column = 0
        self._descending = False
        self._frame = None
        self._order = self._inverse = range(0)
        header = self.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)
        header.sectionClicked.connect(self._change_sort)

    def _change_sort(self, column):
        self._descending = column == self._column and not self._descending
        self._column = column
        self.horizontalHeader().setSortIndicator(column, Qt.SortOrder.DescendingOrder if self._descending
                                                 else Qt.SortOrder.AscendingOrder)
        self.orderChanged.emit()

    def update_order(self, frame, refresh):
        count = len(frame.symbols) if frame is not None else 0
        if not refresh and self._frame is frame and len(self._order) == count:
            return
        self._frame = frame
        if self._column == 0 or not count:
            self._order = range(count - 1, -1, -1) if self._descending else range(count)
            self._inverse = self._order
        else:
            import numpy as np
            values = frame.positions[:, self._column - 1]
            self._order = np.argsort(-values if self._descending else values, kind='stable')
            self._inverse = np.empty(count, dtype=np.intp)
            self._inverse[self._order] = np.arange(count)

    def atom_at(self, row):
        return int(self._order[row])

    def row_for(self, atom):
        return int(self._inverse[atom])


def visible_rows(table, count):
    """One row of overscan on each edge, also during initial layout."""
    top = max(0, table.rowAt(0))
    bottom = table.rowAt(table.viewport().height() - 1)
    if bottom < 0:
        height = max(1, table.verticalHeader().defaultSectionSize())
        bottom = top + table.viewport().height() // height + 1
    return range(max(0, top - 1), min(count, bottom + 2))


def fill_coordinates(table, frame, *, editable, paged, visible, refresh_order=True):
    table.setUpdatesEnabled(False)
    try:
        with QSignalBlocker(table):
            count = len(frame.symbols) if frame is not None else 0
            table.update_order(frame, refresh_order)
            table.setRowCount(count)
            if not count or (paged and not visible):
                return
            from .core import coordinate_table_rows
            from .operations import ui_checkpoint
            from .site_occupancy import description, site_is_disordered
            rows = visible_rows(table, count) if paged else range(count)
            indices = [table.atom_at(row) for row in rows]
            for table_row, i, row in zip(rows, indices, coordinate_table_rows(frame, indices=indices)):
                ui_checkpoint('Building coordinate table', table_row, count)
                tooltip = f'Site #{i+1} · Occupancy: ' + description(frame, i)
                if site_is_disordered(frame, i):
                    tooltip += '\n* Mixed / partial occupancy. X/Y/Z locate this site.'
                for column, value in enumerate(row):
                    item = table.item(table_row, column)
                    if item is None:
                        item = QTableWidgetItem()
                        table.setItem(table_row, column, item)
                    item.setText(value)
                    item.setToolTip(tooltip)
                    if column and editable:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    else:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    finally:
        table.setUpdatesEnabled(True)
        table.viewport().update()
