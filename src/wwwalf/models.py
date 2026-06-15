"""Qt model layer backed by an in-memory SQLite index.

Filtering and sorting are performed by SQLite (WHERE / ORDER BY) rather than by
per-row Python callbacks, which keeps them fast even on large logs. The database
holds only the filterable/sortable columns plus a lowercased search blob; the
full EventRecord objects stay in an in-memory list (indexed by id) and feed the
table display and the detail pane.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from .detail import record_tooltip_html
from .parser import EventRecord

# (header, EventRecord attribute) per column; order defines column order.
COLUMNS: list[tuple[str, str]] = [
    ("Level", "level_label"),
    ("Date and Time", "time_str"),
    ("Source", "provider"),
    ("Event ID", "event_id"),
    ("Channel", "channel"),
    ("Computer", "computer"),
    ("Record ID", "record_id"),
]

# Column index -> SQLite column used for ORDER BY on that visual column.
_SORT_COLUMNS = {
    0: "level",
    1: "time",
    2: "provider",
    3: "event_id",
    4: "channel",
    5: "computer",
    6: "record_id",
}

# Background tint per level so Errors/Warnings stand out at a glance.
_LEVEL_COLORS = {
    "Critical": QColor(255, 205, 210),
    "Error": QColor(255, 224, 224),
    "Warning": QColor(255, 243, 205),
}


def _time_key(dt: datetime | None) -> str | None:
    """Fixed-width string so lexical order == chronological order."""
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d %H:%M:%S.%f")


def _escape_like(term: str) -> str:
    """Escape LIKE wildcards so user input is treated literally."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class EventLogModel(QAbstractTableModel):
    """Table model whose order/filtering is driven by an in-memory SQLite DB."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._records: list[EventRecord] = []  # index == id
        self._ids: list[int] = []  # current view: row -> record id

        self._db = sqlite3.connect(":memory:")
        self._db.execute(
            """
            CREATE TABLE events (
                id        INTEGER PRIMARY KEY,
                time      TEXT,
                event_id  INTEGER,
                level     TEXT,
                provider  TEXT,
                channel   TEXT,
                computer  TEXT,
                record_id INTEGER,
                search    TEXT
            )
            """
        )

        # Filter state ("" / None means "no constraint").
        self._text = ""
        self._level = ""
        self._provider = ""
        self._event_id: int | None = None
        self._start: datetime | None = None
        self._end: datetime | None = None

        # Sort state; None column == natural (insertion) order.
        self._sort_col: int | None = None
        self._sort_order = Qt.SortOrder.AscendingOrder

    # --- loading ----------------------------------------------------------
    def _is_default_view(self) -> bool:
        return self._sort_col is None and not (
            self._text
            or self._level
            or self._provider
            or self._event_id is not None
            or self._start is not None
            or self._end is not None
        )

    def append_records(self, records: list[EventRecord]) -> None:
        if not records:
            return
        start_id = len(self._records)
        rows = []
        for offset, rec in enumerate(records):
            rid = start_id + offset
            self._records.append(rec)
            rows.append(
                (
                    rid,
                    _time_key(rec.time_created),
                    rec.event_id,
                    rec.level_label,
                    rec.provider,
                    rec.channel,
                    rec.computer,
                    rec.record_id,
                    rec.search_blob(),
                )
            )
        self._db.executemany(
            "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows
        )

        if self._is_default_view():
            # Fast path: new ids append in order, no need to re-query.
            first = len(self._ids)
            self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
            self._ids.extend(r[0] for r in rows)
            self.endInsertRows()
        else:
            self._requery()

    def finalize(self) -> None:
        """Build indexes once loading is complete (speeds up filtering)."""
        cur = self._db.cursor()
        for col in ("time", "event_id", "level", "provider", "channel", "record_id"):
            cur.execute(f"CREATE INDEX IF NOT EXISTS idx_{col} ON events({col})")
        self._db.commit()

    def clear(self) -> None:
        self.beginResetModel()
        self._db.execute("DELETE FROM events")
        for col in ("time", "event_id", "level", "provider", "channel", "record_id"):
            self._db.execute(f"DROP INDEX IF EXISTS idx_{col}")
        self._records = []
        self._ids = []
        self._text = self._level = self._provider = ""
        self._event_id = None
        self._start = self._end = None
        self._sort_col = None
        self._sort_order = Qt.SortOrder.AscendingOrder
        self.endResetModel()

    # --- querying ---------------------------------------------------------
    def _requery(self) -> None:
        sql = "SELECT id FROM events"
        clauses: list[str] = []
        params: list = []

        if self._level:
            clauses.append("level = ?")
            params.append(self._level)
        if self._provider:
            clauses.append("provider = ?")
            params.append(self._provider)
        if self._event_id is not None:
            clauses.append("event_id = ?")
            params.append(self._event_id)
        if self._start is not None:
            clauses.append("time >= ?")
            params.append(_time_key(self._start))
        if self._end is not None:
            clauses.append("time <= ?")
            params.append(_time_key(self._end))
        if self._text:
            clauses.append("search LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(self._text)}%")

        if clauses:
            sql += " WHERE " + " AND ".join(clauses)

        if self._sort_col is not None:
            col = _SORT_COLUMNS[self._sort_col]
            direction = (
                "ASC" if self._sort_order == Qt.SortOrder.AscendingOrder else "DESC"
            )
            # Tie-break on id to keep ordering stable.
            sql += f" ORDER BY {col} {direction}, id ASC"
        else:
            sql += " ORDER BY id ASC"

        # Filtering/sorting is fast but synchronous; show a busy cursor so the
        # operation reads as deliberate feedback rather than a momentary stall.
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.beginResetModel()
            self._ids = [row[0] for row in self._db.execute(sql, params)]
            self.endResetModel()
        finally:
            QApplication.restoreOverrideCursor()

    # --- filter setters ---------------------------------------------------
    def set_text(self, text: str) -> None:
        self._text = text.strip().lower()
        self._requery()

    def set_level(self, level: str) -> None:
        self._level = level
        self._requery()

    def set_provider(self, provider: str) -> None:
        self._provider = provider
        self._requery()

    def set_event_id(self, event_id: int | None) -> None:
        self._event_id = event_id
        self._requery()

    def set_time_range(self, start: datetime | None, end: datetime | None) -> None:
        self._start = start
        self._end = end
        self._requery()

    # --- record access ----------------------------------------------------
    def record_for_row(self, row: int) -> EventRecord | None:
        if 0 <= row < len(self._ids):
            return self._records[self._ids[row]]
        return None

    def time_bounds(self) -> tuple[datetime | None, datetime | None]:
        times = [r.time_created for r in self._records if r.time_created is not None]
        if not times:
            return None, None
        return min(times), max(times)

    def total_count(self) -> int:
        return len(self._records)

    # --- Qt model interface ----------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._ids)

    def columnCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if (
            orientation == Qt.Orientation.Horizontal
            and role == Qt.ItemDataRole.DisplayRole
        ):
            return COLUMNS[section][0]
        return None

    def data(self, index: QModelIndex, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        rec = self._records[self._ids[index.row()]]
        attr = COLUMNS[index.column()][1]

        if role == Qt.ItemDataRole.DisplayRole:
            value = getattr(rec, attr)
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.BackgroundRole:
            return _LEVEL_COLORS.get(rec.level_label)
        if role == Qt.ItemDataRole.ToolTipRole:
            return record_tooltip_html(rec)
        return None

    def sort(self, column: int, order=Qt.SortOrder.AscendingOrder) -> None:
        self._sort_col = column
        self._sort_order = order
        self._requery()
