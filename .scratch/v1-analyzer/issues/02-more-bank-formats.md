# 02: More bank formats: BoA card, Citi checking and card, CSV and XLSX

**What to build:** Re-scan recognizes Bank of America card exports and Citi checking and card exports automatically from their columns, in both `.csv` and `.xlsx`. Each format's amounts are converted to the common sign rule, so spend and income work the same for every bank. Pending transactions are skipped; only posted ones are imported.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] BoA checking, BoA card, Citi checking and Citi card are each recognized from their column headers
- [ ] `.xlsx` files are imported as well as `.csv`
- [ ] Each format's amounts are converted to the common rule (money out negative, money in positive) for both checking and card accounts
- [ ] Pending rows are detected for each format and skipped, and the skipped count is in the import report
- [ ] Sample files use real column headers with made-up rows (ask the owner for the headers if they aren't available)
- [ ] Tests through `Ledger` cover every format in both CSV and XLSX, sign handling and pending-row skipping
