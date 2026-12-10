# 03: Unrecognized files and custom column mappings

**What to build:** A file whose format the app doesn't recognize is skipped with a warning in the UI that names the file, instead of breaking the import. The owner can add a column mapping for that subfolder in `config.yaml` (date column, description column, and either one amount column or separate debit and credit columns), and the next re-scan imports it.

**Blocked by:** 01

**Status:** done

- [x] An unrecognized file is skipped, and the import report and UI show a warning with the file name and reason
- [x] Other files in the same re-scan still import
- [x] A custom mapping with one amount column imports correctly
- [x] A custom mapping with separate debit and credit columns imports correctly, with the common sign rule
- [x] A custom mapping for a subfolder takes precedence over automatic format detection
- [x] An invalid mapping (for example a column that doesn't exist) produces a clear warning
- [x] A file skipped as unrecognized is not marked as imported, so it imports once a mapping is added
- [x] Tests through `Ledger` cover the warning, both mapping shapes and a re-scan after adding a mapping

## Comments

**2026-12-09 (agent):** Implemented on branch `03-unrecognized-files-and-custom-mappings`.
- Skipping unrecognized files with a warning already worked from tickets 01–02. The warning now also suggests adding a column mapping for the folder.
- New optional `columns:` key per account in `config.yaml`: `date`, `description`, and either `amount` or both `debit` and `credit`. It is checked at load time, so a wrong shape or an unknown key is a `ConfigError` that names the problem.
- When a folder has a mapping, its files skip format detection and the bank/type check. The header row is the first row that contains every mapped column name, in any order and position.
- Sign rule: a single `amount` is taken as-is (money out negative). With `debit`/`credit`, a debit is money out and a credit is money in, whichever sign the bank writes them with.
- A mapping that doesn't fit a file skips that file with a warning that names the missing column(s).
- Skipped files are never recorded as imported, so they import on the next re-scan once a mapping is added (tested).
- Limits: mapped files must use MM/DD/YYYY dates (XLSX date cells are fine), and there is no option to flip issuer-signed card amounts. Both are left for later if needed.
- Real-data re-check unchanged: 16 files, 1,194 transactions, no warnings.
