from __future__ import annotations

from pathlib import Path

import pytest

from analyzer import ConfigError, load_config


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text)
    return path


def test_missing_config_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "config.yaml")


def test_invalid_yaml_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config(_write(tmp_path, "accounts: [unclosed"))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("accounts: {}\n", "statements_dir"),
        ("statements_dir: /tmp/s\n", "accounts"),
        ("statements_dir: /tmp/s\naccounts:\n  a: {name: A, bank: chase, type: checking}\n",
         "bank"),
        ("statements_dir: /tmp/s\naccounts:\n  a: {name: A, bank: boa, type: savings}\n",
         "type"),
        ("statements_dir: /tmp/s\naccounts:\n  a: {bank: boa, type: checking}\n", "name"),
        (
            "statements_dir: /tmp/s\naccounts:\n"
            "  a: {name: Same, bank: boa, type: checking}\n"
            "  b: {name: Same, bank: citi, type: credit_card}\n",
            "unique",
        ),
    ],
)
def test_invalid_config_names_the_problem(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_config(_write(tmp_path, text))


def test_valid_config_loads(tmp_path: Path) -> None:
    config = load_config(
        _write(
            tmp_path,
            "statements_dir: ~/Statements\naccounts:\n"
            "  boa-card: {name: BoA Card, bank: boa, type: credit_card}\n",
        )
    )
    assert config.statements_dir == Path.home() / "Statements"
    assert config.accounts["boa-card"].name == "BoA Card"


@pytest.mark.parametrize(
    ("columns", "message"),
    [
        ("[Date, Memo]", "columns' must map"),
        ("{description: Memo, amount: Value}", "columns.date"),
        ("{date: Date, amount: Value}", "columns.description"),
        ("{date: Date, description: Memo}", "either 'amount' or both 'debit' and 'credit'"),
        ("{date: Date, description: Memo, debit: Out}", "either 'amount' or both"),
        (
            "{date: Date, description: Memo, amount: Value, debit: Out, credit: In}",
            "either 'amount' or both",
        ),
        ("{date: Date, description: Memo, amount: Value, memo: X}", "unknown key 'memo'"),
    ],
)
def test_invalid_column_mapping_names_the_problem(
    tmp_path: Path, columns: str, message: str
) -> None:
    text = (
        "statements_dir: /tmp/s\naccounts:\n"
        f"  a:\n    name: A\n    bank: boa\n    type: checking\n    columns: {columns}\n"
    )
    with pytest.raises(ConfigError, match=message):
        load_config(_write(tmp_path, text))


def test_column_mapping_loads(tmp_path: Path) -> None:
    config = load_config(
        _write(
            tmp_path,
            "statements_dir: /tmp/s\naccounts:\n"
            "  a:\n    name: A\n    bank: boa\n    type: checking\n"
            "    columns: {date: Date, description: Details, debit: Out, credit: In}\n",
        )
    )
    columns = config.accounts["a"].columns
    assert columns is not None
    assert (columns.date, columns.description, columns.amount) == ("Date", "Details", None)
    assert (columns.debit, columns.credit) == ("Out", "In")
