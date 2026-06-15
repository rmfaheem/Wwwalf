"""Detail pane: a friendly, grouped key/value breakdown of one record."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from .parser import EventRecord


class DetailPane(QTreeWidget):
    """Shows the selected record's System and EventData fields, grouped."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels(["Field", "Value"])
        self.setAlternatingRowColors(True)
        self.setRootIsDecorated(True)
        self.header().setStretchLastSection(True)
        self.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        # Allow Ctrl+C to copy selected rows as text.
        self.setTextElideMode(Qt.TextElideMode.ElideNone)

    def clear_detail(self) -> None:
        self.clear()

    def show_record(self, rec: EventRecord) -> None:
        self.clear()

        system = QTreeWidgetItem(["System", ""])
        self._bold(system)
        self.addTopLevelItem(system)
        sys_fields = [
            ("Provider", rec.provider),
            ("Event ID", "" if rec.event_id is None else str(rec.event_id)),
            ("Level", rec.level_label),
            ("Date and Time", rec.time_str),
            ("Channel", rec.channel),
            ("Computer", rec.computer),
            ("Task", rec.task),
            ("Keywords", rec.keywords),
            ("Record ID", "" if rec.record_id is None else str(rec.record_id)),
        ]
        for name, value in sys_fields:
            if value:
                system.addChild(QTreeWidgetItem([name, value]))
        for name, value in rec.system_extra.items():
            system.addChild(QTreeWidgetItem([name, value]))
        system.setExpanded(True)

        data = QTreeWidgetItem(["Event Data", ""])
        self._bold(data)
        self.addTopLevelItem(data)
        if rec.event_data:
            for name, value in rec.event_data:
                data.addChild(QTreeWidgetItem([name, value]))
        else:
            data.addChild(QTreeWidgetItem(["(no event data)", ""]))
        data.setExpanded(True)

        self.resizeColumnToContents(0)

    @staticmethod
    def _bold(item: QTreeWidgetItem) -> None:
        font = QFont()
        font.setBold(True)
        item.setFont(0, font)
