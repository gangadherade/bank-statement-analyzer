# 13: Citi checking and card formats, CSV and XLSX

**What to build:** Re-scan recognizes Citi checking and Citi card exports from their column headers, in `.csv` and `.xlsx`, converts amounts to the common sign rule (money out negative, money in positive), and skips pending rows with the skipped count in the import report. Split out of 02, which built the Bank of America formats.

**Blocked by:** 02

**Status:** needs-info

- [ ] Real column headers for a Citi checking export and a Citi card export (owner to provide the header line only, no transaction rows)
- [ ] How pending rows are marked in each Citi export (Citi card CSVs are commonly documented with a `Status` column, `Cleared` / `Pending`, but this must be confirmed against a real file)
- [ ] Both Citi formats recognized and imported in CSV and XLSX, with sign handling
- [ ] Pending rows skipped; `ImportReport` gains a pending-skipped count shown in the UI
- [ ] Tests through `Ledger` for each Citi format in both file types, sign handling and pending skipping

## Comments

**2026-12-09 (agent):** The owner currently has only Bank of America accounts in `config.yaml` and no Citi files, so there are no real headers to build from. Left as needs-info until a Citi export exists.
