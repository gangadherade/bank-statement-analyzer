"""Loading and validating `config.yaml`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .parsers import Columns

BANKS = ("boa", "citi")
ACCOUNT_TYPES = ("checking", "credit_card")


class ConfigError(Exception):
    """`config.yaml` is missing or invalid. The message says what to fix."""


@dataclass(frozen=True)
class Account:
    subfolder: str
    name: str
    bank: str
    type: str
    columns: Columns | None = None  # a custom column mapping overrides format detection


@dataclass(frozen=True)
class Config:
    statements_dir: Path
    accounts: dict[str, Account]  # keyed by subfolder name


def load_config(path: Path | str) -> Config:
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must be a mapping with 'statements_dir' and 'accounts'")

    statements_dir = raw.get("statements_dir")
    if not isinstance(statements_dir, str) or not statements_dir.strip():
        raise ConfigError("'statements_dir' is required and must be a folder path")

    accounts_raw = raw.get("accounts")
    if not isinstance(accounts_raw, dict) or not accounts_raw:
        raise ConfigError("'accounts' is required: map each subfolder to an account")

    accounts = {
        str(subfolder): _parse_account(str(subfolder), spec)
        for subfolder, spec in accounts_raw.items()
    }
    names = [a.name for a in accounts.values()]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ConfigError(f"Account names must be unique; repeated: {', '.join(duplicates)}")

    return Config(Path(statements_dir).expanduser(), accounts)


def _parse_account(subfolder: str, spec: Any) -> Account:
    where = f"accounts.{subfolder}"
    if not isinstance(spec, dict):
        raise ConfigError(f"'{where}' must have 'name', 'bank' and 'type'")
    name = spec.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(f"'{where}.name' is required")
    bank = spec.get("bank")
    if bank not in BANKS:
        raise ConfigError(f"'{where}.bank' must be one of: {', '.join(BANKS)} (got {bank!r})")
    acct_type = spec.get("type")
    if acct_type not in ACCOUNT_TYPES:
        raise ConfigError(
            f"'{where}.type' must be one of: {', '.join(ACCOUNT_TYPES)} (got {acct_type!r})"
        )
    columns = _parse_columns(where, spec["columns"]) if "columns" in spec else None
    return Account(subfolder, name.strip(), str(bank), str(acct_type), columns)


COLUMN_KEYS = ("date", "description", "amount", "debit", "credit")


def _parse_columns(where: str, raw: Any) -> Columns:
    where = f"{where}.columns"
    if not isinstance(raw, dict):
        raise ConfigError(
            f"'{where}' must map date, description, and either amount or debit and credit"
            " to the file's column names"
        )
    for key in raw:
        if key not in COLUMN_KEYS:
            raise ConfigError(
                f"'{where}' has an unknown key {str(key)!r}; use: {', '.join(COLUMN_KEYS)}"
            )
    names: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(value, str) or not value.strip():
            raise ConfigError(f"'{where}.{key}' must be a column name")
        names[str(key)] = value.strip()
    for key in ("date", "description"):
        if key not in names:
            raise ConfigError(f"'{where}.{key}' is required")
    amount_keys = {"amount", "debit", "credit"} & names.keys()
    if amount_keys not in ({"amount"}, {"debit", "credit"}):
        raise ConfigError(f"'{where}' needs either 'amount' or both 'debit' and 'credit'")
    return Columns(**names)
