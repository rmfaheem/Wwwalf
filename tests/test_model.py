"""Tests for the SQLite-backed EventLogModel (filtering + sorting)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from wwwalf.models import EventLogModel
from wwwalf.parser import EventRecord


@pytest.fixture(scope="module")
def app():
    # A (GUI) QApplication is required: the model toggles an override cursor.
    return QApplication.instance() or QApplication([])


def _rec(rid, eid, level, provider, dt):
    return EventRecord(
        record_id=rid,
        event_id=eid,
        level=level,
        provider=provider,
        time_created=dt,
        computer="HOST",
    )


@pytest.fixture
def model(app):
    m = EventLogModel()
    m.append_records(
        [
            _rec(1, 7036, 4, "SCM", datetime(2026, 1, 1, 10, 0, 0)),  # Information
            _rec(2, 1000, 2, "App Error", datetime(2026, 1, 2, 10, 0, 0)),  # Error
            _rec(3, 7036, 3, "SCM", datetime(2026, 1, 3, 10, 0, 0)),  # Warning
            _rec(4, 4624, 4, "Security", datetime(2026, 1, 4, 10, 0, 0)),  # Information
        ]
    )
    m.finalize()
    return m


def _ids(model):
    return [model.record_for_row(r).record_id for r in range(model.rowCount())]


def test_loads_all_in_file_order(model):
    assert model.rowCount() == 4
    assert model.total_count() == 4
    assert _ids(model) == [1, 2, 3, 4]


def test_level_filter(model):
    model.set_level("Error")
    assert _ids(model) == [2]
    model.set_level("")
    assert model.rowCount() == 4


def test_provider_filter(model):
    model.set_provider("SCM")
    assert sorted(_ids(model)) == [1, 3]


def test_event_id_filter(model):
    model.set_event_id(7036)
    assert sorted(_ids(model)) == [1, 3]
    model.set_event_id(9999)
    assert model.rowCount() == 0


def test_text_filter_matches_provider(model):
    model.set_text("security")
    assert _ids(model) == [4]


def test_time_range_filter(model):
    model.set_time_range(datetime(2026, 1, 2), datetime(2026, 1, 3, 23, 59))
    assert sorted(_ids(model)) == [2, 3]


def test_combined_filters_are_anded(model):
    model.set_provider("SCM")
    model.set_event_id(7036)
    model.set_level("Warning")
    assert _ids(model) == [3]


def test_sort_by_time(model):
    model.sort(1, Qt.SortOrder.DescendingOrder)
    assert _ids(model) == [4, 3, 2, 1]
    model.sort(1, Qt.SortOrder.AscendingOrder)
    assert _ids(model) == [1, 2, 3, 4]


def test_sort_by_event_id(model):
    model.sort(3, Qt.SortOrder.AscendingOrder)
    # event_ids: 1000, 4624, 7036, 7036  -> records 2, 4, then 1/3 (id tiebreak)
    assert _ids(model) == [2, 4, 1, 3]


def test_filter_then_sort(model):
    model.set_provider("SCM")
    model.sort(1, Qt.SortOrder.DescendingOrder)
    assert _ids(model) == [3, 1]


def test_clear_resets_everything(model):
    model.set_level("Error")
    model.clear()
    assert model.rowCount() == 0
    assert model.total_count() == 0
