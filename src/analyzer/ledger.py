"""`Ledger`: the one interface the UI and the tests talk to. No Streamlit here."""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .categorize import (
    CLEANUP_VERSION,
    SEPARATOR,
    STARTER_PATH,
    UNCATEGORIZED,
    Rule,
    canonical,
    category_path,
    clean_merchant,
    load_starter,
    match,
)
from .config import Account, Config
from .dates import DateRange, months_between
from .parsers import (
    SUPPORTED_SUFFIXES,
    MappingMismatch,
    ParsedRow,
    UnrecognizedFormat,
    parse_file,
)
from .subscriptions import Charge, Subscription, detect
from .transfers import KIND_LABELS, Candidate, find_pairs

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
    source_file  TEXT NOT NULL REFERENCES imported_files(sha256),
    merchant     TEXT NOT NULL DEFAULT '',  -- cleaned-up name from the description
    category_id  INTEGER REFERENCES categories(id)  -- NULL is Uncategorized
);
CREATE TABLE IF NOT EXISTS categories (
    id        INTEGER PRIMARY KEY,
    parent_id INTEGER REFERENCES categories(id),  -- NULL for a top-level group
    name      TEXT NOT NULL,
    -- 1 on a group whose transactions are never income or spend ("Not income");
    -- it covers the group's subcategories. Read from the group, never by name.
    not_income INTEGER NOT NULL DEFAULT 0 CHECK (not_income IN (0, 1)),
    -- 1 on a group for money moved between the owner's own accounts
    -- ("Transfer"): never income or spend. Read from the group, like not_income.
    transfer   INTEGER NOT NULL DEFAULT 0 CHECK (transfer IN (0, 1)),
    UNIQUE (parent_id, name)
);
CREATE UNIQUE INDEX IF NOT EXISTS categories_top_level_name
    ON categories(name) WHERE parent_id IS NULL;
CREATE TABLE IF NOT EXISTS rules (
    id          INTEGER PRIMARY KEY,
    pattern     TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    source      TEXT NOT NULL CHECK (source IN ('starter', 'learned'))
);
-- One learned rule per merchant: a new correction replaces the old rule.
CREATE UNIQUE INDEX IF NOT EXISTS rules_learned_pattern
    ON rules(pattern) WHERE source = 'learned';
