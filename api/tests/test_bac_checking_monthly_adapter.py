"""Adapter tests for the BAC colones checking "Transacciones del mes" layout (spec 002).

Runs against the synthetic fixtures via pdfplumber, not fakes. Written before the
adapter (AD-15, red → green). Every value is synthetic (AD-11).
"""

from __future__ import annotations

import importlib.util
from dataclasses import fields
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from adapters.bank import ADAPTERS
from adapters.bank.bac_checking_monthly.adapter import (
    BacCheckingMonthlyAdapter,
    MovementRow,
    parse_amount,
)
from adapters.bank.bac_credit.adapter import BacCreditAdapter
from adapters.bank.bac_debit.adapter import BacDebitAdapter
from application.bank_adapters import detect_bank_adapter
from domain.canonical_line import CanonicalLine
from domain.errors import InvalidCanonicalLineError
from domain.line_types import LINE_TYPE_DEPOSIT, LINE_TYPE_WITHDRAWAL
from scripts import generate_bac_checking_monthly_fixture as gen

_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "pdf"
_CLEAN_PATH = _FIXTURE_DIR / "bac_checking_monthly_synthetic.pdf"
_DEFECTS_PATH = _FIXTURE_DIR / "bac_checking_monthly_defects.pdf"
_DEBIT_PATH = _FIXTURE_DIR / "bac_debit_synthetic.pdf"
_CREDIT_PATH = _FIXTURE_DIR / "bac_credit_synthetic.pdf"
_CLEAN_GOLDENS = "bac_checking_monthly_synthetic_goldens.py"
_DEFECTS_GOLDENS = "bac_checking_monthly_defects_goldens.py"


def _load_goldens(name: str):
    spec = importlib.util.spec_from_file_location(name, _FIXTURE_DIR / name)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


_clean = _load_goldens(_CLEAN_GOLDENS)
_defects = _load_goldens(_DEFECTS_GOLDENS)


@pytest.fixture
def adapter() -> BacCheckingMonthlyAdapter:
    return BacCheckingMonthlyAdapter()


@pytest.fixture
def clean_bytes() -> bytes:
    return _CLEAN_PATH.read_bytes()


@pytest.fixture
def defects_bytes() -> bytes:
    return _DEFECTS_PATH.read_bytes()


# --- T008: detection ---------------------------------------------------------


def test_new_fixture_detected_by_content_with_empty_filename(adapter, clean_bytes) -> None:
    assert adapter.detect(filename="", content_sample=clean_bytes) is True


def test_detection_ignores_filename(adapter, clean_bytes) -> None:
    assert adapter.detect(filename="anything-else.pdf", content_sample=clean_bytes) is True


def test_bac_debit_and_bac_credit_fixtures_not_detected_by_new_adapter(adapter) -> None:
    assert adapter.detect(filename="", content_sample=_DEBIT_PATH.read_bytes()) is False
    assert adapter.detect(filename="", content_sample=_CREDIT_PATH.read_bytes()) is False


def test_new_fixture_not_detected_by_bac_debit_or_bac_credit(clean_bytes) -> None:
    assert BacDebitAdapter().detect(filename="", content_sample=clean_bytes) is False
    assert BacCreditAdapter().detect(filename="", content_sample=clean_bytes) is False


def test_filename_alone_never_detects(adapter) -> None:
    assert adapter.detect(filename="1126 DEB_BAC_COLONES.PDF", content_sample=b"") is False


# --- T009: header --------------------------------------------------------------


def test_header_fields_parsed(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    assert result.iban == _clean.EXPECTED_IBAN
    assert result.currency == _clean.EXPECTED_CURRENCY
    assert result.period_start == _clean.EXPECTED_PERIOD_START
    assert result.period_end == _clean.EXPECTED_PERIOD_END


def test_moneda_usd_fails_loud(adapter, monkeypatch) -> None:
    monkeypatch.setattr(gen, "CURRENCY", "USD")
    usd_bytes = gen.build_clean()
    with pytest.raises(InvalidCanonicalLineError):
        adapter.parse_statement(usd_bytes)


def test_missing_moneda_fails_loud(adapter, monkeypatch) -> None:
    monkeypatch.setattr(gen, "CURRENCY", "")
    with pytest.raises(InvalidCanonicalLineError):
        adapter.parse_statement(gen.build_clean())


# --- T010: amounts --------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1,190,939.41", Decimal("1190939.41")),
        ("2649374.79", Decimal("2649374.79")),
        ("0.00", Decimal("0.00")),
        ("-53,197.16", Decimal("-53197.16")),
    ],
)
def test_parse_amount_returns_decimal(raw: str, expected: Decimal) -> None:
    value = parse_amount(raw)
    assert isinstance(value, Decimal)
    assert value == expected


# --- T016: registration and content resolution ------------------------------


def test_registered_in_adapters_list() -> None:
    assert any(isinstance(a, BacCheckingMonthlyAdapter) for a in ADAPTERS)


