# One signed amount in integer cents, money out negative, on every account

Every transaction is stored as one integer number of cents from the owner's point of view: money out is negative and money in is positive, on checking and credit card accounts alike. Each bank format converts its own convention when it is parsed. Card exports often show purchases as positive, and a mapped file may have separate debit and credit columns. Integer cents avoid float rounding in totals that must match the bank's own summaries to the cent. One sign rule means spend, income, transfer pairing and subscriptions need no per-bank or per-account-type logic.

Changing this later would mean converting every stored amount, so it is fixed.
