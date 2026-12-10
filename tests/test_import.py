from __future__ import annotations

import datetime as dt

from conftest import Workspace, boa_checking_csv


def test_rescan_imports_boa_checking_csv_with_signed_amounts(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv(
            [
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/05/2026", "STARBUCKS #1234 SEATTLE WA", "-6.45"),
            ]
        ),
    )

    report = ws.ledger().rescan()

    assert report.transactions_added == 2
    txns = ws.ledger().transactions()
    assert list(txns["description"]) == [
        "STARBUCKS #1234 SEATTLE WA",
        "PAYROLL ACME CORP DES:DIR DEP",
    ]
    assert list(txns["amount"]) == [-6.45, 2500.00]
    assert list(txns["date"]) == [dt.date(2026, 1, 5), dt.date(2026, 1, 3)]
    assert set(txns["account"]) == {"BoA Checking (personal)"}


def test_rescan_skips_already_imported_file_and_renamed_copy(ws: Workspace) -> None:
    content = boa_checking_csv([("01/05/2026", "STARBUCKS #1234 SEATTLE WA", "-6.45")])
    ws.add_file("boa-checking-personal", "jan.csv", content)
    first = ws.ledger().rescan()
    assert first.files_imported == ["boa-checking-personal/jan.csv"]

    ws.add_file("boa-checking-personal", "jan (copy).csv", content)
    second = ws.ledger().rescan()

    assert second.files_imported == []
    assert second.transactions_added == 0
    assert {(s.path, s.reason) for s in second.files_skipped} == {
        ("boa-checking-personal/jan (copy).csv", "already imported"),
        ("boa-checking-personal/jan.csv", "already imported"),
    }
    assert len(ws.ledger().transactions()) == 1


def test_rescan_skips_identical_files_within_one_scan(ws: Workspace) -> None:
    content = boa_checking_csv([("01/05/2026", "STARBUCKS #1234 SEATTLE WA", "-6.45")])
    ws.add_file("boa-checking-personal", "a.csv", content)
    ws.add_file("boa-checking-personal", "b.csv", content)

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/a.csv"]
    assert report.transactions_added == 1


def test_report_counts_every_imported_file(ws: Workspace) -> None:
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv([("01/05/2026", "STARBUCKS", "-6.45")]),
    )
    ws.add_file(
        "boa-checking-personal",
        "feb.csv",
        boa_checking_csv(
            [("02/01/2026", "SHELL OIL", "-40.00"), ("02/02/2026", "ZELLE FROM BOB", "1,000.00")]
        ),
    )

    report = ws.ledger().rescan()

    assert sorted(report.files_imported) == [
        "boa-checking-personal/feb.csv",
        "boa-checking-personal/jan.csv",
    ]
    assert report.transactions_added == 3
    assert report.warnings == []


def test_unrecognized_csv_is_skipped_with_a_warning(ws: Workspace) -> None:
    ws.add_file("boa-checking-personal", "notes.csv", "foo,bar\n1,2\n")
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv([("01/05/2026", "STARBUCKS", "-6.45")]),
    )

    report = ws.ledger().rescan()

    assert report.files_imported == ["boa-checking-personal/jan.csv"]
    assert [s.path for s in report.files_skipped] == ["boa-checking-personal/notes.csv"]
    assert any("notes.csv" in w for w in report.warnings)


def test_unmapped_subfolder_is_reported(ws: Workspace) -> None:
    ws.add_file("mystery-account", "jan.csv", boa_checking_csv([("01/05/2026", "X", "-1.00")]))

    report = ws.ledger().rescan()

    assert report.transactions_added == 0
    assert any("mystery-account" in w for w in report.warnings)


def test_database_is_created_under_the_given_path(ws: Workspace) -> None:
    ws.ledger()
    assert ws.db_path.is_file()
