# Learned rules apply to future imports only

A correction changes the one transaction the owner corrected and saves (or replaces) a learned rule for its merchant. It never re-categorizes existing transactions, including other past transactions from the same merchant. Editing or deleting a rule on the Settings page doesn't either. Rewriting history would silently undo earlier hand corrections and move totals for months the owner has already reviewed. The cost is that older transactions from that merchant may still need correcting one by one.

## Considered options

- Re-apply rules to all past transactions: rejected, because it overwrites earlier corrections.
- Offer a "re-apply to past" button: not in v1.
