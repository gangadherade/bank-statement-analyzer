"""`Ledger`: the one interface the UI and the tests talk to. No Streamlit here."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import sqlite3
import zipfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from .config import Account, Config
from .parsers import ParsedRow, UnrecognizedFormat, parse_table

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    subfolder TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    bank      TEXT NOT NULL,
    type      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS imported_files (
    sha256      TEXT PRIMARY KEY,
    path        TEXT NOT NULL,
    imported_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transactions (
    id           INTEGER PRIMARY KEY,
    account      TEXT NOT NULL REFERENCES accounts(subfolder),
    date         TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    description  TEXT NOT NULL,
    source_file  TEXT NOT NULL REFERENCES imported_files(sha256)
);
"""

TRANSACTION_COLUMNS = ["date", "account", "description", "amount"]


@dataclass(frozen=True)
class SkippedFile:
    path: str  # relative to statements_dir
    reason: str


@dataclass
class ImportReport:
    files_imported: list[str] = field(default_factory=list)
    files_skipped: list[SkippedFile] = field(default_factory=list)
    transactions_added: int = 0
    warnings: list[str] = field(default_factory=list)


class Ledger:
    def __init__(self, config: Config, db_path: Path | str) -> None:
        self._config = config
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db, db:
            db.executescript(SCHEMA)
            db.executemany(
                "INSERT INTO accounts (subfolder, name, bank, type) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(subfolder) DO UPDATE SET"
                " name = excluded.name, bank = excluded.bank, type = excluded.type",
                [(a.subfolder, a.name, a.bank, a.type) for a in config.accounts.values()],
            )

    # ---- import -------------------------------------------------------------

    def rescan(self) -> ImportReport:
        report = ImportReport()
        root = self._config.statements_dir
        if not root.is_dir():
            report.warnings.append(f"Statements folder not found: {root}")
            return report

        for subfolder in self._config.accounts:
            if not (root / subfolder).is_dir():
                report.warnings.append(f"Folder for account '{subfolder}' not found in {root}")
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and not entry.name.startswith(".") and (
                entry.name not in self._config.accounts
            ):
                report.warnings.append(
                    f"Folder '{entry.name}' is not mapped to an account in config.yaml; skipped"
                )

        with self._db() as db:
            known = {row[0] for row in db.execute("SELECT sha256 FROM imported_files")}
            for account in self._config.accounts.values():
                folder = root / account.subfolder
                if not folder.is_dir():
                    continue
                for path in sorted(p for p in folder.iterdir() if p.is_file()):
                    if path.name.startswith("."):
                        continue
                    self._import_file(db, account, path, known, report)
        return report

    def _import_file(
        self,
        db: sqlite3.Connection,
        account: Account,
        path: Path,
        known: set[str],
        report: ImportReport,
    ) -> None:
        rel = str(path.relative_to(self._config.statements_dir))

        def skip(reason: str, warn: bool) -> None:
            report.files_skipped.append(SkippedFile(rel, reason))
            if warn:
                report.warnings.append(f"{rel}: {reason}")

        reader = READERS.get(path.suffix.lower())
        if reader is None:
            skip("unsupported file type (only .csv and .xlsx are imported)", warn=True)
            return
        content = path.read_bytes()
        sha = hashlib.sha256(content).hexdigest()
        if sha in known:
            skip("already imported", warn=False)
            return
        try:
            rows = parse_table(reader(content))
        except (UnrecognizedFormat, UnicodeDecodeError, InvalidFileException, zipfile.BadZipFile) as exc:
            skip(f"unrecognized format ({exc})", warn=True)
            return

        self._store(db, account, rel, sha, rows)
        known.add(sha)
        report.files_imported.append(rel)
        report.transactions_added += len(rows)

    @staticmethod
    def _store(
        db: sqlite3.Connection, account: Account, rel: str, sha: str, rows: list[ParsedRow]
    ) -> None:
        with db:  # one SQLite transaction per file
            db.execute(
                "INSERT INTO imported_files (sha256, path, imported_at) VALUES (?, ?, ?)",
                (sha, rel, dt.datetime.now().isoformat(timespec="seconds")),
            )
            db.executemany(
                "INSERT INTO transactions (account, date, amount_cents, description, source_file)"
                " VALUES (?, ?, ?, ?, ?)",
                [
                    (account.subfolder, r.date.isoformat(), r.amount_cents, r.description, sha)
                    for r in rows
                ],
            )

    # ---- queries ------------------------------------------------------------

    def transactions(self) -> pd.DataFrame:
        """All transactions, newest first: date, account, description, amount."""
        with self._db() as db:
            rows = db.execute(
                "SELECT t.date, a.name, t.description, t.amount_cents"
                " FROM transactions t JOIN accounts a ON a.subfolder = t.account"
                " ORDER BY t.date DESC, t.id ASC"
            ).fetchall()
        return pd.DataFrame(
            [
                (dt.date.fromisoformat(d), acct, desc, cents / 100)
                for d, acct, desc, cents in rows
            ],
            columns=TRANSACTION_COLUMNS,
        )

    # ---- export -------------------------------------------------------------

    @staticmethod
    def to_csv(view: pd.DataFrame) -> bytes:
        return view.to_csv(index=False).encode("utf-8")

    @staticmethod
    def to_xlsx(view: pd.DataFrame) -> bytes:
        buf = io.BytesIO()
        view.to_excel(buf, index=False, engine="openpyxl")
        return buf.getvalue()

    # ---- internals ----------------------------------------------------------

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._db_path)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db


def _read_csv(content: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))


def _read_xlsx(content: bytes) -> list[list[str]]:
    """The first sheet as text cells, written the way the bank's CSV writes them,
    so one parser handles both."""
    book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        return [[_cell_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
    finally:
        book.close()


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime | dt.date):
        return value.strftime("%m/%d/%Y")
    return str(value)


READERS = {".csv": _read_csv, ".xlsx": _read_xlsx}
