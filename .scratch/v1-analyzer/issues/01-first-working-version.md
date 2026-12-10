# 01: First working version: import a BoA checking CSV and browse transactions

**What to build:** The owner starts the app with one command and opens it on `localhost`. The app reads `config.yaml` (statements folder, subfolder → account mapping). Clicking re-scan imports Bank of America checking CSV exports from the mapped subfolder into SQLite through the `Ledger` interface, shows an import summary, and lists the transactions in a table that can be downloaded as CSV or Excel. Re-scanning doesn't import the same file twice. This ticket sets up the `Ledger` interface, the thin Streamlit shell and the pytest harness that every later ticket builds on.

**Blocked by:** None (can start immediately).

**Status:** done

- [x] One command starts the app, bound to `localhost` only
- [x] `config.yaml` is loaded and validated; a missing or invalid config shows a clear error
- [x] The database lives at `data/ledger.db`, and `data/` is in `.gitignore`
- [x] `Ledger` has no Streamlit imports; the Streamlit pages only call `Ledger`
- [x] `rescan()` imports BoA checking CSV rows with signed amounts (money out negative, money in positive)
- [x] Files already imported are skipped by content hash (SHA-256), including a renamed copy
- [x] `rescan()` returns an import report (files imported, files skipped, transactions added, warnings), and the UI shows it
- [x] The transactions view (date, account, description, amount) has Download as CSV and Download as Excel buttons that match the table
- [x] pytest tests drive `Ledger` with sample files in a temporary folder and a temporary database: import, sign handling, hash skip, CSV and XLSX export
- [x] The app makes no network calls and has no LLM dependency

## Comments

**2026-12-09 (agent):** Implemented.
- Start: `./run.sh` → http://localhost:8501 (bound to 127.0.0.1; Streamlit usage stats off in `.streamlit/config.toml` and on the command line).
- Code: `src/analyzer/` (`config.py`, `parsers.py`, `ledger.py`, `app.py`). Tests: `tests/test_import.py`, `tests/test_export.py`, `tests/test_config.py` (18 passing, mypy strict clean).
- Decisions to confirm: `config.yaml` is git-ignored like `data/` (it holds personal paths); `config.example.yaml` is the committed template. `ANALYZER_CONFIG` / `ANALYZER_DB` env vars override the paths (used for smoke tests).
- Out of scope here and left to later tickets: `.xlsx` and non-BoA-checking files are skipped with a warning (02), custom mappings (03), duplicate-transaction dropping (04), pending rows (02/04), date ranges (08).
