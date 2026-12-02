# Feature Specification: BAC Checking Account Monthly Transactions Layout Support

**Feature Branch**: `002-bac-checking-monthly-layout` (branch not created; the repository is on `main`)

**Created**: 2026-12-02

**Status**: Draft

**Input**: User description: "I want to give support to the following PDF template. I'm giving you a real example of what the format looks like, you must create an adapter that corresponds to the right bank (BAC) based on this file: 1126 DEB_BAC_COLONES.PDF"

## Context

BAC issues its colones checking account statements in a layout titled **"Transacciones del mes"**. This layout is different from the BAC checking layout the app already imports (the one with a "CUADRO RESUMEN" block, a "Cuenta IBAN" line, and a "SALDO AL CORTE" footer). The new layout has its own header, a running balance column, a two-letter movement code column, a per-code summary table, and a four-page structure. Users who upload this statement today cannot import it reliably, so the app does not identify it as a BAC checking statement.

The reference sample is a November 2026 colones checking statement, four pages long: three pages of transactions and one summary page.

## Clarifications

### Session 2026-12-02

- Q: Should the BAC credit card ECO statement (titled "TARJETA DE CREDITO", with lettered sections A to G, US$ columns, and interest and points blocks) be specified as a new layout inside this spec, or as its own feature spec? → A: Its own feature spec (003). This spec stays limited to the BAC colones checking account layout. The credit card layout is out of scope here.
- Q: Should the BAC dollar checking statements ("DEB_DOLARES") be included in this spec, or deferred to a later spec? → A: Include them only if they use this layout. Checked against a sample: they use the existing "CUADRO RESUMEN" layout, not this one. They are therefore out of scope here and are already covered by the existing BAC checking import.
- Q: When an amount is stored, should a debit be a negative number and a credit a positive one, or should every amount be positive with a separate debit/credit field? → A: Debit is negative, credit is positive (signed amount). The sign alone gives the direction; the summary totals compare the magnitudes of debits and credits separately.
- Q: When the summary table is compared with the import, should counts and totals include rows flagged for review, or only imported rows? → A: Imported rows only. Any difference is shown together with the flagged rows that explain it.
- Q: When one row's printed balance does not match the balance chain, should the following rows be checked from that row's own amount, or from its printed balance? → A: From the row's own amount. Only the row whose balance is wrong is flagged; later rows continue the chain and still import.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Import a BAC colones checking statement in the monthly transactions layout (Priority: P1)

A user with a BAC colones checking account uploads its monthly statement PDF in the "Transacciones del mes" layout. The app identifies it as a BAC checking statement, reads the account's currency and period from the header, and imports every movement in the transaction table in printed order. Each movement carries its date, reference, movement code, description, amount, direction (debit or credit), and running balance. The header block, the balance block, the summary table, and the footer are not imported as movements.

**Why this priority**: This is the reported gap. Without it, the user's monthly colones checking statement cannot be imported, which blocks the account's main use.

**Independent Test**: Upload the reference statement. Confirm the imported movement count and the debit and credit totals against the statement's own summary table. Both must match with a difference of 0.00.

**Acceptance Scenarios**:

1. **Given** the reference statement, **When** the user uploads it, **Then** the app identifies it as a BAC checking statement in this layout on the first upload, with no manual selection by the user.
2. **Given** the reference statement, **When** the import completes, **Then** 59 movements are imported: 52 debits and 7 credits, which match the summary table's counts.
3. **Given** the imported debit movements, **When** their amounts are summed, **Then** the total equals 2,649,374.79, the summary table's printed debit total. **And** the imported credit movements total 2,609,176.48, the printed credit total.
4. **Given** a debit movement, **When** it is imported, **Then** its amount is stored as a negative number (money leaving the account). A credit is stored as a positive number (money entering the account), per FR-005.
5. **Given** the header, balance block, summary table, and footer lines of the statement, **When** the import completes, **Then** none of those lines appear as movements.

---

### User Story 2 - Check that the running balance reconciles row by row (Priority: P2)

Each movement row prints the account balance after that movement. The user expects the import to confirm that the balance moves correctly from one row to the next, so that a missed or misread row is noticed rather than silently accepted. Because the statement does not print an opening balance, the import derives it from the first row.

**Why this priority**: The running balance is the only per-row check this layout gives. It catches dropped or misread amounts that the section totals alone would not show.

**Independent Test**: Upload the reference statement. Starting from the derived opening balance, apply each row's debit or credit in order. Every row's printed balance must match the computed balance, and the final computed balance must equal the last printed balance.

**Acceptance Scenarios**:

1. **Given** the reference statement, **When** the import derives the opening balance from the first row and applies every row in order, **Then** each row's printed balance matches, and the final balance is 828,405.88.
2. **Given** a row whose printed balance does not match the balance computed from the row before it, **When** the import completes, **Then** that row is flagged for review, and the readable rows are still imported.
3. **Given** a row that shows a negative balance (the account is overdrawn at that point), **When** it is imported, **Then** the balance is recorded as negative and the row is not treated as unreadable.

