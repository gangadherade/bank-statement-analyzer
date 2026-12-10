"""Every transaction gets one category: starter rules match the cleaned-up
merchant name, and anything unmatched is Uncategorized and in the review queue."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from analyzer import Ledger, load_config
from analyzer.categorize import STARTER_PATH, clean_merchant, load_starter
from conftest import Workspace, boa_business_card_csv, boa_card_csv, boa_checking_csv


@pytest.mark.parametrize(
    ("description", "merchant"),
    [
        ("STARBUCKS #1234 SEATTLE", "STARBUCKS"),
        ("STARBUCKS #1234 SEATTLE WA", "STARBUCKS"),
        ("AMAZON MKTPL*GH4IJ5KL6", "AMAZON MKTPL"),
        ("Amazon.com*MN7OP8QR9", "AMAZON"),
        ("NETFLIX.COM NETFLIX.COM CA", "NETFLIX"),
        ("Netflix.com netflix.com CA", "NETFLIX"),
        ("Netflix 1 8445052993 CA", "NETFLIX"),
        ("WWW.MYUHC.COM", "MYUHC"),
        ("WWW COSTCO COM", "COSTCO"),
        ("APPLE.COM/BILL", "APPLE.COM/BILL"),
        ("AMAZON PRIME*AB1CD2EF3 Amzn.com/billWA", "AMAZON PRIME"),
        ("TST* SUSHI ON MAIN ANYTOWN NC", "SUSHI ON MAIN ANYTOWN"),
        ("TST*CORNER CUSTARD 1003 MAIN Anytown NC", "CORNER CUSTARD"),
        ("SQ *MAPLE LEAF CAFE", "MAPLE LEAF CAFE"),
        ("WWP*ACME PEST CONTROL", "ACME PEST CONTROL"),
        ("ALDI 10005", "ALDI"),
        ("TARGET        00012345", "TARGET"),
        ("HARRIS TEETER #0101 ANYTOWN NC", "HARRIS TEETER"),
        ("Subway 10006 Anytown NC", "SUBWAY"),
        ("FOOT LOCKER - 01007 ANYTOWN NC", "FOOT LOCKER"),
        ("GEICO *AUTO 800-555-0100 DC", "GEICO"),
        ("7-ELEVEN 12345", "7-ELEVEN"),
        ("1001 GREAT CLIPS AT ANYTOWN", "GREAT CLIPS AT ANYTOWN"),
        (
            "Enbridge Gas DES:QGC ID:100000000000001 INDN:JANE DOE CO ID:1000000002 PPD",
            "ENBRIDGE GAS",
        ),
        ("PAYROLL ACME CORP DES:DIR DEP", "PAYROLL ACME CORP"),
        ('Zelle payment to JANE DOE for "Cake"; Conf# abcdefgh1', "ZELLE PAYMENT TO JANE DOE"),
        ("Zelle payment from JOHN DOE Conf# Z99XX88YY", "ZELLE PAYMENT FROM JOHN DOE"),
        ("Online Banking payment to CRD 2222 Confirmation# 1000000001",
         "ONLINE BANKING PAYMENT TO CRD"),
    ],
)
def test_merchant_names_are_cleaned_up(description: str, merchant: str) -> None:
    assert clean_merchant(description) == merchant


def test_bundled_starter_file_is_valid() -> None:
    starter = load_starter(STARTER_PATH)
    assert ("Food", "Groceries") in starter.categories
    assert ("Subscriptions", None) in starter.categories
    assert ("WHOLE FOODS", "Food › Groceries") in starter.rules


def test_starter_rules_categorize_through_cleaned_up_names(ws: Workspace) -> None:
    ws.add_file(
        "boa-business-card",
        "jan.csv",
        boa_business_card_csv(
            [
                ("01/02/2026", "AMAZON MKTPL*GH4IJ5KL6", "25.00"),
                ("01/03/2026", "SHELL OIL 10008", "40.00"),
                ("01/04/2026", "NETFLIX.COM NETFLIX.COM CA", "15.49"),
                ("01/05/2026", "WHOLEFDS SEA 10234", "84.12"),
                ("01/06/2026", "AMAZON PRIME*AB1CD2EF3", "14.99"),
            ]
        ),
    )

    ws.ledger().rescan()

    txns = ws.ledger().transactions().set_index("description")
    assert txns.loc["AMAZON MKTPL*GH4IJ5KL6", "merchant"] == "AMAZON MKTPL"
    assert txns.loc["AMAZON MKTPL*GH4IJ5KL6", "category"] == "Shopping › Online"
    assert txns.loc["SHELL OIL 10008", "category"] == "Transport › Fuel"
    assert txns.loc["NETFLIX.COM NETFLIX.COM CA", "category"] == "Subscriptions"
    assert txns.loc["WHOLEFDS SEA 10234", "category"] == "Food › Groceries"
    # The longer, more specific rule wins over AMAZON.
    assert txns.loc["AMAZON PRIME*AB1CD2EF3", "category"] == "Subscriptions"


def test_unmatched_transactions_are_uncategorized_and_in_the_review_queue(
    ws: Workspace,
) -> None:
    ws.add_file(
        "boa-checking-personal",
        "jan.csv",
        boa_checking_csv(
            [
                ("01/03/2026", "PAYROLL ACME CORP DES:DIR DEP", "2,500.00"),
                ("01/05/2026", "STARBUCKS #1234 SEATTLE WA", "-6.45"),
                ("01/06/2026", "CORNER BAKERY 0042", "-12.00"),
            ]
        ),
    )
    ledger = ws.ledger()
    ledger.rescan()

    assert ledger.uncategorized_count() == 2
    queue = ledger.review_queue()
    assert list(queue["merchant"]) == ["CORNER BAKERY", "PAYROLL ACME CORP"]
    assert set(queue["category"]) == {"Uncategorized"}
    assert list(queue.columns) == list(ledger.transactions().columns)


def test_rules_match_whole_words_only(ws: Workspace) -> None:
    # BP is a fuel rule; it must not match inside another word.
    ws.add_file(
        "boa-card",
        "jan.csv",
        boa_card_csv([("01/07/2026", "BP#1000003 BP ANYTOWN", "-30.00"),
                      ("01/08/2026", "BPMC CLINIC", "-50.00")]),
    )

    ws.ledger().rescan()

    txns = ws.ledger().transactions().set_index("merchant")
    assert txns.loc["BP", "category"] == "Transport › Fuel"
    assert txns.loc["BPMC CLINIC", "category"] == "Uncategorized"


def _starter(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def test_starter_list_is_copied_on_first_run_only(ws: Workspace, tmp_path: Path) -> None:
    first = _starter(
        tmp_path,
        "first.yaml",
        "categories:\n  Food: [Groceries]\n  Fun: []\n"
        "rules:\n  Food › Groceries: [ALDI]\n",
    )
    second = _starter(
        tmp_path,
        "second.yaml",
        "categories:\n  Travel: [Lodging]\nrules:\n  Travel › Lodging: [ALDI, HILTON]\n",
    )
    config = load_config(ws.config_path)

    assert Ledger(config, ws.db_path, first).categories() == ["Food", "Food › Groceries", "Fun"]
    later = Ledger(config, ws.db_path, second)

    assert later.categories() == ["Food", "Food › Groceries", "Fun"]
    ws.add_file("boa-card", "jan.csv", boa_card_csv([("01/07/2026", "ALDI 10005", "-30.00")]))
    later.rescan()
    assert list(later.transactions()["category"]) == ["Food › Groceries"]


def test_starter_rule_naming_an_unknown_category_is_rejected(
    ws: Workspace, tmp_path: Path
) -> None:
    bad = _starter(tmp_path, "bad.yaml", "categories:\n  Food: []\nrules:\n  Fod: [ALDI]\n")
    with pytest.raises(ValueError, match="'Fod'"):
        Ledger(load_config(ws.config_path), ws.db_path, bad)


def test_database_from_before_categories_is_upgraded_and_categorized(ws: Workspace) -> None:
    # The schema tickets 01-04 created, with one stored transaction.
    ws.db_path.parent.mkdir(parents=True)
    with sqlite3.connect(ws.db_path) as db:
        db.executescript(
            "CREATE TABLE accounts (subfolder TEXT PRIMARY KEY, name TEXT NOT NULL,"
            " bank TEXT NOT NULL, type TEXT NOT NULL);"
            "CREATE TABLE imported_files (sha256 TEXT PRIMARY KEY, path TEXT NOT NULL,"
            " imported_at TEXT NOT NULL);"
            "CREATE TABLE transactions (id INTEGER PRIMARY KEY, account TEXT NOT NULL"
            " REFERENCES accounts(subfolder), date TEXT NOT NULL, amount_cents INTEGER"
            " NOT NULL, description TEXT NOT NULL, source_file TEXT NOT NULL"
            " REFERENCES imported_files(sha256));"
            "INSERT INTO accounts VALUES ('boa-card', 'BoA Card', 'boa', 'credit_card');"
            "INSERT INTO imported_files VALUES ('abc', 'boa-card/jan.csv', '2026-12-01');"
            "INSERT INTO transactions VALUES"
            " (1, 'boa-card', '2026-01-07', -1549, 'NETFLIX.COM NETFLIX.COM CA', 'abc'),"
            " (2, 'boa-card', '2026-01-08', -1200, 'CORNER BAKERY 0042', 'abc');"
        )
    db.close()

    ledger = ws.ledger()

    txns = ledger.transactions()
    assert list(txns["merchant"]) == ["CORNER BAKERY", "NETFLIX"]
    assert list(txns["category"]) == ["Uncategorized", "Subscriptions"]
    assert ledger.uncategorized_count() == 1
