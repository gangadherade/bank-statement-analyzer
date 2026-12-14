# Bank Statement Analyzer

A personal, fully local app that imports your bank and credit card exports, categorizes every transaction, and shows where the money goes. It runs on your own machine at `localhost`. It makes no network calls, uses no cloud services and no LLM, and your data never leaves your computer.

## What it does

- **Imports** CSV and Excel (`.xlsx`) statement exports, one folder per account. Files already imported are skipped, and overlapping statements don't create duplicates.
- **Categorizes** transactions into two-level categories such as `Food › Groceries`. It cleans up merchant names, ships with starter rules for common US merchants, and learns a rule each time you correct a category.
- **Detects transfers:** card payoffs from checking and moves between your own checking accounts are paired, and left out of income and spend. You can undo a pair that's wrong.
- **Shows these views**, each for a date range (This month, Last month, YTD, Last 12 months, All time or custom dates):
  - Spend by category, per month
  - Top merchants
  - Income vs expense, per month with a total
  - Subscriptions: charges that recur weekly, monthly or yearly, with their yearly cost
  - Detected transfers
  - Transactions, with the category editable inline
  - Review queue: what's still uncategorized
  - Settings: manage categories and rules
- **Exports** every view as CSV or Excel.

## Supported formats

Each is recognized from its column headers, as CSV or XLSX.

| Bank | Account | Columns |
|---|---|---|
| Bank of America | Checking | `Date, Description, Amount, Running Bal.` |
| Bank of America | Credit card | `Posted Date, Reference Number, Payee, Address, Amount` |
| Bank of America | Business credit card | `CardHolder Name, …, Posting Date, …, Amount` |

Citi exports aren't supported yet; they're planned for the next release. For any other bank, give the account folder a **column mapping** in `config.yaml` (see below). The app then reads that folder's files by the columns you name.

## Requirements

- Python 3.12 or newer
- macOS or Linux (`run.sh` is a bash script)

## Setup

```bash
git clone https://github.com/gangadherade/bank-statement-analyzer.git
cd bank-statement-analyzer
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp config.example.yaml config.yaml
```

Edit `config.yaml`:

```yaml
statements_dir: ~/Documents/Statements

accounts:
  boa-checking-personal:          # must match the folder name exactly
    name: BoA Checking (personal) # how it's shown in the app
    bank: boa                     # boa or citi
    type: checking                # checking or credit_card
```

Then create one folder per account under `statements_dir` and put that account's exports in it:

```
~/Documents/Statements/
  boa-checking-personal/
    stmt.csv
  boa-card/
    January2026.csv
```

### Files from another bank

If a folder's files aren't recognized, map their columns. The mapping applies to every file in that folder, and dates must be `MM/DD/YYYY`.

```yaml
  other-bank-checking:
    name: Other Bank Checking
    bank: boa
    type: checking
    columns:
      date: Trans Date
      description: Memo
      amount: Amount        # one column, money out negative
      # or, instead of amount, two columns:
      # debit: Withdrawals  # money out
      # credit: Deposits    # money in
```

## Run

```bash
./run.sh
```

Open http://localhost:8501 and press **Re-scan statements**. Re-scan again whenever you add new exports.

On first run the app creates `data/ledger.db` (SQLite) and seeds the starter categories and rules. After that, change categories and rules on the Settings page. Edits to `starter_rules.yaml` don't affect an existing database.

## How the numbers work

- **Spend** is every transaction on a credit card account, plus money out of checking. A card refund or cashback is negative spend in its merchant's category, so a return cancels its purchase.
- **Income** is money into a checking account.
- **Transfers aren't counted** as spend or income. That covers detected transfer pairs and anything you put in the Transfer category.
- **"Not income" categories** (Reimbursement, Tax Refund, Refund) take a deposit out of income.
- **Corrections affect future imports only.** Changing a category fixes that transaction and teaches a rule for its merchant. Past transactions are never rewritten.

The exact vocabulary is in [GLOSSARY.md](GLOSSARY.md). The design decisions behind these rules, and why they were made, are in [docs/adr/](docs/adr/). The full v1 spec is in [SPEC.md](SPEC.md).

## Privacy

- The server listens on `localhost` only, and Streamlit's usage statistics are turned off.
- `config.yaml` and `data/` are git-ignored, so your accounts and transactions are never committed.
- Tests use invented statement lines only.

## Development

```bash
.venv/bin/python -m pytest -q        # tests
.venv/bin/python -m mypy src tests   # strict type checks
```

The business logic is behind one class, `Ledger` (`src/analyzer/ledger.py`), and the Streamlit pages only display what it returns. Tests go through `Ledger` with small generated statement files and a temporary database.

Work is tracked as markdown issues in `.scratch/v1-analyzer/issues/`.

## License

[MIT](LICENSE)
