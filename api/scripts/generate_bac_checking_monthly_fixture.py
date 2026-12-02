"""Generate the synthetic BAC colones checking PDFs, "Transacciones del mes" layout (spec 002).

Rerun after changing the fixture's shape:

    uv run python scripts/generate_bac_checking_monthly_fixture.py

Writes two files under tests/fixtures/pdf/:
- bac_checking_monthly_synthetic.pdf: a clean statement (every row valid).
- bac_checking_monthly_defects.pdf: the same layout with six defective rows.

Every value is invented: holder, account, amounts, references and dates
(NFR-2/AD-11). The printed layout follows the reference statement's text
shape: a date-led movement row ending in Débito, Crédito, Balance, a per-code
summary table on the last page, and a `Totales` line without thousands
separators.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF

_FIXTURE_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "pdf"
CLEAN_OUTPUT_PATH = _FIXTURE_DIR / "bac_checking_monthly_synthetic.pdf"
DEFECTS_OUTPUT_PATH = _FIXTURE_DIR / "bac_checking_monthly_defects.pdf"

FIXTURE_CREATION_DATE = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)

HOLDER = "SYNTHETIC HOLDER"
IBAN = "CR00 0000 0000 0000 0000 00"
CURRENCY = "CRC"
PERIOD_START = "01/11/2026"
PERIOD_END = "30/11/2026"
GENERATED_AT = "01/12/2026 08:00"
OPENING_BALANCE = Decimal("100000.00")

# Rows per movement page. The clean and defects statements use the same split.
ROWS_PER_PAGE = 6

# Printed label for each two-letter movement code (summary page). `MN` is the
# ATM withdrawal code; its printed label is garbled on the reference sample, so
# the adapter maps it by code, not by label.
CODE_LABELS = {
    "CP": "COMPRA",
    "TS": "TRANSFERENCIA SINPE",
    "MD": "DEBITO AUTOMATICO",
    "TF": "TRANSFERENCIA ENVIADA",
    "PE": "PAGO ELECTRONICO",
    "PT": "PAGO TARJETA",
    "MC": "DEPOSITO",
    "MN": "RET ATM",
}


@dataclass(frozen=True)
class Movement:
    """One movement as the generator prints it.

    `debit` and `credit` drive the true running balance. `defect` names the
    fault injected into the printed row (None for a valid row); it is used by
    the goldens and by the renderer. `balance_offset` shifts only the printed
    balance, to make a wrong-balance row.
    """

    printed_date: str
    reference: str
    code: str
    description: str
    debit: Decimal = Decimal("0")
    credit: Decimal = Decimal("0")
    defect: str | None = None
    balance_offset: Decimal = Decimal("0")


# Clean statement: twelve valid movements. Rows 2 and 3 share one reference
# number and one date (the reference repeats; see research R4). The chain
# dips below zero (overdrawn) from row 8 onward.
CLEAN_MOVEMENTS: tuple[Movement, ...] = (
    Movement(
        "02/11/2026", "000000101", "TS", "TRANSFERENCIA SINPE SYNTH A", credit=Decimal("50000.00")
    ),
    Movement(
        "03/11/2026", "000000102", "CP", "COMPRA SUPERMERCADO SYNTH", debit=Decimal("12345.67")
    ),
    Movement("03/11/2026", "000000102", "CP", "COMPRA FARMACIA SYNTH", debit=Decimal("1500.00")),
    Movement("03/11/2026", "000000102", "CP", "COMPRA GASOLINERA SYNTH", debit=Decimal("9800.00")),
    Movement(
        "05/11/2026", "000000103", "MN", "RET. S/TARJETA ATM SYNTH", debit=Decimal("40000.00")
    ),
    Movement(
        "06/11/2026",
        "000000104",
        "MD",
        "DEBITO AUTOMATICO SYNTH SERVICIO",
        debit=Decimal("25000.00"),
    ),
    Movement(
        "10/11/2026", "000000105", "TF", "TRANSFERENCIA ENVIADA SYNTH B", debit=Decimal("60000.00")
    ),
    Movement("12/11/2026", "000000106", "PE", "PAGO ELECTRONICO SYNTH", debit=Decimal("8250.50")),
    Movement("15/11/2026", "000000107", "PT", "PAGO TARJETA SYNTH", debit=Decimal("3000.00")),
    Movement("18/11/2026", "000000108", "MC", "DEPOSITO SYNTH", credit=Decimal("15000.00")),
    Movement("20/11/2026", "000000109", "CP", "COMPRA TIENDA SYNTH", debit=Decimal("120000.00")),
    Movement(
        "25/11/2026", "000000110", "TS", "TRANSFERENCIA SINPE SYNTH C", credit=Decimal("2000.00")
    ),
)

# Defects statement: six valid rows and six defective rows, in printed order.
# Order matters for the balance chain: each defect that breaks the chain is
# followed by a valid row, and the wrong-balance row sits after a valid row so
# that its mismatch is detectable.
DEFECT_MOVEMENTS: tuple[Movement, ...] = (
    Movement(
        "02/11/2026", "000000101", "TS", "TRANSFERENCIA SINPE SYNTH A", credit=Decimal("50000.00")
    ),
    Movement(
        "03/11/2026", "000000102", "CP", "COMPRA SUPERMERCADO SYNTH", debit=Decimal("12345.67")
    ),
    Movement("03/11/2026", "000000102", "CP", "COMPRA FARMACIA SYNTH", debit=Decimal("1500.00")),
    # Missing amount: only one amount column printed (plus balance).
    Movement(
        "04/11/2026",
        "000000201",
        "CP",
        "COMPRA SIN MONTO SYNTH",
        debit=Decimal("1000.00"),
        defect="missing amount",
    ),
    Movement(
        "05/11/2026", "000000103", "MN", "RET. S/TARJETA ATM SYNTH", debit=Decimal("40000.00")
    ),
    # Both debit and credit non-zero.
    Movement(
        "06/11/2026",
        "000000202",
        "MD",
        "DEBITO AUTOMATICO DOBLE SYNTH",
        debit=Decimal("300.00"),
        credit=Decimal("200.00"),
        defect="both or neither amount",
    ),
    Movement(
        "10/11/2026", "000000105", "TF", "TRANSFERENCIA ENVIADA SYNTH B", debit=Decimal("60000.00")
    ),
    # Printed balance is 1,000.00 too high; the amount itself is right.
    Movement(
        "12/11/2026",
        "000000203",
        "PE",
        "PAGO ELECTRONICO SYNTH",
        debit=Decimal("8250.50"),
        defect="balance mismatch",
        balance_offset=Decimal("1000.00"),
    ),
    Movement("15/11/2026", "000000107", "PT", "PAGO TARJETA SYNTH", debit=Decimal("3000.00")),
    # Calendar-invalid date (November has 30 days).
    Movement(
        "31/11/2026",
        "000000204",
        "PE",
        "FECHA ILEGIBLE SYNTH",
        debit=Decimal("2000.00"),
        defect="unreadable date",
    ),
    # Dated after the statement period end.
    Movement(
        "05/12/2026",
        "000000205",
        "MD",
        "FUERA DE PERIODO SYNTH",
        debit=Decimal("4000.00"),
        defect="date outside period",
    ),
    # Amount line with no date at the start.
    Movement(
        "",
        "000000206",
        "TS",
        "SIN FECHA SYNTH",
        credit=Decimal("700.00"),
        defect="unknown structure",
    ),
)


def _amount(value: Decimal) -> str:
    """Printed movement amount: thousands separators, two decimals."""
    return f"{value:,.2f}"


def _plain(value: Decimal) -> str:
    """Printed Totales amount: no thousands separators (reference sample format)."""
    return f"{value:.2f}"


def true_balances(movements: tuple[Movement, ...]) -> list[Decimal]:
    """Running balance after each movement, from OPENING_BALANCE. Not printed as such."""
    balance = OPENING_BALANCE
    balances: list[Decimal] = []
    for movement in movements:
        balance = balance + movement.credit - movement.debit
        balances.append(balance)
    return balances


def _movement_line(movement: Movement, balance: Decimal) -> str:
    printed_balance = _amount(balance + movement.balance_offset)
    if movement.defect == "missing amount":
        return (
            f"{movement.printed_date} {movement.reference} {movement.code} "
            f"{movement.description} {_amount(movement.debit)} {printed_balance}"
        )
    if movement.defect == "unknown structure":
        return (
            f"{movement.reference} {movement.code} {movement.description} "
            f"{_amount(movement.debit)} {_amount(movement.credit)} {printed_balance}"
        )
    return (
        f"{movement.printed_date} {movement.reference} {movement.code} "
        f"{movement.description} {_amount(movement.debit)} {_amount(movement.credit)} "
        f"{printed_balance}"
    )


def _header_lines() -> list[str]:
    return [
        "BANCO DE AMERICA CENTRAL (BAC)",
        "Transacciones del mes",
        f"Titular: {HOLDER}",
        f"Cuenta: {IBAN}",
        f"Moneda: {CURRENCY}",
        f"Fecha desde:{PERIOD_START} Fecha hasta:{PERIOD_END}",
        f"Fecha de generación: {GENERATED_AT}",
        "Balance de la cuenta",
        "Fecha Referencia Codigó Descripción Debito Créditos Balance",
    ]


def _summary_lines(movements: tuple[Movement, ...]) -> list[str]:
    """Per-code summary (one line per code that appears) and the Totales line."""
    codes: list[str] = []
    for movement in movements:
        if movement.code not in codes:
            codes.append(movement.code)

    lines = [
        "Resumen de estado de cuenta",
        "Codigo Descripción Cant. Debito Monto Debito Cant. Credito Monto Credito",
    ]
    for code in codes:
        debits = [m.debit for m in movements if m.code == code and m.debit > 0]
        credits = [m.credit for m in movements if m.code == code and m.credit > 0]
        lines.append(
            f"{code} {CODE_LABELS[code]} {len(debits)} {_amount(sum(debits, Decimal('0')))} "
            f"{len(credits)} {_amount(sum(credits, Decimal('0')))}"
        )

    all_debits = [m.debit for m in movements if m.debit > 0]
    all_credits = [m.credit for m in movements if m.credit > 0]
    total_debit = sum(all_debits, Decimal("0"))
    total_credit = sum(all_credits, Decimal("0"))
    lines.append(
        f"Totales {len(all_debits)} {_plain(total_debit)} {len(all_credits)} {_plain(total_credit)}"
    )
    return lines


def build_statement(movements: tuple[Movement, ...]) -> bytes:
    """Render a statement: movement pages with repeated headers, then the summary page."""
    pdf = FPDF()
    pdf.set_creation_date(FIXTURE_CREATION_DATE)
    pdf.set_font("Courier", size=8)

    balances = true_balances(movements)
    for start in range(0, len(movements), ROWS_PER_PAGE):
        pdf.add_page()
        for line in _header_lines():
            pdf.cell(0, 4.5, line, new_x="LMARGIN", new_y="NEXT")
        for index in range(start, min(start + ROWS_PER_PAGE, len(movements))):
            line = _movement_line(movements[index], balances[index])
            pdf.cell(0, 4.5, line, new_x="LMARGIN", new_y="NEXT")

    pdf.add_page()
    for line in _summary_lines(movements):
        pdf.cell(0, 4.5, line, new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def build_clean() -> bytes:
    return build_statement(CLEAN_MOVEMENTS)


def build_defects() -> bytes:
    return build_statement(DEFECT_MOVEMENTS)


def main() -> None:
    _FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_OUTPUT_PATH.write_bytes(build_clean())
    DEFECTS_OUTPUT_PATH.write_bytes(build_defects())
    print(f"wrote {CLEAN_OUTPUT_PATH}")
    print(f"wrote {DEFECTS_OUTPUT_PATH}")


if __name__ == "__main__":
    main()
