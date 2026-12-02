# Quickstart: Validate BAC Checking Monthly Transactions Layout

**Plan**: [plan.md](./plan.md) · **Data model**: [data-model.md](./data-model.md) · **Research**: [research.md](./research.md)

This guide proves the feature end to end. It does not contain implementation code.

## Prerequisites

- Python 3.12+ and `uv` (project tooling in `api/`)
- Postgres 16 is only needed for the integration step (the adapter tests do not need it)
- A **local** copy of a real statement, kept outside the repository, for the manual check in step 4. Never commit it.

## 1. Regenerate the synthetic fixture

```bash
cd api
uv run python scripts/generate_bac_checking_monthly_fixture.py
```

Expected: `tests/fixtures/pdf/bac_checking_monthly_synthetic.pdf` is written. Its values are invented. Re-running produces the same bytes.

## 2. Run the adapter test suite (red → green)

```bash
cd api
uv run pytest tests/test_bac_checking_monthly_adapter.py -q
```

Expected:
- Detection: the new fixture is detected by content. The existing `bac_debit` and `bac_credit` fixtures are **not** detected by the new adapter. The new fixture is **not** detected by `bac_debit` or `bac_credit`.
- Parsing: rows match the goldens row for row, with `Decimal` amounts and the correct sign (debit negative, credit positive).
- Partial import: an unreadable row appears in `flagged`, and the readable rows are still returned. `parse()` fails loud on the same input.
- Balance chain: a row with a wrong printed balance is flagged as `balance mismatch` and is not emitted as a row.
- Totals: per-code counts and sums match the goldens' summary.

## 3. Run the existing adapter and import suites (no regressions)

```bash
cd api
uv run pytest tests/test_bac_debit_adapter.py tests/test_bac_adapter.py tests/test_promerica_adapter.py tests/test_bac_credit_fixture_acceptance.py -q
```

Expected: unchanged results. These cover the earlier BAC checking layout, BAC credit, and Promerica (spec User Story 4, SC-006).

## 4. Manual check on a real statement (local only)

Use a real colones checking statement from your own files, outside the repository. Upload it through the normal import flow, or run the adapter directly from a scratch directory.

Expected outcome for the reference November 2026 statement:

| Check | Expected |
|-------|----------|
| Layout identified on first upload | Yes, without choosing a bank manually |
| Movement rows imported | 59 (52 debit, 7 credit), 0 flagged |
| Debit total | 2,649,374.79 |
| Credit total | 2,609,176.48 |
| Balance chain | 0 mismatches; opening 868,604.19; closing 828,405.88 |
| Summary check | Per-code counts and sums match the printed table |

If any check fails, the imported statement shows the mismatch with its flagged rows. It is not silently accepted.

## 5. Type and lint gates

```bash
cd api
uv run ruff check adapters/bank/bac_checking_monthly scripts/generate_bac_checking_monthly_fixture.py tests/test_bac_checking_monthly_adapter.py
```

Expected: no errors. The project locks `ruff` 0.14.7 in `api/pyproject.toml`; no type checker is configured.

## Done when

- Steps 2 and 3 pass in CI, using only synthetic fixtures (project gate, AD-11).
- Step 4 passes on the reference statement, if you run it locally.
- The open items in `research.md` are resolved or accepted.
