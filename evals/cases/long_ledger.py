"""Customer ledger for the billing service.

Amounts are stored as integer cents to avoid floating point rounding. Every entry has
a kind:

- "charge": the customer was billed (increases what they owe)
- "payment": the customer paid us (decreases what they owe)
- "refund": we paid money back to the customer (it reverses part of an earlier
  payment, so it increases the balance)
- "credit": a goodwill credit (decreases what they owe)

A positive balance means the customer owes us money.
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum


class Kind(StrEnum):
    CHARGE = "charge"
    PAYMENT = "payment"
    REFUND = "refund"
    CREDIT = "credit"


# +1: the entry increases the balance (what the customer owes); -1: it decreases it.
SIGN: dict[Kind, int] = {
    Kind.CHARGE: 1,
    Kind.PAYMENT: -1,
    Kind.REFUND: 1,
    Kind.CREDIT: -1,
}


class LedgerError(ValueError):
    """An entry or a query was invalid."""


@dataclass(frozen=True)
class Entry:
    entry_id: int
    customer: str
    kind: Kind
    amount_cents: int
    on: date
    memo: str = ""

    def __post_init__(self) -> None:
        if self.amount_cents <= 0:
            raise LedgerError(f"entry {self.entry_id}: amount must be positive")
        if not self.customer:
            raise LedgerError(f"entry {self.entry_id}: customer is required")

    @property
    def signed_cents(self) -> int:
        """The amount with the sign it has on the balance."""
        return SIGN[self.kind] * self.amount_cents


def parse_amount(text: str) -> int:
    """Parse a money amount like "12", "12.5" or "1,234.56" into cents.

    Raises LedgerError for negative amounts, more than two decimals or anything that
    isn't a number.
    """
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        raise LedgerError("amount is empty")
    if cleaned.startswith("-"):
        raise LedgerError(f"amount can't be negative: {text!r}")
    whole, _, fraction = cleaned.partition(".")
    if not whole.isdigit() and not (whole == "" and fraction):
        raise LedgerError(f"not an amount: {text!r}")
    if fraction and (not fraction.isdigit() or len(fraction) > 2):
        raise LedgerError(f"not an amount: {text!r}")
    cents = int(whole or "0") * 100 + int(fraction.ljust(2, "0") or "0")
    return cents


def format_cents(cents: int) -> str:
    """12345 -> "123.45", -500 -> "-5.00", with thousands separators."""
    sign = "-" if cents < 0 else ""
    whole, rest = divmod(abs(cents), 100)
    return f"{sign}{whole:,}.{rest:02d}"


@dataclass
class Ledger:
    entries: list[Entry] = field(default_factory=list)
    _next_id: int = 1

    def add(
        self,
        customer: str,
        kind: Kind | str,
        amount_cents: int,
        on: date,
        memo: str = "",
    ) -> Entry:
        """Record an entry and return it."""
        try:
            kind = Kind(kind)
        except ValueError as e:
            raise LedgerError(f"unknown kind: {kind!r}") from e
        entry = Entry(self._next_id, customer, kind, amount_cents, on, memo)
        self.entries.append(entry)
        self._next_id += 1
        return entry

    def for_customer(self, customer: str) -> list[Entry]:
        """The customer's entries, oldest first (by date, then by id)."""
        return sorted(
            (e for e in self.entries if e.customer == customer),
            key=lambda e: (e.on, e.entry_id),
        )

    def customers(self) -> list[str]:
        """Every customer with at least one entry, alphabetically."""
        return sorted({e.customer for e in self.entries})

    def between(self, start: date, end: date) -> list[Entry]:
        """Entries with start <= on <= end, oldest first."""
        if end < start:
            raise LedgerError("end is before start")
        return sorted(
            (e for e in self.entries if start <= e.on <= end),
            key=lambda e: (e.on, e.entry_id),
        )

    def remove(self, entry_id: int) -> Entry:
        """Delete an entry (for corrections) and return it."""
        for index, entry in enumerate(self.entries):
            if entry.entry_id == entry_id:
                return self.entries.pop(index)
        raise LedgerError(f"no entry with id {entry_id}")


def running_balances(entries: Iterable[Entry]) -> Iterator[tuple[Entry, int]]:
    """Each entry with the balance right after it, in the order given."""
    balance = 0
    for entry in entries:
        balance += entry.signed_cents
        yield entry, balance


