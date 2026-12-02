# Tasks: BAC Checking Account Monthly Transactions Layout Support

**Input**: Design documents from `/specs/002-bac-checking-monthly-layout/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, quickstart.md

**Tests**: Included. `_bmad-output/project-context.md` (AD-15) requires red → green TDD for parsers, and plan.md and quickstart.md depend on the tests. Write each story's tests first and confirm they fail before implementing.

**Organization**: Tasks are grouped by user story (spec.md priorities P1 to P4) so each story can be implemented and tested on its own.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: US1 to US4, mapping to spec.md user stories
- All paths are relative to the repository root

## Shared references

- Adapter pattern to mirror: `api/adapters/bank/bac_debit/adapter.py` (detect/split/parse, error handling)
- Partial-import pattern to mirror: `api/adapters/bank/promerica/adapter.py` (`FlaggedRow`, `parse_statement`, `parse` that fails loud on any flagged row, around lines 215 to 380)
- Shared helpers: `api/adapters/bank/_shared.py` (`sniff_content_marker`, `fail_parse`, `parse_amount_field`)
- Canonical row: `api/domain/canonical_line.py` (`CanonicalLine`, `validate_canonical_line`)
- Line types: `api/domain/line_types.py` (`LINE_TYPE_WITHDRAWAL`, `LINE_TYPE_DEPOSIT`)
- Fixture generator to mirror: `api/scripts/generate_bac_debit_fixture.py`
- Design: `plan.md`, `research.md` (R1 to R10), `data-model.md`

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Package skeleton and synthetic fixtures that every story's tests use.

- [X] T001 Create the package file `api/adapters/bank/bac_checking_monthly/__init__.py` with a module docstring only. The export line is added in T015.
- [X] T002 [P] Create the fixture generator `api/scripts/generate_bac_checking_monthly_fixture.py`, modeled on `api/scripts/generate_bac_debit_fixture.py`. It uses fpdf, writes to `api/tests/fixtures/pdf/`, and invents every value. Holder name: `SYNTHETIC HOLDER`. IBAN: `CR00 0000 0000 0000 0000 00`. No real name, account, or amount.
- [X] T003 Define the clean synthetic statement in `api/scripts/generate_bac_checking_monthly_fixture.py`: two pages of movements, then a summary page. Include the header lines `Transacciones del mes`, `Cuenta: CR00...`, `Moneda: CRC`, `Fecha desde:01/11/2026 Fecha hasta:30/11/2026`, `Fecha de generación:`, and `Balance de la cuenta`. Use the column header `Fecha Referencia Codigó Descripción Debito Créditos Balance`. Repeat the header on page 2. Build a running balance chain from a synthetic opening balance. Include at least two rows that share one reference number on the same date, and at least one overdrawn (negative) balance. The summary page holds the `Resumen de estado de cuenta` table (one line per code) and a `Totales` line printed without thousands separators.
- [X] T004 [P] Add a defects variant to `api/scripts/generate_bac_checking_monthly_fixture.py`, written to `api/tests/fixtures/pdf/bac_checking_monthly_defects.pdf`. It contains one row with no amount, one row with both debit and credit non-zero, one row whose printed balance is wrong, one row with an unreadable date, one row dated outside the period, and one amount line with no date. Every other row is valid.
- [X] T005 Run `cd api && uv run python scripts/generate_bac_checking_monthly_fixture.py` to write both PDFs. Verify each PDF opens with pdfplumber and the text is extractable.
- [X] T006 Create `api/tests/fixtures/pdf/bac_checking_monthly_synthetic_goldens.py` with the expected rows (date ISO string, amount as a string, currency `CRC`, `line_type`, normalized description as printed), the per-code summary, the `Totales` values, the derived opening balance, and the closing balance. Include an expected row count. Values come from the generator, not from running the adapter.
- [X] T007 [P] Create `api/tests/fixtures/pdf/bac_checking_monthly_defects_goldens.py` with the expected readable rows, and for each defect row the expected reason (`missing amount`, `both or neither amount`, `unreadable date`, `balance mismatch`, `date outside period`, `unknown structure`).

**Checkpoint**: Two synthetic PDFs and their goldens exist. No real data appears in any file.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Detection, header parsing, amount parsing, and registration. Every user story depends on these.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T008 Write failing detection tests in `api/tests/test_bac_checking_monthly_adapter.py`. Cover: (a) the new fixture is detected with `filename=""`; (b) the `bac_debit` and `bac_credit` fixtures are NOT detected by the new adapter; (c) the new fixture is NOT detected by `BacDebitAdapter` or `BacCreditAdapter`; (d) detection ignores the filename, so `detect(filename="1126 DEB_BAC_COLONES.PDF", content_sample=b"")` returns False. Run the file and confirm the tests fail.
- [X] T009 Write failing header tests in `api/tests/test_bac_checking_monthly_adapter.py`. Cover: `Cuenta:` normalized to `CR00000000000000000000` (spaces removed); `Moneda: CRC` accepted; `Moneda: USD` fails loud (raises `InvalidCanonicalLineError`) because this layout covers colones only; `Fecha desde:` and `Fecha hasta:` parsed as ISO dates from `DD/MM/YYYY`.
- [X] T010 Write a failing amount test in `api/tests/test_bac_checking_monthly_adapter.py`. Cover: `1,190,939.41` → `Decimal("1190939.41")`; `2649374.79` (no separators, the Totales format) → `Decimal("2649374.79")`; `0.00` → `Decimal("0.00")`; `-53,197.16` → `Decimal("-53197.16")`. Assert the result is a `Decimal`, never a `float`.
- [X] T011 Implement the adapter skeleton in `api/adapters/bank/bac_checking_monthly/adapter.py`: class `BacCheckingMonthlyAdapter` with `bank_id = "bac"`, `product_id = "bac_debit"`, `account_kind = "checking"`. Use no filename check. `detect(*, filename, content_sample)` ignores `filename` and returns True only when the first page contains both `Transacciones del mes` and `Balance de la cuenta`, checked with `sniff_content_marker` from `api/adapters/bank/_shared.py` (one call per marker). Return False for empty `content_sample`.
- [X] T012 Implement `split(pdf_bytes)` in `api/adapters/bank/bac_checking_monthly/adapter.py`. Return `[pdf_bytes]` (research R9: one statement per upload). Wrap pdfplumber open errors in `fail_parse("Could not read statement PDF.", gap_raw=...)`, as `bac_debit` does.
- [X] T013 Implement header parsing in `api/adapters/bank/bac_checking_monthly/adapter.py`: `Cuenta:` (IBAN, spaces removed), `Moneda:` (must be `CRC`, otherwise fail loud), `Fecha desde:` and `Fecha hasta:` (`DD/MM/YYYY` to ISO date). Missing `Moneda:` or period raises `fail_parse` with a clear message. Make T009 pass.
- [X] T014 Implement `parse_amount(raw: str) -> Decimal` in `api/adapters/bank/bac_checking_monthly/adapter.py`. Strip thousands separators, keep the sign, and use `Decimal` only. Make T010 pass. Rule: money is `Decimal` only, never `float` (AD-5).
- [X] T015 Export the adapter from `api/adapters/bank/bac_checking_monthly/__init__.py`. Register it in `api/adapters/bank/__init__.py`: add the import and append `BacCheckingMonthlyAdapter()` to `ADAPTERS`, after the existing three entries.
- [X] T016 Add a test in `api/tests/test_bac_checking_monthly_adapter.py` that `detect_bank_adapter(ADAPTERS, override=None, filename="1126 DEB_BAC_COLONES.PDF", content_sample=<new fixture bytes>)` resolves to `BacCheckingMonthlyAdapter`. Confirm it passes with T008 to T015 in place. The filename matches both `bac_debit` and `bac_credit`, so resolution must come from content.

**Checkpoint**: Detection, header, and amount parsing work. The adapter is registered. The real-sample filename resolves by content.

---

## Phase 3: User Story 1 - Import a BAC colones checking statement in the monthly transactions layout (Priority: P1) 🎯 MVP

**Goal**: Every movement row on the statement is imported, in order, with its date, reference, code, description, amount, direction, and currency. Header, summary, and footer lines are not imported. Unreadable rows are flagged and do not block the readable rows.

**Independent Test**: Parse the clean synthetic fixture and compare the result with its goldens row for row. Parse the defects fixture and confirm that readable rows import and each defect is flagged with its reason.

### Tests for User Story 1 (write first, confirm they fail) ⚠️

- [X] T017 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that `parse()` on the clean fixture returns exactly the golden rows, in printed order. Each row checks `posted_date` (ISO), `amount` (string of the `Decimal`), `currency` (`CRC`), `line_type`, and `normalized_description` (as printed, FR-014).
- [X] T018 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py`: a debit is `LINE_TYPE_WITHDRAWAL` with a negative amount, and a credit is `LINE_TYPE_DEPOSIT` with a positive amount. The `0.00` in the other column is ignored (FR-005, FR-010).
- [X] T019 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that no header, `Balance de la cuenta`, `Resumen de estado de cuenta`, `Totales`, per-code summary line, or footer text appears among the rows (FR-006, SC-004).
- [X] T020 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that two rows sharing one reference number and one date are both kept, and that each row has `external_ref=None` and `ref_quality=None` (research R4, FR-013).
- [X] T021 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that rows on page 2 follow page 1 in order, with none lost or duplicated at the page break (FR-003).
- [X] T022 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` for the defects fixture. `parse_statement()` returns the readable rows plus flagged rows with reasons `missing amount` and `both or neither amount`. `parse()` on the same input raises `InvalidCanonicalLineError` (FR-009, FR-011, SC-007).
- [X] T023 [P] [US1] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that a date-led line with an unreadable date is flagged with reason `unreadable date`, and that its readable neighbours are still imported.

### Implementation for User Story 1

- [X] T024 [US1] Define the result dataclasses in `api/adapters/bank/bac_checking_monthly/adapter.py`, modeled on `PromericaParseResult`: `FlaggedRow` (`raw_text`, `page`, `reason`, `review_status` defaulting to `unreviewed`), and `BacCheckingParseResult` (`rows`, `flagged`, plus fields added in US2 and US3). Mirror the field names in `data-model.md`.
- [X] T025 [US1] Implement movement-row parsing in `api/adapters/bank/bac_checking_monthly/adapter.py`. Classify each line: a line that does not start with `DD/MM/YYYY` is not a row (header, summary, footer) and is skipped. A date-led line is parsed right-anchored: date, reference, two-letter code, description, then exactly three amounts (Débito, Crédito, Balance). Research R1 explains why this avoids geometry. Make T017 and T019 pass.
- [X] T026 [US1] Map each readable movement to a `CanonicalLine` in `api/adapters/bank/bac_checking_monthly/adapter.py`. Set `posted_date` (ISO), `amount` (negative for debit, positive for credit), `currency` (from the header), `product_id`, `line_type`, and `normalized_description` (as printed). Set `external_ref=None` and `ref_quality=None`. Call `validate_canonical_line` on every row. Make T018 and T020 pass.
- [X] T027 [US1] Flag unreadable date-led lines in `api/adapters/bank/bac_checking_monthly/adapter.py` with the reasons in `data-model.md`: `missing amount` (fewer than three amounts), `both or neither amount` (both debit and credit non-zero, or both zero), `unreadable date` (date does not parse). Flagged rows are never `CanonicalLine`s. Make T022 and T023 pass.
- [X] T028 [US1] Implement `parse_statement(statement_bytes)` in `api/adapters/bank/bac_checking_monthly/adapter.py`, returning `BacCheckingParseResult` with the readable rows and the flagged rows. Use pdfplumber page text, page by page, in order (FR-010). Wrap open failures with `fail_parse`.
- [X] T029 [US1] Implement `parse(statement_bytes)` in `api/adapters/bank/bac_checking_monthly/adapter.py`, following the `PromericaAdapter.parse` pattern. Call `parse_statement`. If any row is flagged, raise `InvalidCanonicalLineError` with the first flagged row's text and reason. Otherwise return the rows.

**Checkpoint**: User Story 1 works on its own. The clean fixture matches its goldens, and the defects fixture imports the readable rows with its defects flagged.

---

## Phase 4: User Story 2 - Check that the running balance reconciles row by row (Priority: P2)

**Goal**: The running balance is checked on every row. The opening balance is derived from the first row. A row whose balance does not follow from the previous row is flagged, and the readable rows still import.

**Independent Test**: Parse the clean fixture and check that the derived opening balance and closing balance match the goldens, with zero mismatches. Parse the defects fixture and confirm the wrong-balance row is flagged with reason `balance mismatch`.

### Tests for User Story 2 (write first, confirm they fail) ⚠️

- [X] T030 [P] [US2] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that the derived opening balance equals the golden value (opening = printed balance of the first row + its debit − its credit), that every row's balance matches the computed balance, and that the final computed balance equals the last printed balance (FR-008, SC-003).
- [X] T031 [P] [US2] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that a row with a wrong printed balance is flagged with reason `balance mismatch`, is not in `rows`, and the readable rows around it still import (FR-008, research R5).
- [X] T032 [P] [US2] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that a negative running balance (overdrawn) is parsed as a negative `Decimal` and is not flagged (FR-007, spec Edge Cases).
- [X] T033 [P] [US2] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that when the first row is flagged, the chain restarts at the first later row with a readable balance, and the restart is recorded as a note (research R6).
- [X] T034 [P] [US2] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that a row dated outside `Fecha desde`–`Fecha hasta` is flagged with reason `date outside period` (spec Edge Cases).

### Implementation for User Story 2

- [X] T035 [US2] Implement the balance chain in `api/adapters/bank/bac_checking_monthly/adapter.py`. Derive the opening balance from the first readable row (research R6). For each row, compare its printed balance with the previous computed balance ± its amount. A mismatch becomes a `balance mismatch` flagged row and is excluded from `rows` (research R5). Make T030, T031, and T033 pass.
- [X] T036 [US2] Add a `BalanceChain` result (`opening_balance`, `closing_balance`, `printed_last_balance`, `mismatches`) to `BacCheckingParseResult` in `api/adapters/bank/bac_checking_monthly/adapter.py`, following `data-model.md`. Make T030 pass.
- [X] T037 [US2] Implement the period check in `api/adapters/bank/bac_checking_monthly/adapter.py`: a row dated outside `period_start` to `period_end` is flagged with reason `date outside period`. Read the header before the rows. Make T034 pass.
- [X] T038 [US2] Confirm that the negative balance in T032 passes with the existing sign handling in `api/adapters/bank/bac_checking_monthly/adapter.py`. Do not flag negative balances (FR-007).

**Checkpoint**: User Stories 1 and 2 both work. The balance chain reconciles on the clean fixture, and mismatches are flagged.

---

## Phase 5: User Story 3 - Read the summary table and flag mismatches (Priority: P3)

**Goal**: The per-code summary table and its totals line are read. The imported rows are compared with them, and any difference is reported together with the flagged rows that explain it.

**Independent Test**: For the clean fixture, every code's imported count and sum match the summary, with a difference of 0.00. For the defects fixture, the mismatch is reported with its flagged rows as the reason.

### Tests for User Story 3 (write first, confirm they fail) ⚠️

- [X] T039 [P] [US3] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that the summary parse returns one `SectionTotal` per code with the golden counts and amounts. Cover the garbled `MN` label (treated as an ATM withdrawal, per spec Assumptions).
- [X] T040 [P] [US3] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that the `Totales` line parses with no thousands separators (for example `2649374.79`) to the same `Decimal` as the formatted amount (FR-010).
- [X] T041 [P] [US3] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that the summary check passes on the clean fixture (no mismatches) and, on the defects fixture, reports each code whose imported count or sum differs, with the flagged rows listed as its reason (FR-009, SC-002).
- [X] T042 [P] [US3] Write a failing test in `api/tests/test_bac_checking_monthly_adapter.py` that each row returned by `parse_statement` carries its two-letter `movement_code`, and that `CanonicalLine` has no such field (research R7).

### Implementation for User Story 3

- [X] T043 [US3] Implement the summary parser in `api/adapters/bank/bac_checking_monthly/adapter.py`: lines matching `^([A-Z]{2}) (.+?) (\d+) (\S+) (\d+) (\S+)$` on the summary page become `SectionTotal` records (code, label, debit count and amount, credit count and amount). Include a code-to-label map with `MN` → ATM withdrawal. Make T039 pass.
- [X] T044 [US3] Parse the `Totales` line in `api/adapters/bank/bac_checking_monthly/adapter.py` with `parse_amount` (T014), so both separator formats work. Make T040 pass.
- [X] T045 [US3] Implement the summary check in `api/adapters/bank/bac_checking_monthly/adapter.py`. Compare each code's imported count and sum with its `SectionTotal`, and the totals line with the overall sums. Return mismatches, and attach the flagged rows that explain each one (FR-009). Make T041 pass.
- [X] T046 [US3] Carry `movement_code` on each row in `parse_statement`'s result in `api/adapters/bank/bac_checking_monthly/adapter.py`, without adding it to `CanonicalLine` (research R7). Make T042 pass.
- [X] T047 [US3] Add the summary result (`section_totals`, `summary_check`) to `BacCheckingParseResult` in `api/adapters/bank/bac_checking_monthly/adapter.py`.

**Checkpoint**: User Stories 1 to 3 work. The summary check matches on the clean fixture and explains mismatches on the defects fixture.

---

## Phase 6: User Story 4 - Keep the existing BAC checking layout, BAC credit, and Promerica working (Priority: P4)

**Goal**: The earlier BAC checking layout, BAC credit, and Promerica statements keep importing with unchanged results. A statement in this layout is not claimed by them, and they do not claim this one.

**Independent Test**: The existing adapter test suites pass unchanged. Detection of each existing fixture resolves to its own adapter.

### Tests for User Story 4 (write first, confirm they fail or pass as noted) ⚠️

- [X] T048 [P] [US4] Write a test in `api/tests/test_bac_checking_monthly_adapter.py` that `detect_bank_adapter` resolves the existing `bac_debit_synthetic.pdf` fixture to `BacDebitAdapter` and the `bac_credit_synthetic.pdf` fixture to `BacCreditAdapter`, with the new adapter in `ADAPTERS` (spec SC-006).
- [X] T049 [P] [US4] Write a test in `api/tests/test_bac_checking_monthly_adapter.py` that the new adapter's `detect` returns False for every existing fixture in `api/tests/fixtures/pdf/` that is not this layout, including `promerica_synthetic.pdf`, `promerica_newer_layout_synthetic.pdf`, and `promerica_parse_failure_mixed.pdf` (spec FR-001, SC-005).

### Implementation for User Story 4

- [X] T050 [US4] Make T048 and T049 pass. If any existing fixture is wrongly claimed, tighten the markers in `api/adapters/bank/bac_checking_monthly/adapter.py` (not the other adapters). Do not change `bac_debit`, `bac_credit`, or `promerica`.
- [X] T051 [US4] Run the unchanged existing suites: `cd api && uv run pytest tests/test_bac_debit_adapter.py tests/test_bac_adapter.py tests/test_promerica_adapter.py tests/test_bac_credit_fixture_acceptance.py -q`. Record the result. These files must not be edited.

**Checkpoint**: All four user stories work. The existing layouts are unchanged.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Real-sample check, lint, and validation.

- [X] T052 [P] Create `api/tests/test_bac_checking_monthly_local_sample.py`. The test reads a file path from the environment variable `BAC_CHECKING_SAMPLE_PDF` and is skipped when the variable is unset. It asserts the data-model.md reference values: 59 rows (52 debit, 7 credit), debit total 2,649,374.79, credit total 2,609,176.48, opening balance 868,604.19, closing balance 828,405.88, and zero balance mismatches. The real PDF must never be committed or placed under `api/tests/fixtures/` (AD-11).
- [X] T053 [P] Run lint on the new files: `cd api && uv run ruff check adapters/bank/bac_checking_monthly scripts/generate_bac_checking_monthly_fixture.py tests/test_bac_checking_monthly_adapter.py tests/test_bac_checking_monthly_local_sample.py`. Fix all findings.
- [X] T054 Run the quickstart validation in `specs/002-bac-checking-monthly-layout/quickstart.md`, steps 1 to 3, and record the outcome for each step.
- [ ] T055 Run quickstart step 4 locally against the reference statement, with `BAC_CHECKING_SAMPLE_PDF` set to a path outside the repository. Confirm the expected values in data-model.md.
- [ ] T056 Confirm the open decisions in `specs/002-bac-checking-monthly-layout/research.md` with the owner: R5 (balance-mismatch rows held out), R7 (whether the review UI shows codes in this feature), and R8 (the `bac` override ambiguity in the API layer). If R5 changes, update FR-008 in `spec.md` and the tests in T031 and T035.
- [X] T057 Confirm that `git status` shows only the intended files: the new package, the generator, the fixtures and goldens, the new tests, and the edit to `api/adapters/bank/__init__.py`. No probe scripts, no real PDFs, and no edits to the existing adapters.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies. T002 and T004 can run in parallel, and T005 depends on both.
- **Foundational (Phase 2)**: Depends on Setup. Blocks all user stories.
- **User Stories (Phases 3 to 6)**: All depend on Foundational. US1 is the MVP. US2 and US3 build on the row parsing from US1. US4 can start once Foundational is done, because it only checks detection.
- **Polish (Phase 7)**: Depends on the user stories being complete.

### User Story Dependencies

- **US1 (P1)**: After Foundational. No dependency on other stories.
- **US2 (P2)**: After US1, because the balance chain runs on the rows parsed in US1.
- **US3 (P3)**: After US1, because the summary check compares the rows parsed in US1. It can run in parallel with US2 if the two stories edit different functions.
- **US4 (P4)**: After Foundational, because it only checks detection and existing suites.

### Within Each User Story

- Tests come first and must fail before implementation.
- Result dataclasses before the parsing that fills them.
- Parsing before the `CanonicalLine` mapping and the flagging.

### Parallel Opportunities

- Setup: T002 and T004 in parallel; then T006 and T007 in parallel.
- US1 tests: T017 to T023 can be written in parallel (all in one test file, so they are independent functions).
- US2 tests: T030 to T034 in parallel.
- US3 tests: T039 to T042 in parallel.
- US4 tests: T048 and T049 in parallel.

---

## Parallel Example: User Story 1

```bash
# Write all US1 tests together (confirm they fail):
Task: T017 clean fixture rows match goldens
Task: T018 signs and direction
Task: T019 no header/summary/footer rows
Task: T020 repeated reference kept, external_ref None
Task: T021 page-break continuity
Task: T022 defects fixture flagged and partial import
Task: T023 unreadable date flagged
```

---

## Implementation Strategy

### MVP First (User Story 1 only)

1. Complete Phase 1: Setup (fixtures and goldens).
2. Complete Phase 2: Foundational (detection, header, amounts, registration).
3. Complete Phase 3: User Story 1.
4. **STOP and VALIDATE**: run the US1 tests, and confirm the clean fixture matches its goldens and the defects fixture imports the readable rows.

### Incremental Delivery

1. Setup + Foundational: detection works, adapter registered.
2. US1: rows import with flags (MVP).
3. US2: balance chain reconciles and flags mismatches.
4. US3: summary check explains mismatches.
5. US4: regression check, and the existing suites pass unchanged.
6. Polish: real-sample check, lint, and the open decisions.

---

## Notes

- [P] tasks touch different functions or files, or have no dependency on an incomplete task.
- Every task names an exact file path.
- Money is `Decimal` only (AD-5). Amounts are strings at the boundary.
- Synthetic data only in the repository (AD-11). The real statement is used only through `BAC_CHECKING_SAMPLE_PDF`, outside the repo.
- Stop at each checkpoint to validate the story on its own.
