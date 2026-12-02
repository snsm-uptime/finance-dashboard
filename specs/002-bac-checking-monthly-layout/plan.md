# Implementation Plan: BAC Checking Account Monthly Transactions Layout Support

**Branch**: `002-bac-checking-monthly-layout` (not created; repository is on `main`) | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-bac-checking-monthly-layout/spec.md`

## Summary

Add a second BAC checking-account statement template, the "Transacciones del mes" layout, as a new bank adapter alongside the existing BAC checking adapter (`bac_debit`, "CUADRO RESUMEN" layout). The adapter identifies the layout by its printed content, reads the currency and period from the header, and imports each movement row with its amount, direction, and printed running balance. It returns readable rows plus flagged rows (the same partial-import shape Promerica uses), and checks the rows against the running balance and the per-code summary table. No database schema change is needed.

**Verified approach** (local probe against the reference sample, not committed): the text of each movement line ends with three amounts (Débito, Crédito, Balance). Parsing those from the right end of the line, with no column geometry, reads all 59 movement rows. Debits and credits match the printed totals (2,649,374.79 and 2,609,176.48). The running balance chain reconciles on all 59 rows, from a derived opening balance of 868,604.19 to a closing balance of 828,405.88.

## Technical Context

**Language/Version**: Python 3.12+ (`api/`, per project-context.md)

**Primary Dependencies**: pdfplumber 0.11.x (text extraction), existing hexagonal `api/` domain (`CanonicalLine`, `ParseEvidence`), `adapters/bank/_shared.py` helpers

**Storage**: No change. The adapter emits `CanonicalLine` rows; persistence and dedup are owned by the domain at commit (AD-18). No Alembic migration.

**Testing**: pytest (`api/tests`), synthetic PDF fixtures with goldens under `api/tests/fixtures/pdf/`. Parsers follow red → green TDD (AD-15).

**Target Platform**: Linux server, Docker Compose `api` service (existing)

**Project Type**: web-service backend (hexagonal `api/`); the UI is unchanged because it reads the import session through the existing review flow.

**Performance Goals**: Not specified in the spec. A statement is about 60 rows over 4 pages, so the existing import timing applies. No new target.

**Constraints**: `Decimal` money only, never `float` (AD-5). Amounts serialized as strings at the API boundary (existing). No real statements, names, or account numbers in the repository, including fixtures and goldens (AD-11). Adapters must not commit, touch lists or membership, or call other adapters (AD-1, AD-16). Fail loud on ambiguous detection (NFR-8).

**Scale/Scope**: One colones checking product, one new layout, about 60 rows per monthly statement. The dollar checking statements use the existing layout and are out of scope (spec Clarifications, Session 2026-12-02).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is still the unfilled template (placeholder principles), so it defines no gates. The rules applied come from `_bmad-output/project-context.md`:

- Hexagonal boundaries: adapter only, no domain imports of pdfplumber. **PASS** (design: adapter-local parsing; domain untouched).
- Money `Decimal`, no `float`; amounts as strings at the boundary. **PASS** (design section below).
- New bank = adapter + fixtures, not core forks. **PASS** (new package plus registration in `adapters/bank/__init__.py`; no core edits).
- Synthetic-only fixtures and goldens, no PII. **PASS** (fixture generator invents all values).
- Parsers TDD red → green. **PASS** (tests written before the adapter; see quickstart).
- Fail loud on unknown detection; never silently drop rows. **PASS** (unreadable rows flagged; detection content-only, see research R2).
- Dedup identity owned by the domain, adapter hints only (AD-18). **PASS** (`ref_quality` absent; see research R4).

Result: no violations. Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/002-bac-checking-monthly-layout/
├── spec.md              # Feature specification (with Clarifications)
├── plan.md              # This file
├── research.md          # Phase 0 output: decisions and verified probes
├── data-model.md        # Phase 1 output: parsed entities and validation rules
├── quickstart.md        # Phase 1 output: validation run guide
├── checklists/
│   └── requirements.md  # Spec quality checklist
└── tasks.md             # Phase 2 output (/speckit-tasks; NOT created here)
```

`contracts/` is intentionally not created. The only interface is the existing `BankAdapter` protocol and the partial-import shape already used by Promerica. No external API, endpoint, or schema changes, so there is no new contract to document.

### Source Code (repository root)

```text
api/
├── adapters/bank/
│   ├── __init__.py                       # MODIFY: register BacCheckingMonthlyAdapter in ADAPTERS
│   └── bac_checking_monthly/             # NEW package
│       ├── __init__.py
│       └── adapter.py                    # NEW: detect / split / parse / parse_statement
├── scripts/
│   └── generate_bac_checking_monthly_fixture.py   # NEW: synthetic PDF generator (fpdf)
└── tests/
    ├── test_bac_checking_monthly_adapter.py       # NEW: unit + contract + golden tests
    └── fixtures/pdf/
        ├── bac_checking_monthly_synthetic.pdf          # NEW: generated, synthetic values only
        └── bac_checking_monthly_synthetic_goldens.py   # NEW: expected rows, flags, totals
```

**Structure Decision**: Follow the existing bank-adapter layout (`adapters/bank/<name>/adapter.py` with `__init__.py`, fixture generator in `scripts/`, goldens next to the PDF), mirroring `bac_debit`. This is the single-project backend layout; no UI files change.

## Complexity Tracking

No constitution violations to justify.
