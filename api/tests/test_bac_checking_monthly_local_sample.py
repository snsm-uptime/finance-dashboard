"""Local-only check against the reference BAC checking statement (spec 002, T052).

Reads the statement path from BAC_CHECKING_SAMPLE_PDF and is skipped when it is unset.
The real PDF must never be committed or placed under api/tests/fixtures/ (AD-11).
Run it with the file kept outside the repository:

    BAC_CHECKING_SAMPLE_PDF=/path/outside/repo/statement.pdf uv run pytest \
        tests/test_bac_checking_monthly_local_sample.py -q
"""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

import pytest
from adapters.bank.bac_checking_monthly.adapter import BacCheckingMonthlyAdapter

_SAMPLE_ENV = "BAC_CHECKING_SAMPLE_PDF"
_sample_path = os.environ.get(_SAMPLE_ENV)

pytestmark = pytest.mark.skipif(
    not _sample_path or not Path(_sample_path).is_file(),
    reason=f"{_SAMPLE_ENV} is not set to a readable PDF",
)


@pytest.fixture(scope="module")
def result():
    assert _sample_path is not None
    return BacCheckingMonthlyAdapter().parse_statement(Path(_sample_path).read_bytes())


def test_reference_row_counts(result) -> None:
    debits = [m for m in result.movements if m.line.amount < 0]
    credits = [m for m in result.movements if m.line.amount > 0]
    assert len(result.movements) == 59
    assert len(debits) == 52
    assert len(credits) == 7
    assert not result.flagged


def test_reference_totals(result) -> None:
    debit_total = -sum((m.line.amount for m in result.movements if m.line.amount < 0), Decimal(0))
    credit_total = sum((m.line.amount for m in result.movements if m.line.amount > 0), Decimal(0))
    assert debit_total == Decimal("2649374.79")
    assert credit_total == Decimal("2609176.48")


def test_reference_balance_chain(result) -> None:
    assert result.chain.opening_balance == Decimal("868604.19")
    assert result.chain.closing_balance == Decimal("828405.88")
    assert result.chain.mismatches == []


def test_reference_summary_check_passes(result) -> None:
    assert result.summary_check == []
