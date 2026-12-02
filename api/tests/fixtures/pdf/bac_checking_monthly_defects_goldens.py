"""Expected results for bac_checking_monthly_defects.pdf (spec 002, T007).

Synthetic values only (AD-11). Derived by hand from the generator's
DEFECT_MOVEMENTS and the chain rules (research R5, R6), not by running the adapter.

Chain behaviour the goldens encode: opening is derived from the first readable
row (100000.00). A row that cannot be read (missing amount, both amounts,
unreadable date, no date) breaks the chain and the next readable row
re-anchors it. A row with a wrong printed balance is flagged and the chain
continues from its amount. The out-of-period row is flagged but its balance
still anchors the chain.
"""

from __future__ import annotations

EXPECTED_OPENING_BALANCE = "100000.00"
EXPECTED_CLOSING_BALANCE = "17803.83"
EXPECTED_PRINTED_LAST_BALANCE = "17803.83"

# Readable rows, in printed order (the balance-mismatch row is not among them).
EXPECTED_READABLE_ROWS: list[dict[str, str]] = [
    {
        "posted_date": "2026-11-02",
        "amount": "50000.00",
        "line_type": "deposit",
        "normalized_description": "TRANSFERENCIA SINPE SYNTH A",
        "movement_code": "TS",
    },
    {
        "posted_date": "2026-11-03",
        "amount": "-12345.67",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA SUPERMERCADO SYNTH",
        "movement_code": "CP",
    },
    {
        "posted_date": "2026-11-03",
        "amount": "-1500.00",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA FARMACIA SYNTH",
        "movement_code": "CP",
    },
    {
        "posted_date": "2026-11-05",
        "amount": "-40000.00",
        "line_type": "withdrawal",
        "normalized_description": "RET. S/TARJETA ATM SYNTH",
        "movement_code": "MN",
    },
    {
        "posted_date": "2026-11-10",
        "amount": "-60000.00",
        "line_type": "withdrawal",
        "normalized_description": "TRANSFERENCIA ENVIADA SYNTH B",
        "movement_code": "TF",
    },
    {
        "posted_date": "2026-11-15",
        "amount": "-3000.00",
        "line_type": "withdrawal",
        "normalized_description": "PAGO TARJETA SYNTH",
        "movement_code": "PT",
    },
]

# Each flagged row: the printed line as extracted, its page, and its reason.
EXPECTED_FLAGGED: list[dict[str, str | int]] = [
    {
        "raw_text": "04/11/2026 000000201 CP COMPRA SIN MONTO SYNTH 1,000.00 135,154.33",
        "page": 1,
        "reason": "missing amount",
    },
    {
        "raw_text": "06/11/2026 000000202 MD DEBITO AUTOMATICO DOBLE SYNTH 300.00 200.00 95,054.33",
        "page": 1,
        "reason": "both or neither amount",
    },
    {
        "raw_text": "12/11/2026 000000203 PE PAGO ELECTRONICO SYNTH 8,250.50 0.00 27,803.83",
        "page": 2,
        "reason": "balance mismatch",
    },
    {
        "raw_text": "31/11/2026 000000204 PE FECHA ILEGIBLE SYNTH 2,000.00 0.00 21,803.83",
        "page": 2,
        "reason": "unreadable date",
    },
    {
        "raw_text": "05/12/2026 000000205 MD FUERA DE PERIODO SYNTH 4,000.00 0.00 17,803.83",
        "page": 2,
        "reason": "date outside period",
    },
    {
        "raw_text": "000000206 TS SIN FECHA SYNTH 0.00 700.00 18,503.83",
        "page": 2,
        "reason": "unknown structure",
    },
]

# Printed summary and Totales (no thousands separators on Totales).
EXPECTED_SUMMARY: dict[str, tuple[int, str, int, str]] = {
    "TS": (0, "0.00", 2, "50700.00"),
    "CP": (3, "14845.67", 0, "0.00"),
    "MN": (1, "40000.00", 0, "0.00"),
    "MD": (2, "4300.00", 1, "200.00"),
    "TF": (1, "60000.00", 0, "0.00"),
    "PE": (2, "10250.50", 0, "0.00"),
    "PT": (1, "3000.00", 0, "0.00"),
}
EXPECTED_TOTALS: tuple[int, str, int, str] = (10, "132396.17", 3, "50900.00")

# Codes whose imported count or sum differs from the printed summary, and the
# flagged rows that explain each one (T041). MN and TF and PT match.
EXPECTED_SUMMARY_MISMATCH_CODES = frozenset({"TS", "CP", "MD", "PE"})
