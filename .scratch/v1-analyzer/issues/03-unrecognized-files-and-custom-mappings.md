# 03: Unrecognized files and custom column mappings

**What to build:** A file whose format the app doesn't recognize is skipped with a warning in the UI that names the file, instead of breaking the import. The owner can add a column mapping for that subfolder in `config.yaml` (date column, description column, and either one amount column or separate debit and credit columns), and the next re-scan imports it.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] An unrecognized file is skipped, and the import report and UI show a warning with the file name and reason
- [ ] Other files in the same re-scan still import
- [ ] A custom mapping with one amount column imports correctly
- [ ] A custom mapping with separate debit and credit columns imports correctly, with the common sign rule
- [ ] A custom mapping for a subfolder takes precedence over automatic format detection
- [ ] An invalid mapping (for example a column that doesn't exist) produces a clear warning
- [ ] A file skipped as unrecognized is not marked as imported, so it imports once a mapping is added
- [ ] Tests through `Ledger` cover the warning, both mapping shapes and a re-scan after adding a mapping