def test_real_sample_filename_resolves_by_content(clean_bytes) -> None:
    resolved = detect_bank_adapter(
        ADAPTERS,
        override=None,
        filename="1126 DEB_BAC_COLONES.PDF",
        content_sample=clean_bytes,
    )
    assert isinstance(resolved, BacCheckingMonthlyAdapter)


# --- T017 to T023: movement rows (User Story 1) -------------------------------


def _assert_golden_row(line: CanonicalLine, golden: dict[str, str]) -> None:
    assert line.posted_date == golden["posted_date"]
    assert str(line.amount) == golden["amount"]
    assert line.currency == golden["currency"]
    assert line.line_type == golden["line_type"]
    assert line.normalized_description == golden["normalized_description"]


def test_parse_returns_golden_rows_in_printed_order(adapter, clean_bytes) -> None:
    rows = adapter.parse(clean_bytes)
    assert len(rows) == _clean.EXPECTED_ROW_COUNT
    for line, golden in zip(rows, _clean.EXPECTED_ROWS, strict=True):
        _assert_golden_row(line, golden)


def test_debit_is_withdrawal_negative_and_credit_is_deposit_positive(adapter, clean_bytes) -> None:
    rows = adapter.parse(clean_bytes)
    first_credit = rows[0]
    first_debit = rows[1]
    assert first_credit.line_type == LINE_TYPE_DEPOSIT
    assert first_credit.amount > 0
    assert first_debit.line_type == LINE_TYPE_WITHDRAWAL
    assert first_debit.amount < 0


def test_no_header_summary_or_footer_rows(adapter, clean_bytes) -> None:
    rows = adapter.parse(clean_bytes)
    assert len(rows) == _clean.EXPECTED_ROW_COUNT
    banned = ("Balance", "Resumen", "Totales", "Transacciones", "Cuenta", "Moneda", "Fecha")
    for line in rows:
        assert not any(word in line.normalized_description for word in banned)