def totals_by_kind(entries: Iterable[Entry]) -> dict[Kind, int]:
    """Sum of amounts per kind (unsigned), with every kind present."""
    totals = dict.fromkeys(Kind, 0)
    for entry in entries:
        totals[entry.kind] += entry.amount_cents
    return totals


def monthly_totals(entries: Iterable[Entry]) -> dict[tuple[int, int], int]:
    """Net balance change per (year, month), in chronological order."""
    totals: dict[tuple[int, int], int] = defaultdict(int)
    for entry in entries:
        totals[(entry.on.year, entry.on.month)] += entry.signed_cents
    return dict(sorted(totals.items()))


def days_overdue(entries: list[Entry], today: date, terms_days: int = 30) -> int:
    """How many days the oldest unpaid charge is past its due date (0 if none).

    Payments and credits pay off the oldest charges first. A charge is due
    `terms_days` days after its date.
    """
    paid = sum(e.amount_cents for e in entries if SIGN[e.kind] < 0)
    paid -= sum(e.amount_cents for e in entries if e.kind is Kind.REFUND)
    charges = sorted(
        (e for e in entries if e.kind is Kind.CHARGE),
        key=lambda e: (e.on, e.entry_id),
    )
    for charge in charges:
        if paid >= charge.amount_cents:
            paid -= charge.amount_cents
            continue
        due = charge.on + timedelta(days=terms_days)
        return max(0, (today - due).days)
    return 0


def aging_buckets(
    entries: list[Entry], today: date, terms_days: int = 30
) -> dict[str, int]:
    """Unpaid charge amounts grouped by how late they are.

    Buckets: "current" (not yet due), "1-30", "31-60", "61-90" and "90+" days late.
    Payments and credits are applied to the oldest charges first.
    """
    buckets = {"current": 0, "1-30": 0, "31-60": 0, "61-90": 0, "90+": 0}
    paid = sum(e.amount_cents for e in entries if SIGN[e.kind] < 0)
    paid -= sum(e.amount_cents for e in entries if e.kind is Kind.REFUND)
    charges = sorted(
        (e for e in entries if e.kind is Kind.CHARGE),
        key=lambda e: (e.on, e.entry_id),
    )
    for charge in charges:
        applied = min(max(paid, 0), charge.amount_cents)
        paid -= applied
        unpaid = charge.amount_cents - applied
        if unpaid == 0:
            continue
        late = (today - (charge.on + timedelta(days=terms_days))).days
        if late <= 0:
            buckets["current"] += unpaid
        elif late <= 30:
            buckets["1-30"] += unpaid
        elif late <= 60:
            buckets["31-60"] += unpaid
        elif late <= 90:
            buckets["61-90"] += unpaid
        else:
            buckets["90+"] += unpaid
    return buckets


def to_csv(entries: Iterable[Entry]) -> str:
    """Export entries as CSV with a header row; amounts in currency units."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["id", "date", "customer", "kind", "amount", "memo"])
    for e in entries:
        writer.writerow(
            [
                e.entry_id,
                e.on.isoformat(),
                e.customer,
                e.kind.value,
                format_cents(e.amount_cents),
                e.memo,
            ]
        )
    return out.getvalue()


def from_csv(text: str, ledger: Ledger | None = None) -> Ledger:
    """Import entries exported by to_csv (ids are reassigned).

    Raises LedgerError naming the line of the first bad row.
    """
    ledger = ledger if ledger is not None else Ledger()
    reader = csv.DictReader(io.StringIO(text))
    required = {"date", "customer", "kind", "amount"}
    missing = required - set(reader.fieldnames or [])
    if missing:
        raise LedgerError(f"missing columns: {', '.join(sorted(missing))}")
    for line_number, row in enumerate(reader, start=2):
        try:
            ledger.add(
                customer=row["customer"].strip(),
                kind=row["kind"].strip(),
                amount_cents=parse_amount(row["amount"]),
                on=date.fromisoformat(row["date"].strip()),
                memo=(row.get("memo") or "").strip(),
            )
        except (LedgerError, ValueError) as e:
            raise LedgerError(f"line {line_number}: {e}") from e
    return ledger


@dataclass(frozen=True)
class StatementLine:
    on: date
    description: str
    signed_cents: int
    balance_cents: int


@dataclass(frozen=True)
class Statement:
    customer: str
    start: date
    end: date
    opening_cents: int
    lines: list[StatementLine]
    closing_cents: int

    def render(self) -> str:
        """Plain-text statement, one line per entry, for the monthly email."""
        width = 44
        rows = [
            f"Statement for {self.customer}",
            f"{self.start.isoformat()} to {self.end.isoformat()}",
            "",
            f"{'Opening balance':<{width}}{format_cents(self.opening_cents):>14}",
        ]
        for line in self.lines:
            label = f"{line.on.isoformat()}  {line.description}"[:width]
            amount = format_cents(line.signed_cents)
            rows.append(
                f"{label:<{width}}{amount:>14}{format_cents(line.balance_cents):>14}"
            )
        rows.append(
            f"{'Closing balance':<{width}}{format_cents(self.closing_cents):>14}"
        )
        return "\n".join(rows)


def describe(entry: Entry) -> str:
    """Short description for statements: the memo, or the kind if there is none."""
    return entry.memo or entry.kind.value.capitalize()


def statement(ledger: Ledger, customer: str, start: date, end: date) -> Statement:
    """The customer's statement for start..end, with the opening balance carried in."""
    if end < start:
        raise LedgerError("end is before start")
    history = ledger.for_customer(customer)
    before = [e for e in history if e.on < start]
    period = [e for e in history if start <= e.on <= end]
    opening = balance(before)
    lines = []
    running = opening
    for entry in period:
        running += entry.signed_cents
        lines.append(
            StatementLine(entry.on, describe(entry), entry.signed_cents, running)
        )
    return Statement(customer, start, end, opening, lines, running)


