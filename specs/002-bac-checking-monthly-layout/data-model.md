# Data Model: BAC Checking Monthly Transactions Layout

**Date**: 2026-12-02 · **Plan**: [plan.md](./plan.md) · **Research**: [research.md](./research.md)

No database schema change. The entities below are the adapter's parse result. Only `CanonicalLine` crosses into the domain, through the existing import pipeline.

## Statement (parse-time header)

| Field | Source on the statement | Type | Rule |
|-------|-------------------------|------|------|
| `iban` | `Cuenta:` line | string | Normalized (spaces removed). Optional for matching; absent is not an error. |
| `currency` | `Moneda:` line | ISO 4217 | Only `CRC` is accepted for this layout. Anything else is a fail-loud parse error. |
| `period_start` | `Fecha desde:` | ISO date | Required. Used to flag out-of-period rows (spec Edge Cases). |
| `period_end` | `Fecha hasta:` | ISO date | Required. Same as above. |
| `generated_at` | `Fecha de generación:` | ISO datetime | Informational. |

## MovementRow (one readable row)

Parsed from a date-led line with exactly three amounts. Maps to `CanonicalLine`:

| Field | Source | Mapping to `CanonicalLine` |
|-------|--------|----------------------------|
| `date` | row date `DD/MM/YYYY` | `posted_date` (ISO date string) |
| `reference` | row reference | not used (R4: repeats are not keys) |
| `movement_code` | two-letter code | not in `CanonicalLine` (R7); kept on the parse result |
| `description` | description as printed | `normalized_description` (unchanged, spec FR-014) |
| `debit` | Débito column | sign source: debit → `LINE_TYPE_WITHDRAWAL`, amount negative |
| `credit` | Crédito column | credit → `LINE_TYPE_DEPOSIT`, amount positive |
| `balance` | Balance column | used for the chain check (R5, R6); not in `CanonicalLine` |
| `currency` | header | `currency` |

**Amount rule**: exactly one of `debit` and `credit` is non-zero. Both zero, or both non-zero, makes the row unreadable (flagged). `amount = -debit` or `+credit`, as `Decimal`.

**Validation**: `validate_canonical_line()` runs on every emitted row (existing, fail loud on bad currency or type).

## FlaggedRow (unreadable or unverifiable row)

Never a `CanonicalLine`. Same shape as Promerica's `FlaggedRow`:

| Field | Type | Notes |
|-------|------|-------|
| `raw_text` | string | The printed line, as read |
| `page` | int | 1-based page number |
| `reason` | string | One of: `missing amount`, `both or neither amount`, `unreadable date`, `date outside period`, `balance mismatch`, `unknown structure` |
| `review_status` | `unreviewed` \| `fixed` \| `dismissed` | Starts `unreviewed`; the import session moves it (spec FR-012) |

**Reasons map to spec rules**: `missing amount`, `unreadable date`, `both or neither amount` → FR-011. `balance mismatch` → FR-008 (R5). `date outside period` → spec Edge Cases.

## SectionTotal (per movement code, from the summary page)

| Field | Type | Notes |
|-------|------|-------|
| `code` | two-letter string | e.g. `CP`, `TS`, `MD`, `TF`, `PE`, `PT`, `MC`, `MN` |
| `label` | string | From the summary table (`MN` treated as ATM withdrawal, R7) |
| `debit_count`, `debit_amount` | int, `Decimal` | Printed debit count and amount |
| `credit_count`, `credit_amount` | int, `Decimal` | Printed credit count and amount |

Plus the statement `Totales` line: `debit_count`, `debit_amount`, `credit_count`, `credit_amount`. This line prints amounts **without** thousands separators (for example `2649374.79`), so the amount parser must accept both formats.

**Check rules (spec FR-009, clarified 2026-12-02)**: only imported rows are counted; flagged rows are not. For each code, the debit count and debit magnitude (absolute sum), and the credit count and credit magnitude, must each equal the printed values. The totals line must equal the sum over all codes and over all imported rows, per direction. A mismatch is shown together with the flagged rows that explain it.

## BalanceChain (validation result)

| Field | Type | Notes |
|-------|------|-------|
| `opening_balance` | `Decimal` | Derived from the first readable row (R6) |
| `closing_balance` | `Decimal` | Last computed balance |
| `printed_last_balance` | `Decimal` | Balance column of the last row |
| `mismatches` | list of row indexes | Each becomes a `balance mismatch` FlaggedRow (R5) |

**Note**: The header's `Saldo disponible` is not part of the chain. It is printed as of the generation date and can differ (spec Assumptions).

## Reference sample: expected values (test oracle, not committed as data)

These values come from the local probe on the reference statement. The golden test uses **synthetic** values with the same shape, because the real statement must not be committed (AD-11).

| Quantity | Value |
|----------|-------|
| Movement rows | 59 (52 debit, 7 credit) |
| Debit total | 2,649,374.79 |
| Credit total | 2,609,176.48 |
| Derived opening balance | 868,604.19 |
| Closing balance | 828,405.88 |
| Balance mismatches | 0 |
