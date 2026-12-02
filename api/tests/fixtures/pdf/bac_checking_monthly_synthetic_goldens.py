"""Expected results for bac_checking_monthly_synthetic.pdf (spec 002, T006).

Synthetic values only (AD-11). The numbers come from the generator's
CLEAN_MOVEMENTS (scripts/generate_bac_checking_monthly_fixture.py), not from
running the adapter. Amounts are strings; debits are negative.
"""

from __future__ import annotations

EXPECTED_IBAN = "CR00000000000000000000"
EXPECTED_CURRENCY = "CRC"
EXPECTED_PERIOD_START = "2026-11-01"
EXPECTED_PERIOD_END = "2026-11-30"
EXPECTED_OPENING_BALANCE = "100000.00"
EXPECTED_CLOSING_BALANCE = "-112896.17"
EXPECTED_ROW_COUNT = 12

# Each row: posted_date (ISO), amount, currency, line_type, normalized_description
# (as printed), reference, movement_code, printed balance (Balance column).
EXPECTED_ROWS: list[dict[str, str]] = [
    {
        "posted_date": "2026-11-02",
        "amount": "50000.00",
        "currency": "CRC",
        "line_type": "deposit",
        "normalized_description": "TRANSFERENCIA SINPE SYNTH A",
        "reference": "000000101",
        "movement_code": "TS",
        "printed_balance": "150000.00",
    },
    {
        "posted_date": "2026-11-03",
        "amount": "-12345.67",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA SUPERMERCADO SYNTH",
        "reference": "000000102",
        "movement_code": "CP",
        "printed_balance": "137654.33",
    },
    {
        "posted_date": "2026-11-03",
        "amount": "-1500.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA FARMACIA SYNTH",
        "reference": "000000102",
        "movement_code": "CP",
        "printed_balance": "136154.33",
    },
    {
        "posted_date": "2026-11-03",
        "amount": "-9800.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA GASOLINERA SYNTH",
        "reference": "000000102",
        "movement_code": "CP",
        "printed_balance": "126354.33",
    },
    {
        "posted_date": "2026-11-05",
        "amount": "-40000.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "RET. S/TARJETA ATM SYNTH",
        "reference": "000000103",
        "movement_code": "MN",
        "printed_balance": "86354.33",
    },
    {
        "posted_date": "2026-11-06",
        "amount": "-25000.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "DEBITO AUTOMATICO SYNTH SERVICIO",
        "reference": "000000104",
        "movement_code": "MD",
        "printed_balance": "61354.33",
    },
    {
        "posted_date": "2026-11-10",
        "amount": "-60000.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "TRANSFERENCIA ENVIADA SYNTH B",
        "reference": "000000105",
        "movement_code": "TF",
        "printed_balance": "1354.33",
    },
    {
        "posted_date": "2026-11-12",
        "amount": "-8250.50",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "PAGO ELECTRONICO SYNTH",
        "reference": "000000106",
        "movement_code": "PE",
        "printed_balance": "-6896.17",
    },
    {
        "posted_date": "2026-11-15",
        "amount": "-3000.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "PAGO TARJETA SYNTH",
        "reference": "000000107",
        "movement_code": "PT",
        "printed_balance": "-9896.17",
    },
    {
        "posted_date": "2026-11-18",
        "amount": "15000.00",
        "currency": "CRC",
        "line_type": "deposit",
        "normalized_description": "DEPOSITO SYNTH",
        "reference": "000000108",
        "movement_code": "MC",
        "printed_balance": "5103.83",
    },
    {
        "posted_date": "2026-11-20",
        "amount": "-120000.00",
        "currency": "CRC",
        "line_type": "withdrawal",
        "normalized_description": "COMPRA TIENDA SYNTH",
        "reference": "000000109",
        "movement_code": "CP",
        "printed_balance": "-114896.17",
    },
    {
        "posted_date": "2026-11-25",
        "amount": "2000.00",
        "currency": "CRC",
        "line_type": "deposit",
        "normalized_description": "TRANSFERENCIA SINPE SYNTH C",
        "reference": "000000110",
        "movement_code": "TS",
        "printed_balance": "-112896.17",
    },
]

# Per-code summary as printed: (debit_count, debit_amount, credit_count, credit_amount).
EXPECTED_SUMMARY: dict[str, tuple[int, str, int, str]] = {
    "TS": (0, "0.00", 2, "52000.00"),
    "CP": (4, "143645.67", 0, "0.00"),
    "MN": (1, "40000.00", 0, "0.00"),
    "MD": (1, "25000.00", 0, "0.00"),
    "TF": (1, "60000.00", 0, "0.00"),
    "PE": (1, "8250.50", 0, "0.00"),
    "PT": (1, "3000.00", 0, "0.00"),
    "MC": (0, "0.00", 1, "15000.00"),
}

# Totales line as printed (no thousands separators):
# (debit_count, debit_amount, credit_count, credit_amount).
EXPECTED_TOTALS: tuple[int, str, int, str] = (9, "279896.17", 3, "67000.00")
