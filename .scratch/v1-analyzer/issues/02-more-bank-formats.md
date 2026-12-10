# 02: More bank formats: BoA card, Citi checking and card, CSV and XLSX

**What to build:** Re-scan recognizes Bank of America card exports and Citi checking and card exports automatically from their columns, in both `.csv` and `.xlsx`. Each format's amounts are converted to the common sign rule, so spend and income work the same for every bank. Pending transactions are skipped; only posted ones are imported.

**Blocked by:** 01

**Status:** done (Citi and pending detection split out to 13; owner to confirm the pending move)

- [x] BoA checking, BoA card, Citi checking and Citi card are each recognized from their column headers (BoA here; Citi moved to 13)
- [x] `.xlsx` files are imported as well as `.csv`
- [x] Each format's amounts are converted to the common rule (money out negative, money in positive) for both checking and card accounts
- [ ] Pending rows are detected for each format and skipped, and the skipped count is in the import report (BoA exports contain no pending rows; Citi part moved to 13)
- [x] Sample files use real column headers with made-up rows (ask the owner for the headers if they aren't available)
- [x] Tests through `Ledger` cover every format in both CSV and XLSX, sign handling and pending-row skipping (pending-row tests move to 13 with the pending rule)

## Comments

**2026-12-09 (agent):** Implemented the Bank of America formats on branch `02-more-bank-formats`.
- Three BoA layouts, recognized by their header row in `src/analyzer/parsers.py` (`FORMATS`): checking (`Date, Description, Amount, Running Bal.`), personal card (`Posted Date, Reference Number, Payee, Address, Amount`, holder-signed), and business card (`CardHolder Name, Account/Card Number - last 4 digits, Posting Date, …, Amount, MCC, …`, issuer-signed, so amounts are negated).
- `.xlsx` is read from the first sheet into the same text table as CSV, so one parser serves both. A damaged workbook is skipped with a warning.
- Checked against the owner's real exports in a scratch database: 16 files, 1,194 transactions, and money-in / money-out totals match BoA's own summary block to the cent for every file that has one.
- Pending: BoA's exports carry only posted rows (card files are keyed on `Posted Date` / `Posting Date`; every checking row has a running balance; the business card `Transaction Type` column is only `D`/`C`). No BoA pending rule was invented. Pending detection and the report count move to 13 with Citi.
- Citi: no Citi accounts or files exist yet, so it is split out to 13 (needs-info).

**2026-12-09 (agent), after review:** File reading (CSV/XLSX) moved out of `Ledger` into `parsers.py`, which now raises only `UnrecognizedFormat`. Each format records its bank and account type; a file whose detected format doesn't match its folder's configured `bank`/`type` is skipped with a warning (restores the check ticket 01 had). `negate` renamed `issuer_signed`; the unused format `name` removed. Real-data re-check unchanged: 16 files, 1,194 transactions, summary totals match.