def largest_customers(ledger: Ledger, limit: int = 10) -> list[tuple[str, int]]:
    """Customers with the highest balances owed, largest first. Ties sort by name."""
    owed = [(name, balance(ledger.for_customer(name))) for name in ledger.customers()]
    owed = [(name, cents) for name, cents in owed if cents > 0]
    owed.sort(key=lambda item: (-item[1], item[0]))
    return owed[:limit]


def duplicate_payments(entries: Iterable[Entry], window_days: int = 2) -> list[Entry]:
    """Payments that repeat an earlier payment's customer and amount within a few days.

    These are usually a double click on the payment page, so finance reviews them.
    Only the later payment of each pair is returned.
    """
    payments = sorted(
        (e for e in entries if e.kind is Kind.PAYMENT),
        key=lambda e: (e.on, e.entry_id),
    )
    suspects: list[Entry] = []
    last_seen: dict[tuple[str, int], date] = {}
    for payment in payments:
        key = (payment.customer, payment.amount_cents)
        previous = last_seen.get(key)
        if previous is not None and (payment.on - previous).days <= window_days:
            suspects.append(payment)
        last_seen[key] = payment.on
    return suspects


def write_off_candidates(
    ledger: Ledger, today: date, min_days: int = 180, max_cents: int = 5_000
) -> list[str]:
    """Customers whose small balance has been overdue for a long time.

    Finance writes these off with a credit instead of chasing them.
    """
    candidates = []
    for name in ledger.customers():
        history = ledger.for_customer(name)
        owed = balance(history)
        if 0 < owed <= max_cents and days_overdue(history, today) >= min_days:
            candidates.append(name)
    return candidates


def summary_report(ledger: Ledger, today: date) -> str:
    """A one-screen summary for the daily finance email."""
    totals = totals_by_kind(ledger.entries)
    aging: dict[str, int] = defaultdict(int)
    for name in ledger.customers():
        for bucket, cents in aging_buckets(ledger.for_customer(name), today).items():
            aging[bucket] += cents
    report_date = today.isoformat()
    lines = [
        f"Ledger summary for {today.isoformat()}",
        f"Customers: {len(ledger.customers())}",
        f"Entries:   {len(ledger.entries)}",
        "",
        "Totals by kind:",
    ]
    for kind in Kind:
        lines.append(f"  {kind.value:<8} {format_cents(totals[kind]):>14}")
    lines.append("")
    lines.append("Outstanding by age:")
    for bucket in ("current", "1-30", "31-60", "61-90", "90+"):
        lines.append(f"  {bucket:<8} {format_cents(aging[bucket]):>14}")
    top = largest_customers(ledger, limit=5)
    if top:
        lines.append("")
        lines.append("Largest balances:")
        for name, cents in top:
            lines.append(f"  {name:<24} {format_cents(cents):>14}")
    return "\n".join(lines)