-- Merchants the owner says aren't subscriptions (ticket 12). Never touched by
-- a re-scan, so a dismissal is remembered.
CREATE TABLE IF NOT EXISTS dismissed_subscriptions (
    merchant     TEXT PRIMARY KEY,  -- cleaned-up name, as in transactions.merchant
    dismissed_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- Detected transfers (ticket 10): a money-out and a money-in transaction that
-- are one transfer, so neither counts as spend or income. The UNIQUE columns
-- keep each transaction in at most one pair (a transaction can only be on
-- one side, by its sign). Pairs are found once and never recomputed.
CREATE TABLE IF NOT EXISTS transfer_pairs (
    id       INTEGER PRIMARY KEY,
    kind     TEXT NOT NULL CHECK (kind IN ('payoff', 'own_account')),
    out_id   INTEGER NOT NULL UNIQUE REFERENCES transactions(id),
    in_id    INTEGER NOT NULL UNIQUE REFERENCES transactions(id),
    found_at TEXT NOT NULL
);
-- Pairs the owner undid (ticket 11). That exact combination is never paired
-- again; each side can still pair with a different partner.
CREATE TABLE IF NOT EXISTS undone_transfer_pairs (
    out_id    INTEGER NOT NULL REFERENCES transactions(id),
    in_id     INTEGER NOT NULL REFERENCES transactions(id),
    kind      TEXT NOT NULL,
    undone_at TEXT NOT NULL,
    PRIMARY KEY (out_id, in_id)
);
"""

# Columns a database from before categories (tickets 01-04) is missing.
ADDED_COLUMNS = {
    "merchant": "ALTER TABLE transactions ADD COLUMN merchant TEXT NOT NULL DEFAULT ''",
    "category_id": "ALTER TABLE transactions ADD COLUMN category_id INTEGER"
    " REFERENCES categories(id)",
}
# The "Not income" marker, which a database from before ticket 09 is missing.
NOT_INCOME_COLUMN = (
    "ALTER TABLE categories ADD COLUMN not_income INTEGER NOT NULL DEFAULT 0"
    " CHECK (not_income IN (0, 1))"
)
# The starter group an upgraded database marks, by name, once.
NOT_INCOME_GROUP = "Not income"
# The Transfer marker, which a database from before ticket 11 is missing.
TRANSFER_COLUMN = (
    "ALTER TABLE categories ADD COLUMN transfer INTEGER NOT NULL DEFAULT 0"
    " CHECK (transfer IN (0, 1))"
)
TRANSFER_GROUP = "Transfer"  # the starter group an upgraded database marks, once

TRANSACTION_COLUMNS = ["date", "account", "merchant", "category", "description", "amount"]
TOP_MERCHANT_COLUMNS = ["rank", "merchant", "transactions", "spend"]
INCOME_VS_EXPENSE_COLUMNS = ["month", "income", "expense", "net"]
TOTAL_ROW = "Total"
TRANSFER_COLUMNS = [
    "kind",
    "amount",
    "out date",
    "out account",
    "out description",
    "in date",
    "in account",
    "in description",
    "days apart",
]
RULE_COLUMNS = ["pattern", "category", "source"]
SUBSCRIPTION_COLUMNS = [
    "merchant",
    "cadence",
    "charges",
    "last charge",
    "latest amount",
    "next expected",
    "annualized cost",
]

_CATEGORY_PATH_SQL = (
    "CASE WHEN c.id IS NULL THEN ?"
    " WHEN p.id IS NULL THEN c.name"
    " ELSE p.name || ' › ' || c.name END"
)


# `t` is one side of a detected transfer pair (ticket 10).
_PAIRED_SQL = (
    "t.id IN (SELECT out_id FROM transfer_pairs UNION ALL SELECT in_id FROM transfer_pairs)"
)

# The review queue: Uncategorized, and not one side of a detected transfer.
_IN_REVIEW_QUEUE_SQL = f"t.category_id IS NULL AND NOT {_PAIRED_SQL}"

# Transactions that count towards spend and income: not in a group marked
# "Not income" or "Transfer" (`categories.not_income` / `.transfer`, read from
# the group so they cover its subcategories and survive a rename), and not in
# a detected transfer pair, whatever their category.
_COUNTED_SQL = (
    "COALESCE(p.not_income, c.not_income, 0) = 0"
    " AND COALESCE(p.transfer, c.transfer, 0) = 0"
    f" AND NOT {_PAIRED_SQL}"
)

# What counts as spend, in one place so income (09) and transfer detection
# (10) can extend it. Spend is money out as a positive number:
# - Card accounts: every transaction. Purchases are spend; credits (returns,
#   merchant refunds, cashback) are negative spend in the category their
#   merchant matched, so a purchase and its return net to zero.
# - Checking accounts: outflows only. Deposits are income (`_INCOME_SQL`),
#   never negative spend.
# - Never a detected transfer pair, the Transfer category or a "Not income"
#   group, either direction: transfers are neither income nor expense, and a
#   "Not income" deposit (reimbursement, tax refund, refund) has no spending
#   category to credit.
# - A card payment that didn't pair (for example to a card that isn't
#   configured) stays spend, Uncategorized unless a rule matched it.
_SPEND_SQL = f"(a.type = 'credit_card' OR t.amount_cents < 0) AND {_COUNTED_SQL}"

# What counts as income: any deposit (positive amount) into a checking
# account, personal or business, unless it is in a "Not income" group,
# Transfer, or a detected transfer pair (so a move between the owner's own
# checking accounts is not income). Card credits are never income; they are
# negative spend.
_INCOME_SQL = f"a.type = 'checking' AND t.amount_cents > 0 AND {_COUNTED_SQL}"
_TRANSACTION_JOINS = (
    " FROM transactions t"
    " JOIN accounts a ON a.subfolder = t.account"
    " LEFT JOIN categories c ON c.id = t.category_id"
    " LEFT JOIN categories p ON p.id = c.parent_id"
)


def _range_sql(date_range: DateRange | None, column: str = "t.date") -> tuple[str, list[str]]:
    """A condition on `column` limiting it to `date_range`, with its parameters."""
    conditions, params = ["1"], []
    if date_range is not None and date_range.start is not None:
        conditions.append(f"{column} >= ?")
        params.append(date_range.start.isoformat())
    if date_range is not None and date_range.end is not None:
        conditions.append(f"{column} <= ?")
        params.append(date_range.end.isoformat())
    return " AND ".join(conditions), params


def _has_charge_in(subscription: Subscription, date_range: DateRange | None) -> bool:
    """Whether any charge of the subscription's series falls in `date_range`."""
    if date_range is None:
        return True
    return any(
        (date_range.start is None or date_range.start <= c.date)
        and (date_range.end is None or c.date <= date_range.end)
        for c in subscription.charges
    )


def _category_name(name: str) -> str:
    """A category name, trimmed. Raises `ValueError` if it is empty or holds
    the `›` that separates a group from its subcategory in a path."""
    name = " ".join(name.split())
    if not name:
        raise ValueError("A category name can't be empty")
    if SEPARATOR.strip() in name:
        raise ValueError(f"A category name can't contain {SEPARATOR.strip()!r}")
    return name


def _rule_pattern(pattern: str) -> str:
    """A rule pattern as stored: upper case, single spaces, like the cleaned-up
    merchant names it is matched against. Raises `ValueError` if empty."""
    pattern = " ".join(pattern.upper().split())
    if not pattern:
        raise ValueError("A rule pattern can't be empty")
    return pattern


@dataclass(frozen=True)
class CategoryUsage:
    """What deleting a category affects. Counts include its subcategories'."""

    subcategories: int
    transactions: int  # moved to Uncategorized
    rules: int  # deleted


@dataclass(frozen=True)
class SkippedFile:
    path: str  # relative to statements_dir
    reason: str


@dataclass
class ImportReport:
    files_imported: list[str] = field(default_factory=list)
    files_skipped: list[SkippedFile] = field(default_factory=list)
    transactions_added: int = 0
    duplicates_dropped: int = 0  # already in the ledger from an overlapping statement
    transfers_paired: int = 0  # new transfer pairs found after the import
    warnings: list[str] = field(default_factory=list)


class Ledger:
    def __init__(
        self, config: Config, db_path: Path | str, starter_path: Path | str = STARTER_PATH
    ) -> None:
        self._config = config
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db, db:
            # A database from before ticket 10 already holds transactions:
            # pair them here, once, so its totals are right before any rescan.
            before_transfers = not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'transfer_pairs'"
            ).fetchone()
            self._create_or_upgrade(db)
            self._seed_starter_once(db, Path(starter_path))
            self._reclean_merchants(db)
            db.executemany(
                "INSERT INTO accounts (subfolder, name, bank, type) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(subfolder) DO UPDATE SET"
                " name = excluded.name, bank = excluded.bank, type = excluded.type",
                [(a.subfolder, a.name, a.bank, a.type) for a in config.accounts.values()],
            )
            if before_transfers:
                self._pair_transfers(db)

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
            with db:
                report.transfers_paired = self._pair_transfers(db)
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

        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            skip("unsupported file type (only .csv and .xlsx are imported)", warn=True)
            return
        content = path.read_bytes()
        sha = hashlib.sha256(content).hexdigest()
        if sha in known:
            skip("already imported", warn=False)
            return
        try:
            parsed = parse_file(path.suffix, content, account.columns)
        except MappingMismatch as exc:
            skip(
                f"doesn't fit the column mapping for '{account.subfolder}' in config.yaml"
                f" ({exc})",
                warn=True,
            )
            return
        except UnrecognizedFormat as exc:
            hint = (
                ""
                if account.columns
                else f"; add a column mapping for '{account.subfolder}' in config.yaml"
            )
            skip(f"unrecognized format ({exc}){hint}", warn=True)
            return
        fmt = parsed.format
        if fmt is not None and (fmt.bank, fmt.account_type) != (account.bank, account.type):
            skip(
                f"looks like a {fmt.bank} {fmt.account_type} export, but folder"
                f" '{account.subfolder}' is configured as {account.bank} {account.type}",
                warn=True,
            )
            return
        rows, dropped = self._drop_duplicates(db, account, parsed.rows)

        self._store(db, account, rel, sha, rows, self._rules(db))
        known.add(sha)
        report.files_imported.append(rel)
        report.transactions_added += len(rows)
        report.duplicates_dropped += dropped

    @staticmethod
    def _drop_duplicates(
        db: sqlite3.Connection, account: Account, rows: list[ParsedRow]
    ) -> tuple[list[ParsedRow], int]:
        """Drop rows already in the ledger from an overlapping statement, matched
        on account, date, amount and description. Matching counts copies: a file
        with two identical coffees, overlapping a file with one, adds one more,
        so real repeat purchases within a statement are kept."""
        if not rows:
            return rows, 0
        dates = sorted({r.date.isoformat() for r in rows})
        stored = Counter(
            db.execute(
                "SELECT date, amount_cents, description FROM transactions"
                " WHERE account = ? AND date BETWEEN ? AND ?",
                (account.subfolder, dates[0], dates[-1]),
            ).fetchall()
        )
        kept: list[ParsedRow] = []
        for row in rows:
            key = (row.date.isoformat(), row.amount_cents, row.description)
            if stored[key] > 0:
                stored[key] -= 1
            else:
                kept.append(row)
        return kept, len(rows) - len(kept)

    @staticmethod
    def _store(
        db: sqlite3.Connection,
        account: Account,
        rel: str,
        sha: str,
        rows: list[ParsedRow],
        rules: list[Rule],
    ) -> None:
        with db:  # one SQLite transaction per file
            db.execute(
                "INSERT INTO imported_files (sha256, path, imported_at) VALUES (?, ?, ?)",
                (sha, rel, dt.datetime.now().isoformat(timespec="seconds")),
            )
            stored = []
            for r in rows:
                merchant = clean_merchant(r.description)
                stored.append(
                    (
                        account.subfolder,
                        r.date.isoformat(),
                        r.amount_cents,
                        r.description,
                        sha,
                        merchant,
                        match(merchant, rules),
                    )
                )
            db.executemany(
                "INSERT INTO transactions"
                " (account, date, amount_cents, description, source_file, merchant, category_id)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                stored,
            )

    def _pair_transfers(self, db: sqlite3.Connection) -> int:
        """Pair the transactions not yet in a pair, from this scan and earlier
        ones, and store the new pairs (see `transfers.find_pairs`). Existing
        pairs are kept as they are. Only accounts in config.yaml take part,
        with their type from there. Returns the number of new pairs.

        Pairs the owner undid (`undone_transfer_pairs`) are never made again;
        their transactions can still pair with a different partner."""
        types = {a.subfolder: a.type for a in self._config.accounts.values()}
        if not types:
            return 0
        marks = ", ".join("?" for _ in types)
        rows = db.execute(
            "SELECT t.id, t.account, t.date, t.amount_cents, t.description"
            f" FROM transactions t WHERE t.account IN ({marks}) AND NOT {_PAIRED_SQL}",
            list(types),
        ).fetchall()
        undone = set(db.execute("SELECT out_id, in_id FROM undone_transfer_pairs").fetchall())
        pairs = find_pairs(
            (
                Candidate(
                    txn_id, account, types[account], dt.date.fromisoformat(date), cents, desc
                )
                for txn_id, account, date, cents, desc in rows
            ),
            undone,
        )
        found_at = dt.datetime.now().isoformat(timespec="seconds")
        db.executemany(
            "INSERT INTO transfer_pairs (kind, out_id, in_id, found_at) VALUES (?, ?, ?, ?)",
            [(p.kind, p.out_id, p.in_id, found_at) for p in pairs],
        )
        return len(pairs)

    # ---- queries ------------------------------------------------------------

    def transactions(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Transactions in `date_range` (default all), newest first: date,
        account, merchant, category, description, amount. The index, named
        `id`, is each transaction's id, for `set_category`; exports leave it out."""
        return self._transactions_where("1", date_range)

    def review_queue(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Uncategorized transactions in `date_range` (default all), newest
        first, in the same columns as `transactions()`. Detected transfers are
        left out: they need no category, as they count as neither income nor
        expense. Undoing a pair brings its uncategorized sides back."""
        return self._transactions_where(_IN_REVIEW_QUEUE_SQL, date_range)

    def uncategorized_count(self, date_range: DateRange | None = None) -> int:
        """How many transactions are in the review queue for `date_range`."""
        in_range, params = _range_sql(date_range)
        with self._db() as db:
            (count,) = db.execute(
                f"SELECT COUNT(*) FROM transactions t WHERE {_IN_REVIEW_QUEUE_SQL} AND {in_range}",
                params,
            ).fetchone()
        return int(count)

    def spend_by_category(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Spend (see `_SPEND_SQL`) per category and month in `date_range`
        (default all): a `category` column, one `YYYY-MM` column for every
        month the range spans, and a `total`. One row per category with any
        spend transactions, largest total first. Amounts in dollars."""
        rows = self._spend_rows(date_range)
        start = date_range.start if date_range and date_range.start else None
        end = date_range.end if date_range and date_range.end else None
        if rows:
            start = start or min(d for d, _, _, _ in rows)
            end = end or max(d for d, _, _, _ in rows)
        months = months_between(start, end) if start and end else []
        cents: dict[str, dict[str, int]] = {}
        for date, category, _, spend in rows:
            by_month = cents.setdefault(category, dict.fromkeys(months, 0))
            by_month[f"{date:%Y-%m}"] += spend
        table = [
            (category, *(by_month[m] / 100 for m in months), sum(by_month.values()) / 100)
            for category, by_month in sorted(
                cents.items(), key=lambda item: (-sum(item[1].values()), item[0].casefold())
            )
        ]
        return pd.DataFrame(table, columns=["category", *months, "total"])

    def top_merchants(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Cleaned-up merchants ranked by total spend (see `_SPEND_SQL`) in
        `date_range` (default all), largest first: rank, merchant, number of
        transactions, spend in dollars. Ties are in merchant order."""
        totals: dict[str, int] = {}
        counts: Counter[str] = Counter()
        for _, _, merchant, spend in self._spend_rows(date_range):
            totals[merchant] = totals.get(merchant, 0) + spend
            counts[merchant] += 1
        ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))
        return pd.DataFrame(
            [
                (rank, merchant, counts[merchant], spend / 100)
                for rank, (merchant, spend) in enumerate(ranked, start=1)
            ],
            columns=TOP_MERCHANT_COLUMNS,
        )

    def income_vs_expense(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Income (see `_INCOME_SQL`), expense and net per month in
        `date_range` (default all), oldest first, then a `Total` row for the
        whole range. Columns: month (`YYYY-MM`, or `Total`), income, expense,
        net, in dollars. Expense is spend (see `_SPEND_SQL`), so it equals the
        spend by category total for the same range. Every month the range
        spans has a row (for open ends, the months with income or spend)."""
        income_rows = self._income_rows(date_range)
        spend_rows = self._spend_rows(date_range)
        dates = [d for d, _ in income_rows] + [d for d, _, _, _ in spend_rows]
        start = date_range.start if date_range and date_range.start else None
        end = date_range.end if date_range and date_range.end else None
        if dates:
            start = start or min(dates)
            end = end or max(dates)
        months = months_between(start, end) if start and end else []
        income = dict.fromkeys(months, 0)
        expense = dict.fromkeys(months, 0)
        for date, cents in income_rows:
            income[f"{date:%Y-%m}"] += cents
        for date, _, _, cents in spend_rows:
            expense[f"{date:%Y-%m}"] += cents
        rows = [(m, income[m], expense[m]) for m in months]
        rows.append((TOTAL_ROW, sum(income.values()), sum(expense.values())))
        return pd.DataFrame(
            [(m, i / 100, e / 100, (i - e) / 100) for m, i, e in rows],
            columns=INCOME_VS_EXPENSE_COLUMNS,
        )

    def _income_rows(self, date_range: DateRange | None) -> list[tuple[dt.date, int]]:
        """(date, income in cents) for every income transaction in `date_range`."""
        in_range, params = _range_sql(date_range)
        with self._db() as db:
            rows = db.execute(
                f"SELECT t.date, t.amount_cents{_TRANSACTION_JOINS}"
                f" WHERE {_INCOME_SQL} AND {in_range}",
                params,
            ).fetchall()
        return [(dt.date.fromisoformat(d), cents) for d, cents in rows]

    def _spend_rows(self, date_range: DateRange | None) -> list[tuple[dt.date, str, str, int]]:
        """(date, category path, merchant, spend in cents) for every spend
        transaction in `date_range`."""
        in_range, params = _range_sql(date_range)
        with self._db() as db:
            rows = db.execute(
                f"SELECT t.date, {_CATEGORY_PATH_SQL}, t.merchant, -t.amount_cents"
                f"{_TRANSACTION_JOINS} WHERE {_SPEND_SQL} AND {in_range}",
                (UNCATEGORIZED, *params),
            ).fetchall()
        return [(dt.date.fromisoformat(d), cat, merchant, spend) for d, cat, merchant, spend in rows]

    def detected_transfers(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Detected transfer pairs with either side in `date_range` (default
        all), newest money-out date first: kind (`Card payoff` or `Own-account
        move`), amount (positive, in dollars), the date, account name and
        description of the money-out and the money-in side, and the days
        between them. The index, named `id`, is each pair's id; exports leave
        it out."""
        out_range, out_params = _range_sql(date_range, "o.date")
        in_range, in_params = _range_sql(date_range, "i.date")
        with self._db() as db:
            rows = db.execute(
                "SELECT tp.id, tp.kind, i.amount_cents,"
                " o.date, oa.name, o.description, i.date, ia.name, i.description"
                " FROM transfer_pairs tp"
                " JOIN transactions o ON o.id = tp.out_id"
                " JOIN accounts oa ON oa.subfolder = o.account"
                " JOIN transactions i ON i.id = tp.in_id"
                " JOIN accounts ia ON ia.subfolder = i.account"
                f" WHERE ({out_range}) OR ({in_range})"
                " ORDER BY o.date DESC, tp.id",
                (*out_params, *in_params),
            ).fetchall()
        table = []
        for _, kind, cents, out_date, out_acct, out_desc, in_date, in_acct, in_desc in rows:
            out_day, in_day = dt.date.fromisoformat(out_date), dt.date.fromisoformat(in_date)
            table.append(
                (
                    KIND_LABELS.get(kind, kind),
                    cents / 100,
                    out_day,
                    out_acct,
                    out_desc,
                    in_day,
                    in_acct,
                    in_desc,
                    abs((in_day - out_day).days),
                )
            )
        return pd.DataFrame(
            table,
            columns=TRANSFER_COLUMNS,
            index=pd.Index([row[0] for row in rows], name="id", dtype="int64"),
        )

    def undo_transfer(self, pair_id: int) -> None:
        """Undo a detected transfer pair: both transactions count as normal
        income or expense again, and the pair is remembered so later re-scans
        never make it again. Raises `ValueError` for an unknown pair id."""
        with self._db() as db, db:
            row = db.execute(
                "SELECT out_id, in_id, kind FROM transfer_pairs WHERE id = ?", (pair_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"No detected transfer with id {pair_id}")
            db.execute(
                "INSERT OR IGNORE INTO undone_transfer_pairs (out_id, in_id, kind, undone_at)"
                " VALUES (?, ?, ?, ?)",
                (*row, dt.datetime.now().isoformat(timespec="seconds")),
            )
            db.execute("DELETE FROM transfer_pairs WHERE id = ?", (pair_id,))

    def categories(self) -> list[str]:
        """Every category as a path such as `Food › Groceries`, each group
        followed by its subcategories, in alphabetical order."""
        with self._db() as db:
            rows = db.execute(
                "SELECT COALESCE(p.name, c.name), CASE WHEN p.id IS NULL THEN NULL ELSE c.name END"
                " FROM categories c LEFT JOIN categories p ON p.id = c.parent_id"
            ).fetchall()
        def order(row: tuple[str, str | None]) -> tuple[str, bool, str]:
            group, name = row
            return (group.casefold(), name is not None, (name or "").casefold())

        return [category_path(group, name) for group, name in sorted(rows, key=order)]

    def _transactions_where(
        self, condition: str, date_range: DateRange | None = None
    ) -> pd.DataFrame:
        in_range, params = _range_sql(date_range)
        with self._db() as db:
            rows = db.execute(
                f"SELECT t.id, t.date, a.name, t.merchant, {_CATEGORY_PATH_SQL},"
                " t.description, t.amount_cents"
                " FROM transactions t"
                " JOIN accounts a ON a.subfolder = t.account"
                " LEFT JOIN categories c ON c.id = t.category_id"
                " LEFT JOIN categories p ON p.id = c.parent_id"
                f" WHERE {condition} AND {in_range}"
                " ORDER BY t.date DESC, t.id ASC",
                (UNCATEGORIZED, *params),
            ).fetchall()
        return pd.DataFrame(
            [
                (dt.date.fromisoformat(d), acct, merchant, category, desc, cents / 100)
                for _, d, acct, merchant, category, desc, cents in rows
            ],
            columns=TRANSACTION_COLUMNS,
            index=pd.Index([row[0] for row in rows], name="id", dtype="int64"),
        )

    # ---- corrections --------------------------------------------------------

    def set_category(self, transaction_id: int, category: str) -> None:
        """Correct one transaction's category, given as a path from
        `categories()` or `Uncategorized`, and learn it for future imports.

        Only this transaction changes; others from the same merchant keep their
        category. A learned rule for the transaction's cleaned-up merchant name
        replaces any earlier one, and wins over starter rules when later
        imports bring in that exact merchant. Choosing `Uncategorized` puts the
        transaction back in the review queue and forgets the learned rule, so
        future imports fall back to the starter rules.

        Raises `ValueError` for an unknown transaction id or category."""
        with self._db() as db, db:
            row = db.execute(
                "SELECT merchant FROM transactions WHERE id = ?", (transaction_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"No transaction with id {transaction_id}")
            (merchant,) = row
            category_id = None if category == UNCATEGORIZED else self._category_id(db, category)
            db.execute(
                "UPDATE transactions SET category_id = ? WHERE id = ?",
                (category_id, transaction_id),
            )
            db.execute(
                "DELETE FROM rules WHERE source = 'learned' AND pattern = ?", (merchant,)
            )
            if category_id is not None:
                db.execute(
                    "INSERT INTO rules (pattern, category_id, source) VALUES (?, ?, 'learned')",
                    (merchant, category_id),
                )

    @staticmethod
    def _category_id(db: sqlite3.Connection, path: str) -> int:
        group, _, name = path.partition(SEPARATOR)
        if name:
            row = db.execute(
                "SELECT c.id FROM categories c JOIN categories p ON p.id = c.parent_id"
                " WHERE p.parent_id IS NULL AND p.name = ? AND c.name = ?",
                (group, name),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT id FROM categories WHERE parent_id IS NULL AND name = ?", (group,)
            ).fetchone()
        if row is None:
            raise ValueError(f"Unknown category {path!r}")
        return int(row[0])

    # ---- settings: categories -----------------------------------------------
    # Categories are named by their path, as in `categories()` and
    # `set_category`. None of these re-run rules over stored transactions:
    # past transactions keep their category, except that deleting a category
    # moves its transactions to Uncategorized.

    def add_category(self, name: str, group: str | None = None) -> str:
        """Add a top-level group, or with `group` a subcategory under that
        existing group, and return its path. Raises `ValueError` for an
        unusable or duplicate name or an unknown group."""
        name = _category_name(name)
        with self._db() as db, db:
            parent_id = None
            if group is not None:
                if SEPARATOR.strip() in group:
                    raise ValueError(
                        f"{group!r} is a subcategory; subcategories can only go under a group"
                    )
                parent_id = self._category_id(db, group)
            self._check_name_free(db, parent_id, name)
            db.execute(
                "INSERT INTO categories (parent_id, name) VALUES (?, ?)", (parent_id, name)
            )
        return category_path(group, name) if group is not None else name

    def rename_category(self, path: str, new_name: str) -> str:
        """Rename a group or subcategory, keeping it where it is, and return its
        new path. Its transactions and rules stay with it, so they simply show
        the new path. Raises `ValueError` for an unknown category or an
        unusable or duplicate name."""
        new_name = _category_name(new_name)
        with self._db() as db, db:
            category_id = self._category_id(db, path)
            (parent_id,) = db.execute(
                "SELECT parent_id FROM categories WHERE id = ?", (category_id,)
            ).fetchone()
            self._check_name_free(db, parent_id, new_name, exclude_id=category_id)
            db.execute("UPDATE categories SET name = ? WHERE id = ?", (new_name, category_id))
        group, _, name = path.partition(SEPARATOR)
        return category_path(group, new_name) if name else new_name

    def category_usage(self, path: str) -> CategoryUsage:
        """What deleting this category would affect (see `delete_category`).
        Raises `ValueError` for an unknown category."""
        with self._db() as db:
            return self._category_usage(db, self._category_ids(db, path))

    def delete_category(self, path: str) -> CategoryUsage:
        """Delete a category; a group goes with all its subcategories. Never
        blocked by use: their transactions move to Uncategorized (and into the
        review queue) and every rule pointing to them, starter or learned, is
        deleted. Returns what was affected. Raises `ValueError` for an unknown
        category."""
        with self._db() as db, db:
            ids = self._category_ids(db, path)
            usage = self._category_usage(db, ids)
            marks = ", ".join("?" for _ in ids)
            db.execute(
                f"UPDATE transactions SET category_id = NULL WHERE category_id IN ({marks})", ids
            )
            db.execute(f"DELETE FROM rules WHERE category_id IN ({marks})", ids)
            # Subcategories first: they reference the group.
            db.executemany("DELETE FROM categories WHERE id = ?", [(i,) for i in reversed(ids)])
        return usage

    @staticmethod
    def _category_ids(db: sqlite3.Connection, path: str) -> list[int]:
        """The category's id followed by its subcategories' ids."""
        category_id = Ledger._category_id(db, path)
        children = db.execute(
            "SELECT id FROM categories WHERE parent_id = ? ORDER BY id", (category_id,)
        ).fetchall()
        return [category_id, *(int(c) for (c,) in children)]

    @staticmethod
    def _category_usage(db: sqlite3.Connection, ids: list[int]) -> CategoryUsage:
        marks = ", ".join("?" for _ in ids)
        (transactions,) = db.execute(
            f"SELECT COUNT(*) FROM transactions WHERE category_id IN ({marks})", ids
        ).fetchone()
        (rules,) = db.execute(
            f"SELECT COUNT(*) FROM rules WHERE category_id IN ({marks})", ids
        ).fetchone()
        return CategoryUsage(len(ids) - 1, int(transactions), int(rules))

    @staticmethod
    def _check_name_free(
        db: sqlite3.Connection, parent_id: int | None, name: str, exclude_id: int | None = None
    ) -> None:
        """Names are unique among siblings, ignoring case, so `food` can't sit
        next to `Food`. No group may be called Uncategorized, which already
        means "no category"."""
        if parent_id is None and name.casefold() == UNCATEGORIZED.casefold():
            raise ValueError(f"{UNCATEGORIZED!r} is reserved for transactions with no category")
        clash = db.execute(
            "SELECT name FROM categories WHERE parent_id IS ? AND lower(name) = lower(?)"
            " AND id IS NOT ?",
            (parent_id, name, exclude_id),
        ).fetchone()
        if clash is not None:
            where = "a group" if parent_id is None else "a subcategory in that group"
            raise ValueError(f"There is already {where} called {clash[0]!r}")

    # ---- settings: rules ----------------------------------------------------

    def rules(self) -> pd.DataFrame:
        """Every rule: pattern, category path, and source (`starter` or
        `learned`). Learned rules first, then by pattern. The index, named
        `id`, is each rule's id, for `update_rule` and `delete_rule`."""
        with self._db() as db:
            rows = db.execute(
                f"SELECT r.id, r.pattern, {_CATEGORY_PATH_SQL}, r.source FROM rules r"
                " JOIN categories c ON c.id = r.category_id"
                " LEFT JOIN categories p ON p.id = c.parent_id"
                " ORDER BY r.source = 'starter', r.pattern, r.id",
                (UNCATEGORIZED,),
            ).fetchall()
        return pd.DataFrame(
            [row[1:] for row in rows],
            columns=RULE_COLUMNS,
            index=pd.Index([row[0] for row in rows], name="id", dtype="int64"),
        )

    def update_rule(
        self, rule_id: int, pattern: str | None = None, category: str | None = None
    ) -> None:
        """Change a rule's pattern and/or category (a path from `categories()`).
        The rule keeps its source, and so how it matches: a starter rule still
        matches whole words, a learned rule the exact merchant. It applies to
        future imports only. Raises `ValueError` for an unknown rule or
        category, an empty pattern, or a pattern another rule of the same
        source already has."""
        with self._db() as db, db:
            row = db.execute(
                "SELECT pattern, source FROM rules WHERE id = ?", (rule_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"No rule with id {rule_id}")
            old_pattern, source = row
            if pattern is not None:
                pattern = _rule_pattern(pattern)
                if pattern != old_pattern and db.execute(
                    "SELECT 1 FROM rules WHERE source = ? AND pattern = ? AND id != ?",
                    (source, pattern, rule_id),
                ).fetchone():
                    raise ValueError(f"There is already a {source} rule for {pattern!r}")
                db.execute("UPDATE rules SET pattern = ? WHERE id = ?", (pattern, rule_id))
            if category is not None:
                db.execute(
                    "UPDATE rules SET category_id = ? WHERE id = ?",
                    (self._category_id(db, category), rule_id),
                )

    def delete_rule(self, rule_id: int) -> None:
        """Delete a rule. Future imports no longer use it; transactions it
        already categorized keep their category. Raises `ValueError` for an
        unknown rule."""
        with self._db() as db, db:
            if db.execute("DELETE FROM rules WHERE id = ?", (rule_id,)).rowcount == 0:
                raise ValueError(f"No rule with id {rule_id}")

    # ---- subscriptions ------------------------------------------------------

    def subscriptions(self, date_range: DateRange | None = None) -> pd.DataFrame:
        """Recurring subscriptions (see `analyzer.subscriptions`), except
        dismissed merchants. Detection always looks at all history, so a short
        range such as This month can still show a monthly subscription; a
        subscription is shown if its series has a charge in `date_range`
        (default all). Columns: merchant, cadence, charges (in the series),
        last charge (date), latest amount, next expected (date), annualized
        cost, in dollars. Largest annualized cost first, then by merchant."""
        dismissed = set(self.dismissed_subscriptions())
        found = [
            s
            for s in self._detect_subscriptions()
            if s.merchant not in dismissed and _has_charge_in(s, date_range)
        ]
        found.sort(key=lambda s: (-s.annual_cents, s.merchant.casefold()))
        return pd.DataFrame(
            [
                (
                    s.merchant,
                    s.cadence.name,
                    len(s.charges),
                    s.latest.date,
                    s.latest.cents / 100,
                    s.next_date,
                    s.annual_cents / 100,
                )
                for s in found
            ],
            columns=SUBSCRIPTION_COLUMNS,
        )

    def _detect_subscriptions(self) -> list[Subscription]:
        """Every merchant's subscription, over all history. Charges are the
        spend transactions (`_SPEND_SQL`) with money going out, so Transfer,
        "Not income" and card credits never count."""
        charges: dict[str, list[Charge]] = {}
        for date, _, merchant, spend in self._spend_rows(None):
            if spend > 0:
                charges.setdefault(merchant, []).append(Charge(date, spend))
        found = (detect(merchant, items) for merchant, items in charges.items())
        return [s for s in found if s is not None]

    def dismissed_subscriptions(self) -> list[str]:
        """Dismissed merchants, in alphabetical order."""
        with self._db() as db:
            rows = db.execute("SELECT merchant FROM dismissed_subscriptions").fetchall()
        return sorted((m for (m,) in rows), key=str.casefold)

    def dismiss_subscription(self, merchant: str) -> None:
        """Stop showing `merchant` in `subscriptions()`, for good: the
        dismissal is kept across re-scans until `restore_subscription`."""
        with self._db() as db, db:
            db.execute(
                "INSERT INTO dismissed_subscriptions (merchant, dismissed_at) VALUES (?, ?)"
                " ON CONFLICT(merchant) DO NOTHING",
                (merchant, dt.datetime.now().isoformat(timespec="seconds")),
            )

    def restore_subscription(self, merchant: str) -> None:
        """Undo `dismiss_subscription`. Raises `ValueError` if `merchant`
        isn't dismissed."""
        with self._db() as db, db:
            cur = db.execute("DELETE FROM dismissed_subscriptions WHERE merchant = ?", (merchant,))
            if cur.rowcount == 0:
                raise ValueError(f"{merchant} isn't dismissed")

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

    @staticmethod
    def _create_or_upgrade(db: sqlite3.Connection) -> None:
        """Create the tables, or bring an older database up to date: add the
        new columns, and fill in merchants once the starter rules are seeded
        (see `_seed_starter_once`). A database from before the "Not income" or
        "Transfer" marker gets it on its `Not income` or `Transfer` group,
        matched by name this once."""
        existing = {row[1] for row in db.execute("PRAGMA table_info(transactions)")}
        if existing:
            for column, ddl in ADDED_COLUMNS.items():
                if column not in existing:
                    db.execute(ddl)
        category_columns = {row[1] for row in db.execute("PRAGMA table_info(categories)")}
        for column, ddl, group in (
            ("not_income", NOT_INCOME_COLUMN, NOT_INCOME_GROUP),
            ("transfer", TRANSFER_COLUMN, TRANSFER_GROUP),
        ):
            if category_columns and column not in category_columns:
                db.execute(ddl)
                db.execute(
                    f"UPDATE categories SET {column} = 1 WHERE parent_id IS NULL AND name = ?",
                    (group,),
                )
        db.executescript(SCHEMA)

    @staticmethod
    def _reclean_merchants(db: sqlite3.Connection) -> None:
        """When the merchant clean-up has changed since this database was last
        opened, clean every stored description again. Only the merchant name
        changes; categories are never touched. Dismissed subscriptions follow
        their merchant to its new name."""
        row = db.execute("SELECT value FROM meta WHERE key = 'merchant_cleanup'").fetchone()
        if row is not None and int(row[0]) >= CLEANUP_VERSION:
            return
        updates = [
            (clean_merchant(description), txn_id)
            for txn_id, description in db.execute("SELECT id, description FROM transactions")
        ]
        db.executemany("UPDATE transactions SET merchant = ? WHERE id = ?", updates)
        for (merchant,) in db.execute("SELECT merchant FROM dismissed_subscriptions").fetchall():
            new = canonical(merchant)
            if new != merchant:
                db.execute(
                    "INSERT OR IGNORE INTO dismissed_subscriptions (merchant, dismissed_at)"
                    " SELECT ?, dismissed_at FROM dismissed_subscriptions WHERE merchant = ?",
                    (new, merchant),
                )
                db.execute("DELETE FROM dismissed_subscriptions WHERE merchant = ?", (merchant,))
        db.execute(
            "INSERT INTO meta (key, value) VALUES ('merchant_cleanup', ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(CLEANUP_VERSION),),
        )

    @staticmethod
    def _seed_starter_once(db: sqlite3.Connection, path: Path) -> None:
        """Copy the starter categories and rules in on first run only, so later
        runs never undo the owner's edits or deletions. Transactions stored
        before categories existed are categorized here, once."""
        if db.execute("SELECT 1 FROM meta WHERE key = 'starter_seeded'").fetchone():
            return
        starter = load_starter(path)
        ids: dict[str, int] = {}
        for group, name in starter.categories:
            parent = None if name is None else ids[category_path(group, None)]
            cur = db.execute(
                "INSERT INTO categories (parent_id, name) VALUES (?, ?)",
                (parent, group if name is None else name),
            )
            assert cur.lastrowid is not None
            ids[category_path(group, name)] = cur.lastrowid
        db.executemany(
            "UPDATE categories SET not_income = 1 WHERE id = ?",
            [(ids[group],) for group in starter.not_income_groups],
        )
        db.executemany(
            "UPDATE categories SET transfer = 1 WHERE id = ?",
            [(ids[group],) for group in starter.transfer_groups],
        )
        db.executemany(
            "INSERT INTO rules (pattern, category_id, source) VALUES (?, ?, 'starter')",
            [(pattern, ids[path_text]) for pattern, path_text in starter.rules],
        )
        db.execute(
            "INSERT INTO meta (key, value) VALUES ('starter_seeded', ?)",
            (dt.datetime.now().isoformat(timespec="seconds"),),
        )

        rules = Ledger._rules(db)
        pending = db.execute(
            "SELECT id, description FROM transactions WHERE merchant = ''"
        ).fetchall()
        updates = []
        for txn_id, description in pending:
            merchant = clean_merchant(description)
            updates.append((merchant, match(merchant, rules), txn_id))
        db.executemany(
            "UPDATE transactions SET merchant = ?, category_id = ? WHERE id = ?", updates
        )

    @staticmethod
    def _rules(db: sqlite3.Connection) -> list[Rule]:
        """Rules in priority order: learned before starter, then oldest first."""
        return [
            Rule(pattern, category_id, source == "learned")
            for pattern, category_id, source in db.execute(
                "SELECT pattern, category_id, source FROM rules"
                " ORDER BY source = 'starter', id"
            )
        ]

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self._db_path)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

