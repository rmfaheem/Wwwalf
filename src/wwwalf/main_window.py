"""Main application window: toolbar filters, event table, detail pane."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, QThread, QDateTime
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QFileDialog,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QSplitter,
    QTableView,
    QVBoxLayout,
    QWidget,
    QToolBar,
)

from .detail import DetailPane
from .models import EventLogModel
from .parser import EventRecord
from .worker import ParseWorker

_LEVELS = ["Critical", "Error", "Warning", "Information", "Verbose"]
_ALL = "(All)"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Wwwalf")
        self.resize(1100, 720)

        self._thread: QThread | None = None
        self._worker: ParseWorker | None = None
        self._providers: set[str] = set()
        self._total = 0

        self._model = EventLogModel(self)

        self._build_menu()
        self._build_filter_bar()
        self._build_body()
        self._build_statusbar()

        self._update_counts()

    # --- UI construction --------------------------------------------------
    def _build_menu(self) -> None:
        open_action = QAction("&Open…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_file)

        quit_action = QAction("&Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(open_action)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)

    def _build_filter_bar(self) -> None:
        bar = QToolBar("Filters")
        bar.setMovable(False)
        self.addToolBar(bar)

        bar.addWidget(QLabel("Search: "))
        self._search = QLineEdit()
        self._search.setPlaceholderText("free-text filter…")
        self._search.setClearButtonEnabled(True)
        self._search.setMaximumWidth(260)
        self._search.textChanged.connect(self._on_text_changed)
        bar.addWidget(self._search)

        bar.addSeparator()
        bar.addWidget(QLabel(" Level: "))
        self._level = QComboBox()
        self._level.addItem(_ALL)
        self._level.addItems(_LEVELS)
        self._level.currentTextChanged.connect(self._on_level_changed)
        bar.addWidget(self._level)

        bar.addWidget(QLabel(" Source: "))
        self._provider = QComboBox()
        self._provider.addItem(_ALL)
        self._provider.setMinimumWidth(180)
        self._provider.currentTextChanged.connect(self._on_provider_changed)
        bar.addWidget(self._provider)

        bar.addWidget(QLabel(" Event ID: "))
        self._event_id = QLineEdit()
        self._event_id.setPlaceholderText("any")
        self._event_id.setMaximumWidth(80)
        self._event_id.textChanged.connect(self._on_event_id_changed)
        bar.addWidget(self._event_id)

        # Second row for the time range.
        time_bar = QToolBar("Time range")
        time_bar.setMovable(False)
        self.addToolBarBreak()
        self.addToolBar(time_bar)

        self._from_check = QCheckBox("From:")
        self._from_check.toggled.connect(self._on_time_changed)
        time_bar.addWidget(self._from_check)
        self._from_edit = QDateTimeEdit()
        self._from_edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self._from_edit.setCalendarPopup(True)
        self._from_edit.dateTimeChanged.connect(self._on_time_changed)
        time_bar.addWidget(self._from_edit)

        self._to_check = QCheckBox(" To:")
        self._to_check.toggled.connect(self._on_time_changed)
        time_bar.addWidget(self._to_check)
        self._to_edit = QDateTimeEdit()
        self._to_edit.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self._to_edit.setCalendarPopup(True)
        self._to_edit.dateTimeChanged.connect(self._on_time_changed)
        time_bar.addWidget(self._to_edit)

    def _build_body(self) -> None:
        splitter = QSplitter(Qt.Orientation.Vertical)

        self._table = QTableView()
        self._table.setModel(self._model)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setSortingEnabled(True)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )
        self._table.horizontalHeader().setStretchLastSection(True)
        self._table.selectionModel().currentRowChanged.connect(self._on_row_changed)
        splitter.addWidget(self._table)

        self._detail = DetailPane()
        splitter.addWidget(self._detail)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)
        self.setCentralWidget(container)

    def _build_statusbar(self) -> None:
        self._status = QLabel("No file loaded.")
        self.statusBar().addWidget(self._status)

        # Indeterminate busy bar shown only while parsing (the total record
        # count is not known up front, so the bar animates rather than fills).
        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setMaximumWidth(160)
        self._progress.setTextVisible(False)
        self._progress.hide()
        self.statusBar().addPermanentWidget(self._progress)

    # --- file loading -----------------------------------------------------
    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Event Log", "", "Event Logs (*.evtx);;All files (*)"
        )
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> None:
        self._cancel_running()
        self._model.clear()
        self._detail.clear_detail()
        self._providers.clear()
        self._provider.blockSignals(True)
        self._provider.clear()
        self._provider.addItem(_ALL)
        self._provider.blockSignals(False)
        self._total = 0
        self.setWindowTitle(f"Wwwalf — {path}")
        self._status.setText("Parsing…")
        self._progress.show()

        self._thread = QThread(self)
        self._worker = ParseWorker(path)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.batch_ready.connect(self._on_batch)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._thread.start()

    def _cancel_running(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
            self._worker = None

    # --- worker callbacks -------------------------------------------------
    def _on_batch(self, records: list[EventRecord]) -> None:
        self._model.append_records(records)
        for rec in records:
            if rec.provider:
                self._providers.add(rec.provider)

    def _on_progress(self, total: int) -> None:
        self._total = total
        self._update_counts(parsing=True)

    def _on_finished(self, total: int) -> None:
        self._total = total
        self._progress.hide()
        self._model.finalize()
        self._refresh_provider_combo()
        self._init_time_range()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
            self._worker = None
        self._update_counts()
        if total:
            self._table.selectRow(0)

    def _on_error(self, message: str) -> None:
        self._progress.hide()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = None
            self._worker = None
        QMessageBox.critical(self, "Parse error", message)
        self._status.setText(f"Error: {message}")

    # --- filter handlers --------------------------------------------------
    def _on_text_changed(self, text: str) -> None:
        self._model.set_text(text)
        self._update_counts()

    def _on_level_changed(self, text: str) -> None:
        self._model.set_level("" if text == _ALL else text)
        self._update_counts()

    def _on_provider_changed(self, text: str) -> None:
        self._model.set_provider("" if text == _ALL else text)
        self._update_counts()

    def _on_event_id_changed(self, text: str) -> None:
        text = text.strip()
        self._model.set_event_id(int(text) if text.isdigit() else None)
        self._update_counts()

    def _on_time_changed(self, *_args) -> None:
        start = self._from_edit.dateTime().toPython() if self._from_check.isChecked() else None
        end = self._to_edit.dateTime().toPython() if self._to_check.isChecked() else None
        self._model.set_time_range(start, end)
        self._update_counts()

    def _on_row_changed(self, current, _previous) -> None:
        if not current.isValid():
            return
        rec = self._model.record_for_row(current.row())
        if rec is not None:
            self._detail.show_record(rec)

    # --- helpers ----------------------------------------------------------
    def _refresh_provider_combo(self) -> None:
        current = self._provider.currentText()
        self._provider.blockSignals(True)
        self._provider.clear()
        self._provider.addItem(_ALL)
        for name in sorted(self._providers, key=str.lower):
            self._provider.addItem(name)
        idx = self._provider.findText(current)
        self._provider.setCurrentIndex(idx if idx >= 0 else 0)
        self._provider.blockSignals(False)

    def _init_time_range(self) -> None:
        lo, hi = self._model.time_bounds()
        if lo is None or hi is None:
            return
        for edit, value in ((self._from_edit, lo), (self._to_edit, hi)):
            edit.blockSignals(True)
            edit.setDateTime(QDateTime(value))
            edit.blockSignals(False)

    def _update_counts(self, parsing: bool = False) -> None:
        shown = self._model.rowCount()
        if parsing:
            self._status.setText(f"Parsing… {self._total} events")
        else:
            self._status.setText(
                f"Loaded {self._total} events  ·  {shown} shown after filter"
            )

    def closeEvent(self, event) -> None:
        self._cancel_running()
        super().closeEvent(event)