def late_fee_cents(
    owed_cents: int, days_late: int, rate_per_month: float = 0.015
) -> int:
    """Late fee for a balance that is `days_late` days overdue.

    Simple interest at `rate_per_month` per started 30-day period, rounded to the
    nearest cent. Nothing is charged on credit balances or before the due date.
    """
    if owed_cents <= 0 or days_late <= 0:
        return 0
    periods = -(-days_late // 30)  # ceiling division: a started period counts
    return round(owed_cents * rate_per_month * periods)


def apply_late_fees(
    ledger: Ledger, today: date, terms_days: int = 30, minimum_cents: int = 100
) -> list[Entry]:
    """Add a late-fee charge for every overdue customer and return the new entries.

    Fees below `minimum_cents` are skipped, because they cost more to collect.
    """
    added = []
    for name in ledger.customers():
        history = ledger.for_customer(name)
        fee = late_fee_cents(balance(history), days_overdue(history, today, terms_days))
        if fee >= minimum_cents:
            added.append(ledger.add(name, Kind.CHARGE, fee, today, memo="Late fee"))
    return added


def merge(*ledgers: Ledger) -> Ledger:
    """Combine ledgers (e.g. from two regions) into a new one, oldest entries first.

    Entry ids are reassigned in the merged ledger.
    """
    merged = Ledger()
    everything = [e for ledger in ledgers for e in ledger.entries]
    for e in sorted(everything, key=lambda e: (e.on, e.customer, e.entry_id)):
        merged.add(e.customer, e.kind, e.amount_cents, e.on, e.memo)
    return merged


def average_days_to_pay(entries: list[Entry]) -> float | None:
    """Average number of days between a charge and the payment that settles it.

    Payments are matched to the oldest open charge first. Returns None when no charge
    has been fully paid yet.
    """
    open_charges = sorted(
        (e for e in entries if e.kind is Kind.CHARGE),
        key=lambda e: (e.on, e.entry_id),
    )
    payments = sorted(
        (e for e in entries if e.kind is Kind.PAYMENT),
        key=lambda e: (e.on, e.entry_id),
    )
    remaining = [c.amount_cents for c in open_charges]
    waits: list[int] = []
    index = 0
    for payment in payments:
        left = payment.amount_cents
        while left > 0 and index < len(open_charges):
            used = min(left, remaining[index])
            remaining[index] -= used
            left -= used
            if remaining[index] == 0:
                waits.append((payment.on - open_charges[index].on).days)
                index += 1
    if not waits:
        return None
    return sum(waits) / len(waits)


def find_by_memo(ledger: Ledger, text: str) -> list[Entry]:
    """Entries whose memo contains `text`, ignoring case, oldest first."""
    needle = text.casefold()
    return sorted(
        (e for e in ledger.entries if needle in e.memo.casefold()),
        key=lambda e: (e.on, e.entry_id),
    )


def month_range(year: int, month: int) -> tuple[date, date]:
    """First and last day of a month, for monthly statements."""
    if not 1 <= month <= 12:
        raise LedgerError(f"month must be 1-12, got {month}")
    start = date(year, month, 1)
    next_month = date(year + month // 12, month % 12 + 1, 1)
    return start, next_month - timedelta(days=1)


def customer_history_csv(ledger: Ledger, customer: str) -> str:
    """One customer's entries as CSV, with a running balance column, for support."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["date", "kind", "amount", "balance", "memo"])
    history = ledger.for_customer(customer)
    for entry, after in running_balances(history):
        writer.writerow(
            [
                entry.on.isoformat(),
                entry.kind.value,
                format_cents(entry.signed_cents),
                format_cents(after),
                entry.memo,
            ]
        )
    return out.getvalue()


def credit_balances(ledger: Ledger) -> dict[str, int]:
    """Customers we owe money to (negative balance), as positive cents owed to them.

    Finance refunds these at the end of each quarter.
    """
    result = {}
    for name in ledger.customers():
        owed = balance(ledger.for_customer(name))
        if owed < 0:
            result[name] = -owed
    return result


def validate(ledger: Ledger) -> list[str]:
    """Consistency problems worth a look: duplicate ids and entries dated in the future.

    Returns readable messages; an empty list means everything looks fine.
    """
    problems = []
    seen: set[int] = set()
    for entry in ledger.entries:
        if entry.entry_id in seen:
            problems.append(f"duplicate entry id {entry.entry_id}")
        seen.add(entry.entry_id)
        if entry.on > date.today():
            problems.append(f"entry {entry.entry_id} is dated in the future")
    return problems


def balance(entries: Iterable[Entry]) -> int:
    """What the customer owes, in cents, after all of these entries."""
    total = 0
    for entry in entries:
        if entry.kind in (Kind.CHARGE, Kind.REFUND, Kind.CREDIT):
            total += entry.amount_cents
        else:
            total -= entry.amount_cents
    return total
