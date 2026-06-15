"""Unit tests for the Qt-free parsing layer."""

from datetime import datetime

from evtx_viewer.parser import record_from_xml, level_name

NAMED = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
<System>
<Provider Name="Service Control Manager" EventSourceName="Service Control Manager"></Provider>
<EventID Qualifiers="16384">7036</EventID>
<Version>0</Version><Level>4</Level><Task>0</Task><Opcode>0</Opcode>
<Keywords>0x8080000000000000</Keywords>
<TimeCreated SystemTime="2026-04-29 06:49:54.485741+00:00"></TimeCreated>
<EventRecordID>206117</EventRecordID>
<Execution ProcessID="836" ThreadID="5992"></Execution>
<Channel>System</Channel>
<Computer>HOST.EXAMPLE</Computer>
<Security UserID=""></Security>
</System>
<EventData>
<Data Name="param1">Background Intelligent Transfer Service</Data>
<Data Name="param2">stopped</Data>
<Binary>QgBJAA==</Binary>
</EventData>
</Event>"""

UNNAMED = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
<System>
<Provider Name="nssm"></Provider>
<EventID Qualifiers="16384">1013</EventID>
<Level>2</Level>
<TimeCreated SystemTime="2026-06-08 16:13:02.109661+00:00"></TimeCreated>
<EventRecordID>493200</EventRecordID>
<Channel>Application</Channel>
<Computer>HOST.EXAMPLE</Computer>
</System>
<EventData><Data>first</Data><Data>second</Data></EventData>
</Event>"""


def test_named_eventdata():
    rec = record_from_xml(NAMED)
    assert rec.event_id == 7036
    assert rec.level == 4
    assert rec.level_label == "Information"
    assert rec.provider == "Service Control Manager"
    assert rec.channel == "System"
    assert rec.computer == "HOST.EXAMPLE"
    assert rec.record_id == 206117
    # Stored as naive UTC regardless of the source offset / Z suffix.
    assert rec.time_created == datetime(2026, 4, 29, 6, 49, 54, 485741)
    assert ("param1", "Background Intelligent Transfer Service") in rec.event_data
    assert ("param2", "stopped") in rec.event_data
    assert ("Binary", "QgBJAA==") in rec.event_data
    # Execution/Version/Opcode land in system_extra, not as columns.
    assert "Execution" in rec.system_extra


def test_unnamed_eventdata_gets_indexed():
    rec = record_from_xml(UNNAMED)
    assert rec.event_id == 1013
    assert rec.level_label == "Error"
    assert rec.provider == "nssm"
    assert ("Data[0]", "first") in rec.event_data
    assert ("Data[1]", "second") in rec.event_data


def test_search_blob_is_lowercase_and_matches():
    rec = record_from_xml(NAMED)
    blob = rec.search_blob()
    assert blob == blob.lower()
    assert "background intelligent transfer service" in blob
    assert "7036" in blob


def test_bad_xml_keeps_raw_and_blank_fields():
    rec = record_from_xml("<not-valid-xml")
    assert rec.raw_xml == "<not-valid-xml"
    assert rec.event_id is None
    assert rec.provider == ""


RUST_STYLE = """<?xml version="1.0" encoding="utf-8"?>
<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">
  <System>
    <Provider Name="Microsoft-Windows-Kernel-General"></Provider>
    <EventID>16</EventID>
    <Level>4</Level>
    <TimeCreated SystemTime="2026-04-29T06:49:54.485741Z"></TimeCreated>
    <EventRecordID>42</EventRecordID>
    <Channel>System</Channel>
    <Computer>HOST.EXAMPLE</Computer>
  </System>
  <EventData>
    <Data Name="key">value</Data>
  </EventData>
</Event>"""


def test_rust_backend_xml_shape():
    # XML declaration + Z timestamp + pretty-printed whitespace.
    rec = record_from_xml(RUST_STYLE)
    assert rec.event_id == 16
    assert rec.provider == "Microsoft-Windows-Kernel-General"
    assert rec.record_id == 42
    assert rec.time_created == datetime(2026, 4, 29, 6, 49, 54, 485741)
    assert rec.time_created.tzinfo is None  # normalised to naive UTC
    assert ("key", "value") in rec.event_data


def test_level_name():
    assert level_name(1) == "Critical"
    assert level_name(3) == "Warning"
    assert level_name(None) == ""
    assert level_name(99) == "99"
