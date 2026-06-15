"""Parsing layer: .evtx file -> EventRecord objects.

This module is deliberately free of any Qt/GUI dependency so it can be unit
tested and reused on its own. It wraps python-evtx, which yields each record as
an XML string, and extracts the fields we care about into a plain dataclass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterator
import xml.etree.ElementTree as ET

from evtx import PyEvtxParser

# Every record is namespaced with this URI. Rather than carry it around we strip
# it from each tag (see _localname) so lookups can use plain tag names.
_NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"

# Windows event Level codes -> human label.
_LEVELS = {
    0: "Information",
    1: "Critical",
    2: "Error",
    3: "Warning",
    4: "Information",
    5: "Verbose",
}


def level_name(level: int | None) -> str:
    if level is None:
        return ""
    return _LEVELS.get(level, str(level))


@dataclass
class EventRecord:
    """One event, flattened into the fields the UI needs.

    The fixed System fields become table columns; ``event_data`` (an ordered
    list of name/value pairs) and ``raw_xml`` feed the detail pane.
    """

    record_id: int | None = None
    time_created: datetime | None = None
    event_id: int | None = None
    level: int | None = None
    provider: str = ""
    channel: str = ""
    computer: str = ""
    task: str = ""
    keywords: str = ""
    # Extra System fields shown in the detail pane but not as columns.
    system_extra: dict[str, str] = field(default_factory=dict)
    # EventData / UserData payload, order-preserving.
    event_data: list[tuple[str, str]] = field(default_factory=list)
    raw_xml: str = ""

    @property
    def level_label(self) -> str:
        return level_name(self.level)

    @property
    def time_str(self) -> str:
        if self.time_created is None:
            return ""
        return self.time_created.strftime("%Y-%m-%d %H:%M:%S")

    def search_blob(self) -> str:
        """Lowercased concatenation of fields for free-text filtering."""
        parts = [
            self.time_str,
            str(self.event_id or ""),
            self.level_label,
            self.provider,
            self.channel,
            self.computer,
            self.task,
            self.keywords,
        ]
        parts.extend(f"{k} {v}" for k, v in self.event_data)
        return "\n".join(parts).lower()


def _localname(tag: str) -> str:
    """Strip the XML namespace prefix from a tag."""
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _parse_time(value: str | None) -> datetime | None:
    """Parse a SystemTime string into a naive-UTC datetime.

    The evtx backend renders SystemTime as ISO 8601, e.g.
    "2026-04-29T06:49:54.485740Z". We normalise everything to naive UTC so the
    values compare cleanly against the (naive) datetimes produced by the GUI's
    QDateTimeEdit time-range filter and sort consistently.
    """
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _text(elem: ET.Element | None) -> str:
    if elem is None or elem.text is None:
        return ""
    return elem.text.strip()


def record_from_xml(xml: str) -> EventRecord:
    """Build an EventRecord from a single record's XML string."""
    rec = EventRecord(raw_xml=xml)
    try:
        # Parse as bytes: the XML carries an encoding declaration, which
        # ElementTree refuses to read from a str on some Python versions.
        root = ET.fromstring(xml.encode("utf-8"))
    except ET.ParseError:
        return rec  # keep raw_xml; leave fields blank so the row still appears

    system = root.find(f"{_NS}System")
    if system is not None:
        for child in system:
            name = _localname(child.tag)
            if name == "Provider":
                rec.provider = child.get("Name", "") or child.get(
                    "EventSourceName", ""
                )
            elif name == "EventID":
                txt = _text(child)
                rec.event_id = int(txt) if txt.isdigit() else None
            elif name == "Level":
                txt = _text(child)
                rec.level = int(txt) if txt.isdigit() else None
            elif name == "TimeCreated":
                rec.time_created = _parse_time(child.get("SystemTime"))
            elif name == "EventRecordID":
                txt = _text(child)
                rec.record_id = int(txt) if txt.isdigit() else None
            elif name == "Channel":
                rec.channel = _text(child)
            elif name == "Computer":
                rec.computer = _text(child)
            elif name == "Task":
                rec.task = _text(child)
            elif name == "Keywords":
                rec.keywords = _text(child)
            else:
                # Version, Opcode, Correlation, Execution, Security, ...
                detail = _text(child)
                attrs = " ".join(f'{k}="{v}"' for k, v in child.attrib.items() if v)
                value = detail or attrs
                if value:
                    rec.system_extra[name] = value

    rec.event_data = _extract_payload(root)
    return rec


def _extract_payload(root: ET.Element) -> list[tuple[str, str]]:
    """Pull EventData/UserData into ordered (name, value) pairs."""
    pairs: list[tuple[str, str]] = []

    event_data = root.find(f"{_NS}EventData")
    if event_data is not None:
        unnamed_idx = 0
        for data in event_data:
            tag = _localname(data.tag)
            if tag == "Data":
                name = data.get("Name")
                if not name:
                    name = f"Data[{unnamed_idx}]"
                    unnamed_idx += 1
                pairs.append((name, _text(data)))
            elif tag == "Binary":
                txt = _text(data)
                if txt:
                    pairs.append(("Binary", txt))

    user_data = root.find(f"{_NS}UserData")
    if user_data is not None:
        # UserData wraps a provider-specific element; flatten its leaves.
        for container in user_data:
            for leaf in container:
                pairs.append((_localname(leaf.tag), _text(leaf)))
            if len(container) == 0:
                pairs.append((_localname(container.tag), _text(container)))

    return pairs


def iter_records(path: str) -> Iterator[EventRecord]:
    """Yield EventRecords from an .evtx file, skipping unparseable records.

    Uses the Rust-backed ``evtx`` parser, which yields each record as a dict
    with ``data`` (the record XML), ``event_record_id`` and ``timestamp``.
    """
    parser = PyEvtxParser(path)
    for rec in parser.records():
        xml = rec.get("data")
        if not xml:
            continue
        yield record_from_xml(xml)
