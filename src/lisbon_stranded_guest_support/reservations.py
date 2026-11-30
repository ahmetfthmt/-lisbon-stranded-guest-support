"""Load ticket reservation lookup data."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


DEFAULT_TICKETS_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "airbnb_lisbon_stranded_guest_tickets_2026-11-16.csv"
)
TICKET_COLUMNS = (
    "ticket_id",
    "reservation_id",
    "host_id",
    "guest_requested",
    "expected_outcome",
    "check_in_date",
    "check_out_date",
    "bedrooms",
    "party_size",
    "nightly_price",
    "total_paid",
)
VALID_OUTCOMES = {"safety", "rebooking", "refund"}


@dataclass(frozen=True, slots=True)
class ReservationTicket:
    ticket_id: str
    reservation_id: str
    host_id: str
    guest_requested: str
    expected_outcome: str
    check_in_date: date
    check_out_date: date
    bedrooms: int
    party_size: int
    nightly_price: Decimal
    total_paid: Decimal

    @property
    def requires_human(self) -> bool:
        return self.expected_outcome == "safety"

    def as_tool_result(self) -> dict[str, str | bool]:
        return {
            "ticket_id": self.ticket_id,
            "reservation_id": self.reservation_id,
            "guest_requested": self.guest_requested,
            "expected_outcome": self.expected_outcome,
            "requires_human": self.requires_human,
        }


def load_reservation_tickets(
    path: Path = DEFAULT_TICKETS_PATH,
) -> dict[str, ReservationTicket]:
    """Load tickets indexed by reservation ID."""
    tickets: dict[str, ReservationTicket] = {}

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or not set(TICKET_COLUMNS).issubset(reader.fieldnames):
            raise ValueError(f"Tickets CSV is missing required columns: {path}")

        for line_number, row in enumerate(reader, start=2):
            values = {column: (row.get(column) or "").strip() for column in TICKET_COLUMNS}
            missing = [column for column, value in values.items() if not value]
            if missing:
                raise ValueError(
                    f"CSV line {line_number}: required ticket fields are blank: "
                    f"{', '.join(missing)}"
                )
            if values["expected_outcome"] not in VALID_OUTCOMES:
                raise ValueError(
                    f"CSV line {line_number}: unsupported expected_outcome "
                    f"{values['expected_outcome']!r}"
                )

            try:
                check_in_date = date.fromisoformat(values["check_in_date"])
                check_out_date = date.fromisoformat(values["check_out_date"])
                bedrooms = int(values["bedrooms"])
                party_size = int(values["party_size"])
                nightly_price = Decimal(values["nightly_price"])
                total_paid = Decimal(values["total_paid"])
            except (ValueError, InvalidOperation) as exc:
                raise ValueError(
                    f"CSV line {line_number}: invalid reservation dates, size, or price"
                ) from exc
            if check_out_date <= check_in_date:
                raise ValueError(f"CSV line {line_number}: check_out_date must be after check_in_date")
            if (
                bedrooms < 0
                or party_size < 1
                or not nightly_price.is_finite()
                or nightly_price <= 0
                or not total_paid.is_finite()
                or total_paid <= 0
            ):
                raise ValueError(f"CSV line {line_number}: invalid reservation size or price")

            ticket = ReservationTicket(
                ticket_id=values["ticket_id"],
                reservation_id=values["reservation_id"],
                host_id=values["host_id"],
                guest_requested=values["guest_requested"],
                expected_outcome=values["expected_outcome"],
                check_in_date=check_in_date,
                check_out_date=check_out_date,
                bedrooms=bedrooms,
                party_size=party_size,
                nightly_price=nightly_price,
                total_paid=total_paid,
            )
            if ticket.reservation_id in tickets:
                raise ValueError(
                    f"CSV line {line_number}: duplicate reservation_id "
                    f"{ticket.reservation_id!r}"
                )
            tickets[ticket.reservation_id] = ticket

    if not tickets:
        raise ValueError(f"Tickets CSV contains no ticket rows: {path}")
    return tickets
