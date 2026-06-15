"""Detail pane: a friendly, grouped key/value breakdown of one record."""

from __future__ import annotations

from html import escape

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from .parser import EventRecord

# Keep hover tooltips compact: cap individual values and the number of rows.
_TOOLTIP_MAX_VALUE = 160
_TOOLTIP_MAX_ROWS = 16


def _clip(value: str) -> str:
    value = value.replace("\n", " ").strip()
    if len(value) > _TOOLTIP_MAX_VALUE:
        value = value[:_TOOLTIP_MAX_VALUE] + "…"
    return escape(value)


def record_tooltip_html(rec: EventRecord) -> str:
    """Build a compact rich-text summary of a record for hover tooltips."""
    header = (
        f"<b>{escape(rec.provider or 'Unknown provider')}</b>"
        f" &nbsp; Event {rec.event_id if rec.event_id is not None else '—'}"
        f" &nbsp; <i>{escape(rec.level_label)}</i>"
    )
    subhead_bits = [b for b in (rec.time_str, rec.channel, rec.computer) if b]
    subhead = escape(" · ".join(subhead_bits))

    rows = []
    for name, value in rec.event_data[:_TOOLTIP_MAX_ROWS]:
        rows.append(
            f"<tr><td valign='top'><b>{_clip(name)}</b></td>"
            f"<td>{_clip(value)}</td></tr>"
        )
    hidden = len(rec.event_data) - _TOOLTIP_MAX_ROWS
    if hidden > 0:
        rows.append(
            f"<tr><td></td><td><i>… {hidden} more field"
            f"{'s' if hidden != 1 else ''}</i></td></tr>"
        )
    if not rows:
        rows.append("<tr><td><i>(no event data)</i></td></tr>")

    table = "<table cellspacing='2'>" + "".join(rows) + "</table>"
    return f"{header}<br>{subhead}<hr>{table}"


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
