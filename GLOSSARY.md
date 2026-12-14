# Bank Statement Analyzer

A personal, fully local ledger that pulls one owner's bank exports into one place, categorizes every transaction and shows where the money goes. "Owner" is the single person whose money this is; there are no other users.

## Accounts and importing

**Account**:
One bank account the owner holds, either a checking account or a credit card account. Personal and business accounts are one pool.
_Avoid_: card (on its own), profile

**Account folder**:
The folder that holds one account's statement files; its name is how the app knows which account a file belongs to.
_Avoid_: subfolder, directory

**Statement file**:
One CSV or Excel export downloaded from a bank for one account.
_Avoid_: statement, export, upload

**Column mapping**:
The owner's description of which columns in an unrecognized statement file hold the date, description and amount (or debit and credit), set per account folder.
_Avoid_: custom format, schema

**Re-scan**:
Reading every account folder and importing any statement file not seen before. It only happens when the owner asks.
_Avoid_: sync, refresh, upload

**Import report**:
The summary of one re-scan: files imported and skipped, transactions added, duplicates dropped, transfers detected, and warnings.

**Duplicate**:
A transaction that has already been imported from an overlapping statement file of the same account, with the same date, amount and description.
_Avoid_: double, repeat

## Transactions

**Transaction**:
One posted line from a statement file: account, date, signed amount and description. Pending lines are never transactions.
_Avoid_: entry, row, line item

**Money out / money in**:
The direction of a transaction from the owner's point of view, on every kind of account. Money out is negative and money in is positive.
_Avoid_: debit/credit (they mean opposite things on checking and card statements)

**Description**:
The text of a transaction exactly as the bank wrote it.
_Avoid_: memo, raw merchant

**Merchant**:
The cleaned-up name of who a transaction was with, derived from its description, so that every store and spelling of one business is the same merchant.
_Avoid_: payee, vendor, normalized description

## Categories and rules

**Category**:
Where a transaction's money belongs. Either a group or a subcategory, written as a path such as `Food › Groceries`. A transaction has exactly one.
_Avoid_: tag, label, bucket

**Group**:
A top-level category. It can hold subcategories, and transactions can sit in the group itself.
_Avoid_: parent, top category

**Subcategory**:
A category inside a group. There is no third level.

**Uncategorized**:
Having no category. It is the absence of one, not a category itself.
_Avoid_: Other, Misc

**Rule**:
"Transactions from this merchant go to this category", applied to each transaction when it is imported.

**Starter rule**:
A rule that came with the app for a common merchant. It matches any merchant containing its name as whole words.
_Avoid_: default rule, built-in rule

**Learned rule**:
A rule created by a correction. It matches exactly one merchant and wins over starter rules.
_Avoid_: custom rule, user rule

**Correction**:
The owner choosing a transaction's category by hand. It changes that transaction and teaches a learned rule for its merchant, which applies to future imports only.
_Avoid_: recategorization, override, edit

**Review queue**:
The transactions still waiting for the owner: those that are uncategorized and not part of a transfer pair.
_Avoid_: inbox, todo list, uncategorized list

## Counting money

**Spend**:
Money that counts as spent: every counted transaction on a credit card account, plus money out of a checking account. A card credit is negative spend.
_Avoid_: expense (the Income vs expense view's "expense" column is spend), outflow, cost

**Income**:
Money into a checking account that counts as earned.
_Avoid_: revenue, deposits (not every deposit is income)

**Net**:
Income minus spend for a period.
_Avoid_: savings, profit

**Counted**:
Taking part in spend and income. A transaction is counted unless it is in a transfer pair, in a Transfer category or in a Not income category.

**Card credit**:
Money in on a credit card account that isn't a payoff, such as a return, a merchant refund or cashback. It is negative spend in its merchant's category, never income.
_Avoid_: refund income, card income

**Not income**:
A marker on a group whose categories hold deposits that aren't earnings, such as a reimbursement or a tax refund. Their transactions are not counted.

**Transfer category**:
A category in a group marked Transfer, for moving money that detection missed. Its transactions are not counted.
_Avoid_: manual transfer

## Transfers

**Transfer pair**:
Two of the owner's transactions found to be one movement of money between their own accounts: one money out and one money in, equal amounts, at most 5 days apart. A transaction is in at most one pair, and a paired transaction is not counted.
_Avoid_: match, link, detected transfer (that is the view's name)

**Card payoff**:
A transfer pair from a checking account to a credit card account, with payment wording on at least one side.
_Avoid_: card payment, bill payment, autopay

**Own-account move**:
A transfer pair from one checking account to another.
_Avoid_: internal transfer, sweep

**Undo (a pair)**:
The owner saying a transfer pair is wrong. Both transactions are counted again, and that pair is never detected again.
_Avoid_: unpair, delete pair

## Subscriptions

**Subscription**:
A merchant the owner pays on a steady cadence for about the same amount, detected from their charges. It includes bills, not only services.
_Avoid_: recurring charge, membership

**Cadence**:
How often a subscription charges: weekly, monthly or annual.
_Avoid_: frequency, period, interval

**Dismissed subscription**:
A merchant the owner has said is not a subscription. It stays hidden from the Subscriptions view until it is restored.
_Avoid_: hidden, ignored, false positive

## Viewing

**Date range**:
The period every view covers, chosen from a preset (This month, Last month, YTD, Last 12 months, All time) or as custom dates. YTD is the default.
_Avoid_: period, filter, window
