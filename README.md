# Wwwalf

**Wwwalf** — *What's Wrong With A Log File?*

A native (non-web) desktop GUI for browsing Windows Event Log (`.evtx`) files on
Linux. Built with [PySide6](https://doc.qt.io/qtforpython/) and the Rust-backed
[`evtx`](https://github.com/omerbenamram/evtx) parser. Pure Python to drive, no
browser or web server involved.

## Features

- **Event table** with virtualized rendering — handles large logs (tested on a
  21 MB / ~63k-record system log, parsed in a few seconds) without loading the
  whole UI up front.
- **Background parsing** on a worker thread so the window stays responsive;
  records stream into the table in batches as they are parsed.
- **Friendly detail pane** — grouped System and Event Data fields for the
  selected record (no raw XML wall).
- **Fast filtering & sorting** via an in-memory SQLite index — filters and sorts
  are SQL `WHERE`/`ORDER BY` queries (sub-50 ms on a 63k-record log) rather than
  per-row Python callbacks.
- **Composable filters**, all combined with AND:
  - free-text search across all fields
  - Level (Critical / Error / Warning / Information / Verbose)
  - Source (event provider)
  - Event ID
  - time range (From / To)
- Level color-coding (Error/Warning/Critical rows are tinted).
- Click column headers to sort (time and IDs sort numerically/chronologically).
- **Hover tooltip** — a compact summary of an event's fields appears on row hover.
- A busy progress bar during parsing and a wait cursor during filter/sort, for
  clear feedback on longer operations.

## Requirements

- Python ≥ 3.13
- [uv](https://docs.astral.sh/uv/) for dependency management

## Install & run

```bash
uv sync
uv run wwwalf            # then File → Open…
uv run wwwalf path/to/log.evtx   # or open a file directly
```

## Tests

```bash
uv run pytest
```

## Notes & limitations

- The detail pane shows the **structured** System and EventData fields. It does
  **not** render Windows' fully-formatted human-readable message strings — those
  live in per-provider message DLLs that are not present on Linux. The EventData
  key/value pairs carry the actual content.
- Records that fail to parse are skipped so one bad record won't abort the load.

## Project layout

```
src/wwwalf/
  parser.py       # .evtx -> EventRecord  (Qt-free, unit-tested; swappable backend)
  models.py       # QAbstractTableModel backed by an in-memory SQLite index
  worker.py       # threaded batch parser
  detail.py       # grouped key/value detail pane
  main_window.py  # window, filter toolbar, table, detail wiring
  app.py          # entry point
tests/
  test_parser.py
```
