# Research: BAC Checking Monthly Transactions Layout

**Date**: 2026-12-02 · **Plan**: [plan.md](./plan.md)

Each decision below is either verified against the reference sample (local, read-only probe, not committed) or taken from existing project code. Items marked **Open** are recommendations to confirm during `/speckit-tasks`.

## R1. Row parsing: read amounts from the right end of each line

- **Decision**: Parse each text line with a right-anchored pattern: date `DD/MM/YYYY`, reference digits, two-letter code, description, then exactly three amounts (Débito, Crédito, Balance). Do not use x-position geometry.
- **Rationale**: The three amount columns are always printed on every row (the unused debit or credit column shows `0.00`), so the last three amount tokens are unambiguous. Geometry was the approach `bac_debit` needed because its row had one amount. Here it adds calibration risk for no gain.
- **Verified**: local probe with pdfplumber `extract_text()` on the reference sample found 59 date-led lines and 59 parsed rows. Debit sum 2,649,374.79 and credit sum 2,609,176.48 match the printed `Totales` line exactly.
- **Alternatives rejected**: x-position ranges (as in `bac_debit`): unneeded complexity, and AD-28 warns the ranges drift page to page.

## R2. Detection: content-only, with the sample's filename in mind

- **Decision**: `detect()` ignores the filename and sniffs the first page for `Transacciones del mes` **and** `Balance de la cuenta`.
- **Rationale**: `1126 DEB_BAC_COLONES.PDF` contains `bac` and `deb`, so `bac_debit.detect` (filename rule) and `bac_credit.detect` (`bac` in filename) both match on filename alone. `detect_bank_adapter` then falls through to content. A filename-matching new adapter would make that pass ambiguous and fail loudly. Content-only avoids this.
- **Checked against the other adapters**: `bac_debit` requires `CUADRO RESUMEN` (absent from the sample); `bac_credit` requires `ESTADO DE CUENTA BAC CREDITO` (absent). Expected content-pass result for the sample: exactly one match (this adapter). Covered by a test.
- **Risk**: the ECO credit card statement prints `Movimientos de la tarjeta de crédito`, not the marker, so it is not captured. Covered by a negative test using the ECO fixture if one exists; otherwise the existing tests cover `bac_credit`.

## R3. Partial import: follow Promerica's `parse_statement`, not `fail_parse`

- **Decision**: Expose `parse_statement(bytes) -> BacCheckingParseResult(rows, flagged, section_totals, notes)`. `parse(bytes)` keeps the `BankAdapter` contract (rows only, fail loud on any flagged row), matching `PromericaAdapter.parse`. `import_session` already uses `parse_statement` when an adapter has it (`application/import_session.py` around line 203).
- **Rationale**: The spec requires readable rows to import with unreadable rows flagged (FR-011). `fail_parse` raises `InvalidCanonicalLineError`, and its evidence is display-only ("Still no candidate rows"), so a single bad row would reject the whole statement. That contradicts FR-011 and SC-007.
- **Alternatives rejected**: raising from `parse` with partial rows (the `bac_debit` style): would drop readable rows.

## R4. Dedup hints: references repeat, so do not trust them

- **Decision**: `external_ref=None` and `ref_quality=None` (absent). Dedup identity stays with the domain.
- **Rationale**: The sample reuses references across rows (for example, three movements on one day share one reference). `REF_QUALITIES` (stable, derived, absent) is a hint and must not be treated as a key (AD-18). Leaving it absent is the safe default.
- **Open**: confirm in `domain/canonical_line.py` what `ref_quality="derived"` means before using it. Not needed for the first version.

## R5. Balance-mismatch rows: flagged, not imported

- **Decision**: A row whose printed balance does not equal the balance computed from the previous row is flagged for review (reason `balance mismatch`) and is **not** emitted as a `CanonicalLine`. The chain then continues from the mismatched row's own amount (not its printed balance), so only that row is flagged.
- **Rationale**: FR-008 (clarified 2026-12-02) says the mismatched row is flagged and kept out of the imported movements. Importing a row whose amount the balance chain contradicts risks importing a wrong amount. Continuing from the row's own amount keeps one bad row from flagging every row after it. Promerica's flagged rows are also never `CanonicalLine`s.
- **Resolved**: The owner confirmed the held-out rule in the 2026-12-02 clarification session (FR-008). The summary check (FR-009) compares imported rows only, so a held-out row shows up as an explained difference.

## R6. Opening balance: derived from the first readable row

- **Decision**: Opening balance = printed balance of the first row + its debit − its credit. If the first row is flagged, the chain restarts at the first later row whose balance is readable and the earlier rows are not checked. The result is recorded as a note.
- **Verified**: derived opening 868,604.19 on the reference sample; final computed balance 828,405.88 equals the printed last balance.

## R7. Movement codes: keep codes, labels not in the canonical row

- **Decision**: The adapter's result carries each row's two-letter code (`movement_code`) and the summary table's label map. `CanonicalLine` gets no new field.
- **Rationale**: `CanonicalLine` has no category or code field, and changing the core contract is out of scope for a new bank. FR-015 (labels) is a display concern; the code is kept on the parse result for the review UI.
- **Open (confirm)**: How the review UI should show codes is not decided. This plan only guarantees the code is available on the parse result. Showing it in the UI is a follow-up unless you want it in this feature.
- **Label**: `MN` is garbled in the printed sample. Treat it as an ATM withdrawal from its description (`RET. S/TARJETA ATM`), per the spec Assumptions.

## R8. Registration and identity

- **Decision**: `bank_id = "bac"` (same as `bac_credit` and `bac_debit`), `product_id = "bac_debit"` (same colones checking product), `account_kind = "checking"`.
- **Rationale**: This is one product with a second layout, so one product id keeps routing and reporting consistent.
- **Risk (open)**: `detect_bank_adapter` raises `AmbiguousBankAdapterError` when an explicit override matches more than one adapter. `bank_id="bac"` is already shared by two adapters, so an override of `bac` is already ambiguous. Adding a third does not change that behavior, but it should be checked in the API layer before merge. Also confirm that nothing keys on `product_id` uniqueness.

## R9. Split: single statement chunk

- **Decision**: `split()` returns the whole PDF as one chunk, like `bac_debit`.
- **Rationale**: The reference sample is one statement over 4 pages. `Transacciones del mes` appears on every page, so it cannot mark statement boundaries. The spec covers one statement per upload. A multi-statement bundle is not in scope.

## R10. Page continuity

- **Decision**: Rows are parsed page by page in printed order, and page headers (repeated per page) are skipped by the date-led rule. The summary page has no date-led lines, so no rows come from it.
- **Verified**: 59 rows across pages 1 to 3, with page 4 producing none.

## Summary of open items for /speckit-tasks

1. R5: resolved by FR-008 (clarified 2026-12-02): a balance-mismatch row is held out (not imported).
2. R7: confirm whether the review UI must show movement codes in this feature.
3. R8: check the `bac` override ambiguity in the API layer and any `product_id` uniqueness assumption.
4. R4: confirm the meaning of `ref_quality` values before any future use.
