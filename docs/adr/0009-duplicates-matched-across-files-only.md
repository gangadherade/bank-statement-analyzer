# Duplicates: exact match against what is stored, counting copies

A statement file is skipped if its SHA-256 matches a file already imported, so a renamed copy is caught. Within a new file, a row is dropped as a duplicate only if the same account already has a stored transaction with the same date, amount and exact description. Matching counts copies: two identical coffees in a new file, overlapping a stored file with one, add one more. Repeats within one statement are real purchases and are kept.

The description must match exactly, not by merchant. A bank that rewrites a description between exports will produce a duplicate, but two genuinely different transactions are never merged.