---

### User Story 3 - Read the summary table and flag mismatches (Priority: P3)

The statement ends with a summary table that gives, for each movement code, the number of debits and credits and their amounts, plus a totals line. The user expects the import to compare its own results with this table, and to show the user the reason for any difference.

**Why this priority**: This check confirms that no rows were dropped, but the statement is already usable without it.

**Independent Test**: Upload the reference statement. For each movement code, the imported count and amount must match its line in the summary table, and the totals line must match the overall totals.

**Acceptance Scenarios**:

1. **Given** the reference statement, **When** the import checks its results against the summary table, **Then** every code's imported count and amount match the printed values, with a difference of 0.00.
2. **Given** a statement where a row was flagged for review, **When** the summary check runs, **Then** the mismatch is shown together with the flagged row that explains it, and the check passes once that row is reviewed.

---

### User Story 4 - Keep the existing BAC checking layout and BAC credit working (Priority: P4)

Users who already import the earlier BAC checking layout ("CUADRO RESUMEN") and BAC credit card statements continue to import them with the same results as today. A statement in this new layout is not identified as either of them, and a statement in either earlier layout is not identified as this one.

**Why this priority**: The change must not break statements that already import correctly.

**Independent Test**: Re-import the existing BAC checking and BAC credit test statements. Results must match their current expected output, and the layout identification must not change.

**Acceptance Scenarios**:

1. **Given** an earlier-layout BAC checking statement, **When** it is imported after this change, **Then** its rows, amounts, dates, and sign convention are the same as before.
2. **Given** a BAC credit card statement or a Promerica statement, **When** it is uploaded, **Then** it is not identified as this layout.

---

### Edge Cases

- **Reference numbers repeat**: The same reference appears on several movements (for example, three movements on the same day share one reference). The reference is not a unique identifier, so movements must not be merged or dropped because their references match.
- **Descriptions are cut off**: Descriptions are truncated at about 24 characters, spaces are sometimes printed as underscores, and accented letters appear (for example, "Uñas" and "Música"). The description is kept as printed and is not expanded or corrected.
- **Two number formats**: Movement amounts use thousands separators (for example, "1,190,939.41"). The summary table's totals line prints the same kind of number without separators (for example, "2649374.79"). Both formats must be read correctly.
- **Zero in the other column**: Each row shows "0.00" in the column that does not apply. That zero is ignored, and the non-zero column sets the direction.
- **Row with both or neither amount**: A row with amounts in both columns, or in neither, is flagged for review and not guessed.
- **Overdrawn balance**: A running balance can go negative (printed with a leading minus sign). It is a valid balance, not a read error.
- **Pages**: The statement runs across several pages. The header block repeats on each page, and the transaction table continues across page breaks. Rows must be imported in printed order with none lost or duplicated at a page break.
- **Summary-only page**: The last page can contain only the summary table and no movements. It must not produce movements or errors.
- **Pending amounts**: The "Retenidos y diferidos" amount is printed as a separate figure. Pending amounts are not movements and are not imported as rows.
- **Row dated outside the period**: A movement dated outside the statement's "Fecha desde" to "Fecha hasta" period is flagged for review rather than silently accepted.
- **Unknown movement code**: A two-letter code that is not in the summary table is imported with its code kept as printed. It is not guessed, and it is not treated as an error.
- **Header balance differs from the last row**: The header's "Saldo disponible" is printed as of the generation date, which can differ from the balance on the last row of the period. The import does not use the header balance to reconcile the period (see Assumptions).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST identify a statement in this layout as a BAC checking statement by its printed content, with no manual selection by the user. It MUST NOT identify BAC credit card statements, Promerica statements, or the earlier BAC checking layout as this layout.
- **FR-002**: The system MUST read the account currency from the header's "Moneda" field and record it on each imported movement. This layout covers colones (CRC) statements.
- **FR-003**: The system MUST import every movement row from the transaction table, across all pages, in printed order, with none dropped and none duplicated.
- **FR-004**: The system MUST record each movement's date (day/month/year), reference, movement code, description as printed, amount, and direction (debit or credit).
- **FR-005**: The system MUST store a debit as a negative amount (money leaving the account) and a credit as a positive amount (money entering the account). The sign of the stored amount gives the direction.
- **FR-006**: The system MUST NOT import as movements any lines from the header, the "Balance de la cuenta" block, the summary table, the totals line, the pending amounts, or the footer.
- **FR-007**: The system MUST record each movement's running balance as printed, including negative balances.
- **FR-008**: The system MUST derive the opening balance from the first row (its printed balance, plus its debit, minus its credit) and check each row's printed balance against the balance computed from the previous row. A mismatch MUST flag that row for review and keep it out of the imported movements. The chain then continues from the mismatched row's own amount (not its printed balance), so only that row is flagged.
- **FR-009**: The system MUST read the summary table's per-code counts and amounts, and its totals line, and compare them with its own imported movements only (flagged rows are not counted). Counts are compared as counts, and debit and credit amounts are compared as magnitudes (unsigned), each separately. Any difference MUST be shown with the flagged rows that explain it.
- **FR-010**: The system MUST read amounts with thousands separators and amounts without them, and treat a "0.00" in the non-applicable column as no amount.
- **FR-011**: The system MUST report any movement row it cannot read (a missing or unreadable date, reference, code, or amount; both or neither amount present; a date outside the period) as unreadable and place it in a flagged list the user can review. Readable rows are still imported, the statement is not rejected, and no unreadable row is silently dropped or guessed.
- **FR-012**: A flagged row is reviewed when the user either corrects it so it imports as a movement, or dismisses it as not a movement. Dismissed rows remain in the statement record.
- **FR-013**: The system MUST NOT treat repeated reference numbers as duplicates. A movement is a duplicate only under the existing duplicate-handling rules for imports.
- **FR-014**: The system MUST keep each description as printed, including truncations and underscores, and MUST NOT correct or expand it.
- **FR-015**: The system MUST show a human-readable label for each known movement code, using the summary table's labels (CP, TS, MD, TF, PE, PT, MC, MN). A code that is not known is kept as printed (FR-011 does not apply to it).
- **FR-016**: The system MUST keep importing the earlier BAC checking layout and BAC credit statements with the same results as before this change.
- **FR-017**: The system MUST keep the original PDF under the existing source-PDF retention rule: released when the import is finalized, and kept while any flagged row is unreviewed. A statement with unreviewed flagged rows MUST NOT be finalized.

