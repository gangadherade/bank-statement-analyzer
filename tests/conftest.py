"""Shared fixtures: a temporary statements folder, config and database."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from analyzer import Ledger, load_config


def boa_checking_csv(rows: list[tuple[str, str, str]]) -> str:
    """A Bank of America checking export: a summary block, a blank line, then
    the transaction table. Each row is (date MM/DD/YYYY, description, amount)."""
    lines = [
        "Description,,Summary Amt.",
        'Beginning balance as of 01/01/2026,,"1,000.00"',
        'Total credits,,"2,500.00"',
        'Total debits,,"-1,200.00"',
        'Ending balance as of 01/31/2026,,"2,300.00"',
        "",
        "Date,Description,Amount,Running Bal.",
        '01/01/2026,Beginning balance as of 01/01/2026,,"1,000.00"',
    ]
    for date, desc, amount in rows:
        lines.append(f'{date},"{desc}","{amount}",""')
    return "\n".join(lines) + "\n"


@dataclass
class Workspace:
    root: Path
    statements: Path
    config_path: Path
    db_path: Path

    def add_file(self, subfolder: str, name: str, content: str) -> Path:
        folder = self.statements / subfolder
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(content)
        return path

    def ledger(self) -> Ledger:
        return Ledger(load_config(self.config_path), self.db_path)


@pytest.fixture
def ws(tmp_path: Path) -> Workspace:
    statements = tmp_path / "Statements"
    statements.mkdir()
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        yaml.safe_dump(
            {
                "statements_dir": str(statements),
                "accounts": {
                    "boa-checking-personal": {
                        "name": "BoA Checking (personal)",
                        "bank": "boa",
                        "type": "checking",
                    },
                },
            }
        )
    )
    return Workspace(tmp_path, statements, config_path, tmp_path / "data" / "ledger.db")