def test_repeated_reference_rows_are_all_kept(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    shared = [m for m in result.movements if m.reference == "000000102"]
    assert len(shared) == 3
    for movement in shared:
        assert movement.line.external_ref is None
        assert movement.line.ref_quality is None


def test_page_break_does_not_lose_or_duplicate_rows(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    assert [m.page for m in result.movements] == [1] * 6 + [2] * 6
    descriptions = [m.line.normalized_description for m in result.movements]
    assert descriptions == [g["normalized_description"] for g in _clean.EXPECTED_ROWS]
    assert len(set(descriptions)) == len(descriptions)


def test_defects_partial_import_flags_rows_and_parse_fails_loud(adapter, defects_bytes) -> None:
    result = adapter.parse_statement(defects_bytes)
    reasons = {f.reason for f in result.flagged}
    assert "missing amount" in reasons
    assert "both or neither amount" in reasons
    assert len(result.rows) == len(_defects.EXPECTED_READABLE_ROWS)
    with pytest.raises(InvalidCanonicalLineError):
        adapter.parse(defects_bytes)


def test_unreadable_date_is_flagged_and_neighbours_import(adapter, defects_bytes) -> None:
    result = adapter.parse_statement(defects_bytes)
    unreadable = [f for f in result.flagged if f.reason == "unreadable date"]
    assert len(unreadable) == 1
    assert "31/11/2026" in unreadable[0].raw_text
    posted = {line.posted_date for line in result.rows}
    assert "2026-11-15" in posted
    assert "2026-11-10" in posted


# --- T030 to T034: balance chain (User Story 2) ----------------------------


def test_opening_balance_and_chain_reconcile_on_clean(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    assert result.chain.opening_balance == Decimal(_clean.EXPECTED_OPENING_BALANCE)
    assert result.chain.closing_balance == Decimal(_clean.EXPECTED_CLOSING_BALANCE)
    assert result.chain.printed_last_balance == result.chain.closing_balance
    assert result.chain.mismatches == []
    running = result.chain.opening_balance
    for movement in result.movements:
        running += movement.line.amount
        assert running == movement.printed_balance


def test_wrong_printed_balance_is_flagged_and_excluded(adapter, defects_bytes) -> None:
    result = adapter.parse_statement(defects_bytes)
    mismatch = [f for f in result.flagged if f.reason == "balance mismatch"]
    assert len(mismatch) == 1
    assert "27,803.83" in mismatch[0].raw_text
    assert not any(line.posted_date == "2026-11-12" for line in result.rows)
    posted = {line.posted_date for line in result.rows}
    assert "2026-11-10" in posted
    assert "2026-11-15" in posted


def test_negative_running_balance_is_parsed_and_not_flagged(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    negatives = [m for m in result.movements if m.printed_balance < 0]
    assert negatives
    assert all(isinstance(m.printed_balance, Decimal) for m in negatives)
    assert not any(f.reason == "balance mismatch" for f in result.flagged)


def test_chain_restarts_when_first_row_is_flagged(adapter, monkeypatch) -> None:
    first_row_bad = (
        gen.Movement(
            "01/11/2026",
            "000000300",
            "CP",
            "COMPRA SIN MONTO INICIAL SYNTH",
            debit=Decimal("500.00"),
            defect="missing amount",
        ),
        *gen.CLEAN_MOVEMENTS,
    )
    result = adapter.parse_statement(gen.build_statement(first_row_bad))
    assert any(f.reason == "missing amount" for f in result.flagged)
    assert result.chain_notes
    assert "restart" in result.chain_notes[0].lower()
    assert result.chain.mismatches == []
    assert result.chain.closing_balance == result.chain.printed_last_balance


def test_row_outside_period_is_flagged(adapter, defects_bytes) -> None:
    result = adapter.parse_statement(defects_bytes)
    outside = [f for f in result.flagged if f.reason == "date outside period"]
    assert len(outside) == 1
    assert "05/12/2026" in outside[0].raw_text
    assert not any(line.posted_date == "2026-12-05" for line in result.rows)


# --- T039 to T042: summary table and movement codes (User Story 3) ---------


def test_summary_parses_one_section_total_per_code(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    by_code = {s.code: s for s in result.summary}
    assert set(by_code) == set(_clean.EXPECTED_SUMMARY)
    for code, (dc, da, cc, ca) in _clean.EXPECTED_SUMMARY.items():
        section = by_code[code]
        assert section.debit_count == dc
        assert section.debit_amount == Decimal(da)
        assert section.credit_count == cc
        assert section.credit_amount == Decimal(ca)


def test_movement_code_mn_is_atm_withdrawal(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    by_code = {s.code: s for s in result.summary}
    assert by_code["MN"].label == "ATM withdrawal"


def test_totales_line_parses_without_separators(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    dc, da, cc, ca = _clean.EXPECTED_TOTALS
    assert result.totals is not None
    assert result.totals.debit_count == dc
    assert result.totals.debit_amount == Decimal(da)
    assert result.totals.credit_count == cc
    assert result.totals.credit_amount == Decimal(ca)
    assert parse_amount("279,896.17") == parse_amount("279896.17")


def test_summary_check_clean_has_no_mismatch(adapter, clean_bytes) -> None:
    assert adapter.parse_statement(clean_bytes).summary_check == []


def test_summary_check_defects_reports_codes_with_flagged_reasons(adapter, defects_bytes) -> None:
    result = adapter.parse_statement(defects_bytes)
    codes = {m.code for m in result.summary_check}
    assert _defects.EXPECTED_SUMMARY_MISMATCH_CODES <= codes
    assert "Totales" in codes
    for mismatch in result.summary_check:
        assert mismatch.explained_by, f"{mismatch.code} has no explaining flagged row"


def test_movement_rows_carry_code_but_canonical_line_does_not(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    assert all(isinstance(m, MovementRow) and m.movement_code for m in result.movements)
    assert "movement_code" not in {f.name for f in fields(CanonicalLine)}


# --- T048 to T049: regression against existing layouts (User Story 4) -------


def test_existing_fixtures_resolve_to_their_own_adapters() -> None:
    debit = detect_bank_adapter(
        ADAPTERS, override=None, filename="", content_sample=_DEBIT_PATH.read_bytes()
    )
    credit = detect_bank_adapter(
        ADAPTERS, override=None, filename="", content_sample=_CREDIT_PATH.read_bytes()
    )
    assert isinstance(debit, BacDebitAdapter)
    assert isinstance(credit, BacCreditAdapter)


def test_other_fixtures_are_not_claimed(adapter) -> None:
    new_names = {_CLEAN_PATH.name, _DEFECTS_PATH.name}
    others = [p for p in _FIXTURE_DIR.glob("*.pdf") if p.name not in new_names]
    assert others, "expected existing fixtures in api/tests/fixtures/pdf/"
    for path in others:
        assert adapter.detect(filename="", content_sample=path.read_bytes()) is False, path.name


def test_result_dates_are_iso_and_period_is_a_date(adapter, clean_bytes) -> None:
    result = adapter.parse_statement(clean_bytes)
    assert date.fromisoformat(result.period_start) <= date.fromisoformat(result.period_end)


# --- Regression: the balance block above the table is not a movement -----------


def test_balance_block_line_is_not_flagged_or_break_the_chain(adapter, monkeypatch) -> None:
    # Real statements print "CRC <saldo en libros> <retenidos> <saldo disponible>"
    # between the "Balance de la cuenta" title and the table's column header. It
    # ends in three amounts, so it must not be read as an amount line with no date.
    original = gen._header_lines
    monkeypatch.setattr(
        gen,
        "_header_lines",
        lambda: [
            *original()[:8],
            "Moneda Saldo en libros* Retenidos y diferidos Saldo disponible",
            "CRC 81604.65 0.00 81604.65",
            *original()[8:],
        ],
    )
    result = adapter.parse_statement(gen.build_clean())
    assert result.flagged == []
    assert result.chain_notes == []
    assert len(result.rows) == _clean.EXPECTED_ROW_COUNT
    assert result.chain.closing_balance == Decimal(_clean.EXPECTED_CLOSING_BALANCE)