### Key Entities *(include if feature involves data)*

- **Statement**: One monthly BAC checking statement in this layout. Has an account (masked for display), a currency, a period (start and end dates), and a generation date. It is one import unit.
- **Movement**: One row from the transaction table. Has a date, a reference, a movement code, a description, an amount, a direction (debit or credit), a running balance, and a review status (imported or flagged).
- **Movement code**: One of the two-letter codes printed on each movement (for example, purchase, SINPE transfer, debit or credit miscellaneous, fund transfer, payroll, credit card payment, ATM withdrawal). Each code has a label from the summary table.
- **Summary table**: The per-code counts and amounts printed at the end of the statement, plus its totals line. It is used to check the imported movements and is not itself a movement.
- **Balance check**: The derived opening balance, the per-row running balance check, and the result of comparing the final balance with the last printed balance.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For the reference statement, 59 movements are imported (52 debits and 7 credits), with a difference of 0.00 between the imported debit total (2,649,374.79) and the printed debit total, and between the imported credit total (2,609,176.48) and the printed credit total.
- **SC-002**: For the reference statement, every movement code's imported count and amount match its line in the summary table, with a difference of 0.00.
- **SC-003**: For the reference statement, the running balance check passes on all 59 rows. The derived opening balance is 868,604.19, and the final computed balance is 828,405.88, which matches the last printed balance.
- **SC-004**: For the reference statement, zero summary, header, or footer lines appear as movements, and zero movements are dropped or duplicated.
- **SC-005**: The reference statement is identified as this layout on the first upload, with no manual selection by the user.
- **SC-006**: Every earlier-layout BAC checking statement and BAC credit statement in the existing test set imports with the same rows and amounts as before this change, with zero differences.
- **SC-007**: Every movement the import cannot read appears in the user's flagged list, with none silently dropped, and the readable movements of the same statement are still imported.

## Assumptions

- The reference statement represents this layout. Other months add rows but use the same header, columns, codes, and summary table. The sample used for testing is a real statement, so it is not committed to the repository. Test fixtures for this layout are synthetic, following the project's existing rule for statement fixtures.
- This feature covers colones (CRC) checking statements in this layout. Dollar checking statements (the "DEB_DOLARES" files) are out of scope for this feature. A sample uses the existing "CUADRO RESUMEN" layout, not this one, so they are not part of this feature. BAC credit card statements (including the ECO "TARJETA DE CREDITO" layout) are out of scope and are specified separately in feature 003.
- The earlier BAC checking layout ("CUADRO RESUMEN") is a separate template and stays as it is. This feature adds a second template for the BAC checking account. It does not replace the first.
- The printed "Saldo en libros" (book balance) is the disponible balance plus the "Retenidos y diferidos" pending amount. Pending amounts are shown for information only and are not imported as movements.
- The header's "Saldo disponible" is printed as of the generation date (02/12/2026 in the reference). It can differ from the balance on the last movement of the period. The period reconciliation therefore uses the movement rows and the summary table, not the header balance.
- The sign convention is defined in FR-005: debits are negative and credits are positive. No currency conversion is applied.
- The movement code labels come from the summary table. The label for code "MN" is garbled in the printed sample ("common.label.bankaccount.state.XLSReport.movem"). It is treated as an ATM withdrawal, based on its description ("RET. S/TARJETA ATM"). This needs confirmation against another month's statement.
- Duplicate handling for a statement imported twice follows the existing import rules, unchanged by this feature.
- Existing import behavior for other banks, the statement upload flow, and the display of imported statements is unchanged by this feature. Presentation of flagged rows and of the summary check reuses the existing review flow.
