"""Tests for the hover-tooltip formatter."""

from datetime import datetime

from wwwalf.detail import record_tooltip_html
from wwwalf.parser import EventRecord


def _rec(**kw):
    base = dict(
        record_id=1,
        event_id=7036,
        level=4,
        provider="SCM",
        time_created=datetime(2026, 1, 1, 10, 0, 0),
        channel="System",
        computer="HOST",
    )
    base.update(kw)
    return EventRecord(**base)


def test_tooltip_includes_header_and_fields():
    rec = _rec(event_data=[("param1", "running")])
    html = record_tooltip_html(rec)
    assert "SCM" in html
    assert "7036" in html
    assert "Information" in html
    assert "param1" in html and "running" in html


def test_tooltip_escapes_html():
    rec = _rec(event_data=[("data", "<script>&'\"")])
    html = record_tooltip_html(rec)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_tooltip_caps_long_values():
    rec = _rec(event_data=[("blob", "x" * 500)])
    html = record_tooltip_html(rec)
    assert "…" in html
    assert "x" * 500 not in html


def test_tooltip_caps_row_count():
    rec = _rec(event_data=[(f"k{i}", str(i)) for i in range(40)])
    html = record_tooltip_html(rec)
    assert "more field" in html


def test_tooltip_handles_no_event_data():
    rec = _rec(event_data=[])
    html = record_tooltip_html(rec)
    assert "no event data" in html
