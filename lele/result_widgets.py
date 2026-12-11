"""Tables, plots and CSV export shared by calculation-result browsers."""
import csv
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QAbstractItemView
from .dialog_policy import QFileDialog
from .operations import run_data_task
from .output_text import progress_items


def table(parent,headers):
    widget=QTableWidget(0,len(headers),parent);widget.setHorizontalHeaderLabels(headers)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    return widget


def fill(widget,headers,rows):
    column=widget.horizontalHeader().sortIndicatorSection() if widget.isSortingEnabled() else 0
    order=widget.horizontalHeader().sortIndicatorOrder() if widget.isSortingEnabled() else Qt.SortOrder.AscendingOrder
    widget.setSortingEnabled(False);widget.setColumnCount(len(headers));widget.setHorizontalHeaderLabels(headers);widget.setRowCount(len(rows))
    for i,row in enumerate(progress_items(rows,'Building result table')):
        for j,value in enumerate(row):
            item=QTableWidgetItem()
            if isinstance(value,(int,float,np.floating)) and not isinstance(value,bool):item.setData(Qt.ItemDataRole.DisplayRole,float(value) if isinstance(value,(float,np.floating)) else int(value))
            else:item.setText('Not printed' if value is None else str(value))
            item.setData(Qt.ItemDataRole.UserRole,i);widget.setItem(i,j,item)
    widget.resizeColumnsToContents();widget.setSortingEnabled(True)
    widget.sortItems(max(0,min(column,len(headers)-1)),order)


def selected_row(widget):
    item=widget.item(widget.currentRow(),0)
    return None if item is None else item.data(Qt.ItemDataRole.UserRole)


def figure(layout):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from .figure_export import FigureExportToolbar as NavigationToolbar2QT
    fig=Figure(figsize=(9,5),tight_layout=True);canvas=FigureCanvasQTAgg(fig)
    layout.addWidget(NavigationToolbar2QT(canvas,layout.parentWidget()));layout.addWidget(canvas,2)
    return fig,canvas


def export_rows(parent,document,suffix,headers,rows):
    path,_=QFileDialog.getSaveFileName(parent,'Export results',str(document.path.with_name(document.path.stem+suffix)),'CSV (*.csv)')
    if path:
        def write():
            with open(path,'w',encoding='utf-8-sig',newline='') as stream:
                writer=csv.writer(stream);writer.writerow(headers);writer.writerows(progress_items(rows,'Writing result CSV'))
        run_data_task(parent,'Exporting results',write)
