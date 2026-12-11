# Accounting Rules & Financial Integrity

1. **Double-Entry Balance:** Every posted `JournalEntry` must satisfy `SUM(lines.debit) == SUM(lines.credit)` with at least two lines.
2. **Decimal Precision Only:** All monetary columns use PostgreSQL `NUMERIC(19, 4)` (`DecimalField(max_digits=19, decimal_places=4)`) and Python `Decimal`. Floating-point arithmetic is prohibited.
3. **Immutability:** Posted journal entries cannot be edited or deleted. Corrections are executed via `reverse_journal_entry()` creating an offsetting mirror entry.
4. **Period Controls:** `AccountingPeriod` status `CLOSED` rejects ordinary postings unless explicitly flagged as an authorized adjustment.
5. **Idempotency & Concurrency:** `idempotency_key` unique constraints prevent duplicate journals and duplicate M-Pesa/payment postings; `select_for_update()` locks rows during payment allocation and reversal.
6. **Separation of Billing & Collection:** Fee invoicing (`StudentInvoice`) and payment collection (`Payment`) + allocation (`PaymentAllocation`) are distinct operations, preserving historical invoice values when fee structures change.
