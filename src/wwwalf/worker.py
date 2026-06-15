"""Background parsing worker.

python-evtx parses record-by-record and is slow enough that doing it on the GUI
thread would freeze the window. This worker runs on a QThread and emits records
in batches so the table fills progressively while staying responsive.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from .parser import EventRecord, iter_records

BATCH_SIZE = 500


class ParseWorker(QObject):
    """Runs in a worker thread; emits batches of records as they parse."""

    batch_ready = Signal(list)  # list[EventRecord]
    progress = Signal(int)  # total parsed so far
    finished = Signal(int)  # final total
    error = Signal(str)

    def __init__(self, path: str) -> None:
        super().__init__()
        self._path = path
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        total = 0
        batch: list[EventRecord] = []
        try:
            for rec in iter_records(self._path):
                if self._cancelled:
                    break
                batch.append(rec)
                total += 1
                if len(batch) >= BATCH_SIZE:
                    self.batch_ready.emit(batch)
                    self.progress.emit(total)
                    batch = []
            if batch and not self._cancelled:
                self.batch_ready.emit(batch)
                self.progress.emit(total)
        except Exception as exc:  # surface parse/IO failures to the UI
            self.error.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished.emit(total)
