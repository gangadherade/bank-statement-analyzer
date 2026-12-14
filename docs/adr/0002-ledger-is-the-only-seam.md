# `Ledger` is the only seam; Streamlit is a thin shell

All business logic lives behind one plain-Python `Ledger` class that never imports Streamlit. The pages only call `Ledger` and display the DataFrames it returns. Tests go through `Ledger` alone: they write small statement files, call `rescan()` and commands, and check reports and views. They never call parsers or detectors directly and never read SQLite tables. That keeps the tests valid when internals are rewritten, and keeps Streamlit's rerun model out of the logic.

## Consequences

- The Streamlit pages are not unit tested. They stay thin enough that a headless `AppTest` smoke check is enough.
- Upgrades to an existing database (new columns, one-time markings) happen inside `Ledger` when it opens a database, so the pages never see an old schema.
