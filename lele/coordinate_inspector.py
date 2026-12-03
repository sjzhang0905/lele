"""Fill the coordinate table from a Frame. No reference to the main window."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QTableWidgetItem


def visible_rows(table, count):
    """One row of overscan on each edge, also during initial layout."""
    top = max(0, table.rowAt(0))
    bottom = table.rowAt(table.viewport().height() - 1)
    if bottom < 0:
        height = max(1, table.verticalHeader().defaultSectionSize())
        bottom = top + table.viewport().height() // height + 1
    return range(max(0, top - 1), min(count, bottom + 2))


def fill_coordinates(table, frame, *, editable, paged, visible):
    table.setUpdatesEnabled(False)
    try:
        with QSignalBlocker(table):
            count = len(frame.symbols) if frame is not None else 0
            table.setRowCount(count)
            if not count or (paged and not visible):
                return
            from .core import coordinate_table_rows
            from .operations import ui_checkpoint
            from .site_occupancy import description, site_is_disordered
            indices = visible_rows(table, count) if paged else range(count)
            for i, row in zip(indices, coordinate_table_rows(frame, indices=indices)):
                ui_checkpoint('Building coordinate table', i, count)
                tooltip = f'Site #{i+1} · Occupancy: ' + description(frame, i)
                if site_is_disordered(frame, i):
                    tooltip += '\n* Mixed / partial occupancy. X/Y/Z locate this site.'
                for column, value in enumerate(row):
                    item = table.item(i, column)
                    if item is None:
                        item = QTableWidgetItem()
                        table.setItem(i, column, item)
                    item.setText(value)
                    item.setToolTip(tooltip)
                    if column and editable:
                        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                    else:
                        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    finally:
        table.setUpdatesEnabled(True)
        table.viewport().update()
