"""BAC colones checking account, "Transacciones del mes" layout adapter (spec 002).

A second statement template for the BAC colones checking product. The existing
`bac_debit` adapter reads the "CUADRO RESUMEN" layout; this one reads the
"Transacciones del mes" layout, which prints three amount columns on every
movement row: Débito, Crédito, Balance (the unused column shows 0.00).

Per AD-1/AD-16 this returns CanonicalLine rows to the application layer and does
nothing else: it never commits, touches lists/membership, or calls other adapters.

Parsing reads each movement line from its right end (research R1): the last three
amount tokens are Débito, Crédito and Balance. No column geometry is used.

Partial import (research R3): `parse_statement` returns the readable rows plus
flagged rows. `parse` keeps the BankAdapter contract and fails loud on any flagged
row, as Promerica's `parse` does.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import pdfplumber
from domain.canonical_line import CanonicalLine, validate_canonical_line
from domain.errors import InvalidCanonicalLineError
from domain.line_types import LINE_TYPE_DEPOSIT, LINE_TYPE_WITHDRAWAL

from adapters.bank._shared import fail_parse, sniff_content_marker

_logger = logging.getLogger(__name__)

_TITLE_MARKER = "Transacciones del mes"
_BALANCE_MARKER = "Balance de la cuenta"
_SUMMARY_MARKER = "Resumen de estado de cuenta"
_TABLE_HEADER_PREFIX = "Fecha Referencia"

_DATE_FORMAT = "%d/%m/%Y"
_DATE_LED_RE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}\b")
_AMOUNT_TOKEN_RE = re.compile(r"^-?\d{1,3}(?:,\d{3})*\.\d{2}$|^-?\d+\.\d{2}$")
_CODE_RE = re.compile(r"^[A-Z]{2}$")
_SUMMARY_LINE_RE = re.compile(r"^([A-Z]{2}) (.+?) (\d+) (\S+) (\d+) (\S+)$")
_TOTALES_RE = re.compile(r"^Totales (\d+) (\S+) (\d+) (\S+)$")
_CURRENCY_RE = re.compile(r"Moneda:\s*(\S+)")
_PERIOD_START_RE = re.compile(r"Fecha desde:\s*(\d{2}/\d{2}/\d{4})")
_PERIOD_END_RE = re.compile(r"Fecha hasta:\s*(\d{2}/\d{2}/\d{4})")

# The garbled `MN` label on the reference sample is replaced by its meaning.
_CODE_LABEL_OVERRIDES = {"MN": "ATM withdrawal"}

FLAGGED_ROW_UNREVIEWED = "unreviewed"
REASON_MISSING_AMOUNT = "missing amount"
REASON_BOTH_OR_NEITHER = "both or neither amount"
REASON_UNREADABLE_DATE = "unreadable date"
REASON_DATE_OUTSIDE_PERIOD = "date outside period"
REASON_BALANCE_MISMATCH = "balance mismatch"
REASON_UNKNOWN_STRUCTURE = "unknown structure"


@dataclass(frozen=True)
class FlaggedRow:
    """A movement-looking line the adapter could not read or verify. Never a CanonicalLine.

    `review_status` starts as `unreviewed`; the import session moves it (spec FR-012).
    `section` is always empty: this layout has no lettered sections. It exists so the
    import session can read flagged rows the same way it reads Promerica's.
    """

    raw_text: str
    page: int
    reason: str
    movement_code: str | None = None
    section: str = ""
    review_status: str = FLAGGED_ROW_UNREVIEWED


@dataclass(frozen=True)
class MovementRow:
    """A readable movement with the parse-only fields that CanonicalLine does not carry (R7)."""

    line: CanonicalLine
    movement_code: str
    reference: str
    printed_balance: Decimal
    page: int


@dataclass(frozen=True)
class SectionTotal:
    """One row of the per-code summary table printed on the last page."""

    code: str
    label: str
    debit_count: int
    debit_amount: Decimal
    credit_count: int
    credit_amount: Decimal


@dataclass(frozen=True)
class PrintedTotals:
    """The `Totales` line. Printed without thousands separators on the reference sample."""

    debit_count: int
    debit_amount: Decimal
    credit_count: int
    credit_amount: Decimal


@dataclass(frozen=True)
class BalanceChain:
    """Running-balance check over the readable rows (R5, R6).

    `mismatches` holds the position, in readable-row order, of each row whose printed
    balance did not follow from the previous row.
    """

    opening_balance: Decimal | None
    closing_balance: Decimal | None
    printed_last_balance: Decimal | None
    mismatches: list[int]


@dataclass(frozen=True)
class SummaryMismatch:
    """An imported count or sum that differs from the printed summary, for one direction.

    `explained_by` lists the flagged rows that can account for the difference (FR-009).
    """

    code: str
    direction: str  # "debit" or "credit"
    printed_count: int
    printed_amount: Decimal
    imported_count: int
    imported_amount: Decimal
    explained_by: list[FlaggedRow]


@dataclass(frozen=True)
class BacCheckingParseResult:
    # `rows` is the BankAdapter output the import session reads: CanonicalLine only.
    rows: list[CanonicalLine]
    movements: list[MovementRow]
    flagged: list[FlaggedRow]
    chain: BalanceChain
    summary: list[SectionTotal]
    totals: PrintedTotals | None
    summary_check: list[SummaryMismatch]
    chain_notes: list[str]
    iban: str | None
    currency: str
    period_start: str
    period_end: str
    # Promerica-shaped fields that import_session reads. This layout prints no
    # statement notes and no section totals, so both stay empty.
    notes: list[object] = field(default_factory=list)
    section_totals: list[object] = field(default_factory=list)


@dataclass(frozen=True)
class _Header:
    iban: str | None
    currency: str
    period_start: date
    period_end: date


@dataclass(frozen=True)
class _Candidate:
    """A structurally readable movement, before the chain and period checks."""

    posted: date
    reference: str
    code: str
    description: str
    debit: Decimal
    credit: Decimal
    balance: Decimal
    page: int
    raw: str


def parse_amount(raw: str) -> Decimal:
    """Parse a printed amount to Decimal, with or without thousands separators (AD-5)."""
    text = raw.strip().replace(",", "")
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise InvalidCanonicalLineError(f"Unreadable amount: {raw!r}.") from exc


def _read_pages(pdf_bytes: bytes) -> list[tuple[int, list[str]]]:
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as doc:
            pages: list[tuple[int, list[str]]] = []
            for page_no, page in enumerate(doc.pages, start=1):
                text = page.extract_text() or ""
                lines = [raw.strip() for raw in text.splitlines() if raw.strip()]
                pages.append((page_no, lines))
    except Exception as exc:
        raise fail_parse(
            "Could not read statement PDF.", gap_raw="Could not read statement PDF."
        ) from exc
    return pages


def _read_header(lines: list[str]) -> _Header:
    iban: str | None = None
    currency: str | None = None
    period_start: date | None = None
    period_end: date | None = None
    for line in lines:
        if iban is None and line.startswith("Cuenta:"):
            iban = line.split(":", 1)[1].replace(" ", "") or None
        if currency is None:
            match = _CURRENCY_RE.search(line)
            if match:
                currency = match.group(1)
        if period_start is None:
            match = _PERIOD_START_RE.search(line)
            if match:
                period_start = datetime.strptime(match.group(1), _DATE_FORMAT).date()
        if period_end is None:
            match = _PERIOD_END_RE.search(line)
            if match:
                period_end = datetime.strptime(match.group(1), _DATE_FORMAT).date()

    if currency is None:
        message = "Statement currency (Moneda) not found."
        raise fail_parse(message, gap_raw=message)
    if currency != "CRC":
        message = f"Unsupported currency {currency!r}: this layout covers colones (CRC) only."
        raise fail_parse(message, gap_raw=message)
    if period_start is None or period_end is None:
        message = "Statement period (Fecha desde / Fecha hasta) not found."
        raise fail_parse(message, gap_raw=message)
    return _Header(iban=iban, currency=currency, period_start=period_start, period_end=period_end)


def _ends_with_three_amounts(line: str) -> bool:
    tokens = line.split()
    return len(tokens) >= 3 and all(_AMOUNT_TOKEN_RE.match(t) for t in tokens[-3:])


def _classify_movement(line: str, page: int) -> _Candidate | FlaggedRow:
    """Read one date-led line from its right end (research R1)."""
    tokens = line.split()
    amounts: list[str] = []
    while len(tokens) > 1 and _AMOUNT_TOKEN_RE.match(tokens[-1]):
        amounts.insert(0, tokens.pop())

    head = tokens[1:] + amounts[:-3]
    code = head[1] if len(head) > 1 and _CODE_RE.match(head[1]) else None

    try:
        posted = datetime.strptime(tokens[0], _DATE_FORMAT).date()
    except ValueError:
        return FlaggedRow(
            raw_text=line, page=page, reason=REASON_UNREADABLE_DATE, movement_code=code
        )

    if len(amounts) < 3:
        return FlaggedRow(
            raw_text=line, page=page, reason=REASON_MISSING_AMOUNT, movement_code=code
        )

    debit = parse_amount(amounts[-3])
    credit = parse_amount(amounts[-2])
    balance = parse_amount(amounts[-1])
    if (debit != 0) == (credit != 0):
        return FlaggedRow(
            raw_text=line, page=page, reason=REASON_BOTH_OR_NEITHER, movement_code=code
        )

    if len(head) < 3 or code is None:
        return FlaggedRow(
            raw_text=line, page=page, reason=REASON_UNKNOWN_STRUCTURE, movement_code=code
        )

    return _Candidate(
        posted=posted,
        reference=head[0],
        code=code,
        description=" ".join(head[2:]),
        debit=debit,
        credit=credit,
        balance=balance,
        page=page,
        raw=line,
    )


def _classify_pages(
    pages: list[tuple[int, list[str]]],
) -> tuple[list[_Candidate | FlaggedRow], list[SectionTotal], PrintedTotals | None]:
    """Walk every line in printed order. Movements are read; the summary page is collected."""
    entries: list[_Candidate | FlaggedRow] = []
    summary: list[SectionTotal] = []
    totals: PrintedTotals | None = None
    in_summary = False
    # Only lines inside the movement table can be stray movements. The balance block
    # above the table ("CRC <saldo> <retenidos> <disponible>") also ends in amounts.
    in_table = False

    for page_no, lines in pages:
        # The header block repeats on every page, so each page starts outside the table.
        in_table = False
        for line in lines:
            if line.startswith(_SUMMARY_MARKER):
                in_summary = True
                continue
            if in_summary:
                summary_match = _SUMMARY_LINE_RE.match(line)
                if summary_match:
                    summary.append(_section_total(summary_match))
                    continue
                totals_match = _TOTALES_RE.match(line)
                if totals_match:
                    totals = _printed_totals(totals_match)
                continue
            if line.startswith(_TABLE_HEADER_PREFIX):
                in_table = True
                continue
            if _DATE_LED_RE.match(line):
                entries.append(_classify_movement(line, page_no))
            elif in_table and _ends_with_three_amounts(line):
                # An amount line with no date at the start (a stray movement, not a header).
                tokens = line.split()
                code = tokens[1] if len(tokens) > 1 and _CODE_RE.match(tokens[1]) else None
                entries.append(
                    FlaggedRow(
                        raw_text=line,
                        page=page_no,
                        reason=REASON_UNKNOWN_STRUCTURE,
                        movement_code=code,
                    )
                )
    return entries, summary, totals


def _section_total(match: re.Match[str]) -> SectionTotal:
    code = match.group(1)
    return SectionTotal(
        code=code,
        label=_CODE_LABEL_OVERRIDES.get(code, match.group(2)),
        debit_count=int(match.group(3)),
        debit_amount=parse_amount(match.group(4)),
        credit_count=int(match.group(5)),
        credit_amount=parse_amount(match.group(6)),
    )


def _printed_totals(match: re.Match[str]) -> PrintedTotals:
    return PrintedTotals(
        debit_count=int(match.group(1)),
        debit_amount=parse_amount(match.group(2)),
        credit_count=int(match.group(3)),
        credit_amount=parse_amount(match.group(4)),
    )


def _summary_check(
    rows: list[MovementRow],
    flagged: list[FlaggedRow],
    summary: list[SectionTotal],
    totals: PrintedTotals | None,
) -> list[SummaryMismatch]:
    """Compare imported counts and sums with the printed summary and totals (FR-009)."""
    imported: dict[str, list[Decimal | int]] = {}
    for movement in rows:
        amount = movement.line.amount
        bucket = imported.setdefault(movement.movement_code, [0, Decimal("0"), 0, Decimal("0")])
        if amount < 0:
            bucket[0] += 1
            bucket[1] += -amount
        else:
            bucket[2] += 1
            bucket[3] += amount

    printed = {s.code: s for s in summary}
    mismatches: list[SummaryMismatch] = []
    for code in sorted(set(printed) | set(imported)):
        section = printed.get(code)
        got = imported.get(code, [0, Decimal("0"), 0, Decimal("0")])
        expected = (
            (section.debit_count, section.debit_amount, section.credit_count, section.credit_amount)
            if section
            else (0, Decimal("0"), 0, Decimal("0"))
        )
        explained = [f for f in flagged if f.movement_code in (code, None)]
        mismatches.extend(
            _compare(code, "debit", expected[0], expected[1], got[0], got[1], explained)
        )
        mismatches.extend(
            _compare(code, "credit", expected[2], expected[3], got[2], got[3], explained)
        )

    if totals is not None:
        debit_count = sum(int(b[0]) for b in imported.values())
        debit_amount = sum((b[1] for b in imported.values()), Decimal("0"))
        credit_count = sum(int(b[2]) for b in imported.values())
        credit_amount = sum((b[3] for b in imported.values()), Decimal("0"))
        mismatches.extend(
            _compare(
                "Totales",
                "debit",
                totals.debit_count,
                totals.debit_amount,
                debit_count,
                debit_amount,
                list(flagged),
            )
        )
        mismatches.extend(
            _compare(
                "Totales",
                "credit",
                totals.credit_count,
                totals.credit_amount,
                credit_count,
                credit_amount,
                list(flagged),
            )
        )
    return mismatches


def _compare(
    code: str,
    direction: str,
    printed_count: int,
    printed_amount: Decimal,
    imported_count: int,
    imported_amount: Decimal,
    explained: list[FlaggedRow],
) -> list[SummaryMismatch]:
    if printed_count == imported_count and printed_amount == imported_amount:
        return []
    return [
        SummaryMismatch(
            code=code,
            direction=direction,
            printed_count=printed_count,
            printed_amount=printed_amount,
            imported_count=imported_count,
            imported_amount=imported_amount,
            explained_by=list(explained),
        )
    ]


class BacCheckingMonthlyAdapter:
    """BankAdapter for the BAC colones checking "Transacciones del mes" layout."""

    bank_id = "bac"
    product_id = "bac_debit"
    account_kind = "checking"

    def detect(self, *, filename: str, content_sample: bytes) -> bool:
        """Content only (research R2). The filename is ignored, so this layout never
        competes with the filename-matched BAC adapters on a `1126 DEB_BAC...` upload."""
        del filename
        if not content_sample:
            return False
        return sniff_content_marker(
            content_sample,
            _TITLE_MARKER,
            logger=_logger,
            adapter_name="BacCheckingMonthlyAdapter",
        ) and sniff_content_marker(
            content_sample,
            _BALANCE_MARKER,
            logger=_logger,
            adapter_name="BacCheckingMonthlyAdapter",
        )

    def split(self, pdf_bytes: bytes) -> list[bytes]:
        """One statement per upload (research R9)."""
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as doc:
                page_count = len(doc.pages)
        except Exception as exc:
            raise fail_parse(
                "Could not read statement PDF.", gap_raw="Could not read statement PDF."
            ) from exc
        if page_count == 0:
            raise fail_parse("Statement PDF has no pages.", gap_raw="Statement PDF has no pages.")
        return [pdf_bytes]

    def extract_iban(self, statement_bytes: bytes) -> str | None:
        pages = _read_pages(statement_bytes)
        return _read_header([line for _, lines in pages for line in lines]).iban

    def parse(self, statement_bytes: bytes) -> list[CanonicalLine]:
        """BankAdapter contract: movement rows only, fail loud on any flagged row.

        Callers that can show flagged rows use `parse_statement`.
        """
        result = self.parse_statement(statement_bytes)
        if result.flagged:
            first = result.flagged[0]
            raise fail_parse(
                f"Statement row could not be read: {first.raw_text!r} ({first.reason}).",
                rows=result.rows,
                gap_raw=first.raw_text,
            )
        return result.rows

    def parse_statement(self, statement_bytes: bytes) -> BacCheckingParseResult:
        pages = _read_pages(statement_bytes)
        header = _read_header([line for _, lines in pages for line in lines])
        entries, summary, totals = _classify_pages(pages)

        movements: list[MovementRow] = []
        flagged: list[FlaggedRow] = []
        chain_notes: list[str] = []
        mismatches: list[int] = []

        opening: Decimal | None = None
        running: Decimal | None = None
        printed_last: Decimal | None = None
        saw_gap = False
        candidate_index = 0

        for entry in entries:
            if isinstance(entry, FlaggedRow):
                # An unreadable row breaks the chain. The next readable row re-anchors it.
                flagged.append(entry)
                running = None
                saw_gap = True
                continue

            printed_last = entry.balance
            expected = None if running is None else running + entry.credit - entry.debit
            mismatch = False
            if running is None:
                if saw_gap:
                    chain_notes.append(
                        f"balance chain restarted at {entry.raw!r} after an unreadable row"
                    )
                if opening is None:
                    opening = entry.balance - entry.credit + entry.debit
                running = entry.balance
                saw_gap = False
            else:
                mismatch = entry.balance != expected
                # Trust the printed amount: follow the chain from the computed balance.
                running = expected

            if mismatch:
                mismatches.append(candidate_index)

            line_type = LINE_TYPE_DEPOSIT if entry.credit > 0 else LINE_TYPE_WITHDRAWAL
            amount = entry.credit - entry.debit
            movement_flag = None
            if not (header.period_start <= entry.posted <= header.period_end):
                movement_flag = REASON_DATE_OUTSIDE_PERIOD
            elif mismatch:
                movement_flag = REASON_BALANCE_MISMATCH

            if movement_flag is not None:
                flagged.append(
                    FlaggedRow(
                        raw_text=entry.raw,
                        page=entry.page,
                        reason=movement_flag,
                        movement_code=entry.code,
                    )
                )
            else:
                canonical = CanonicalLine(
                    posted_date=entry.posted.isoformat(),
                    amount=amount,
                    currency=header.currency,
                    product_id=self.product_id,
                    line_type=line_type,
                    normalized_description=entry.description,
                )
                validate_canonical_line(canonical)
                movements.append(
                    MovementRow(
                        line=canonical,
                        movement_code=entry.code,
                        reference=entry.reference,
                        printed_balance=entry.balance,
                        page=entry.page,
                    )
                )
            candidate_index += 1

        chain = BalanceChain(
            opening_balance=opening,
            closing_balance=running,
            printed_last_balance=printed_last,
            mismatches=mismatches,
        )
        rows = [m.line for m in movements]
        return BacCheckingParseResult(
            rows=rows,
            movements=movements,
            flagged=flagged,
            chain=chain,
            summary=summary,
            totals=totals,
            summary_check=_summary_check(movements, flagged, summary, totals),
            chain_notes=chain_notes,
            iban=header.iban,
            currency=header.currency,
            period_start=header.period_start.isoformat(),
            period_end=header.period_end.isoformat(),
        )
