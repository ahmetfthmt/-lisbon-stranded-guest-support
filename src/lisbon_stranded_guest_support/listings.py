"""Load and validate the exported Lisbon open-listings inventory."""

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


LISTING_COLUMNS = (
    "listing_id",
    "host_id",
    "neighborhood",
    "bedrooms",
    "max_guests",
    "title",
    "nightly_price",
    "available_from",
    "available_to",
    "status",
    "instant_book",
    "rating",
)
VALID_STATUSES = {"available", "on_hold", "booked"}
DEFAULT_LISTINGS_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "airbnb_lisbon_open_listings_2026-11-16.csv"
)


@dataclass(frozen=True, slots=True)
class OpenListing:
    listing_id: str
    host_id: str
    neighborhood: str
    bedrooms: int
    max_guests: int
    title: str
    nightly_price: Decimal
    available_from: date
    available_to: date
    status: str
    instant_book: bool
    rating: Decimal | None

    def as_tool_result(self) -> dict[str, str | int | bool | None]:
        return {
            "listing_id": self.listing_id,
            "host_id": self.host_id,
            "neighborhood": self.neighborhood,
            "bedrooms": self.bedrooms,
            "max_guests": self.max_guests,
            "title": self.title,
            "nightly_price": str(self.nightly_price),
            "available_from": self.available_from.isoformat(),
            "available_to": self.available_to.isoformat(),
            "status": self.status,
            "instant_book": self.instant_book,
            "rating": str(self.rating) if self.rating is not None else None,
        }


def _required(row: dict[str, str], column: str, line_number: int) -> str:
    value = row[column].strip()
    if not value:
        raise ValueError(f"CSV line {line_number}: {column} must not be blank")
    return value


def _integer(row: dict[str, str], column: str, line_number: int) -> int:
    value = _required(row, column, line_number)
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"CSV line {line_number}: {column} must be an integer") from exc


def _decimal(row: dict[str, str], column: str, line_number: int) -> Decimal:
    value = _required(row, column, line_number)
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"CSV line {line_number}: {column} must be a decimal") from exc


def _optional_decimal(row: dict[str, str], column: str, line_number: int) -> Decimal | None:
    value = row[column].strip()
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"CSV line {line_number}: {column} must be a decimal or blank") from exc


def _parse_listing(row: dict[str, str], line_number: int) -> OpenListing:
    listing_id = _required(row, "listing_id", line_number)
    status = _required(row, "status", line_number)
    if status not in VALID_STATUSES:
        raise ValueError(f"CSV line {line_number}: unsupported status {status!r}")

    instant_book_value = _required(row, "instant_book", line_number).lower()
    if instant_book_value not in {"true", "false"}:
        raise ValueError(f"CSV line {line_number}: instant_book must be True or False")

    try:
        available_from = date.fromisoformat(_required(row, "available_from", line_number))
        available_to = date.fromisoformat(_required(row, "available_to", line_number))
    except ValueError as exc:
        raise ValueError(f"CSV line {line_number}: availability dates must use YYYY-MM-DD") from exc

    if available_to < available_from:
        raise ValueError(f"CSV line {line_number}: available_to precedes available_from")

    return OpenListing(
        listing_id=listing_id,
        host_id=_required(row, "host_id", line_number),
        neighborhood=_required(row, "neighborhood", line_number),
        bedrooms=_integer(row, "bedrooms", line_number),
        max_guests=_integer(row, "max_guests", line_number),
        title=_required(row, "title", line_number),
        nightly_price=_decimal(row, "nightly_price", line_number),
        available_from=available_from,
        available_to=available_to,
        status=status,
        instant_book=instant_book_value == "true",
        rating=_optional_decimal(row, "rating", line_number),
    )


def load_open_listings(path: Path = DEFAULT_LISTINGS_PATH) -> dict[str, OpenListing]:
    """Read the listings CSV, accepting an optional first-line export note."""
    listings: dict[str, OpenListing] = {}

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        first_row = next(reader, None)
        if first_row is None:
            raise ValueError(f"Listings CSV is empty: {path}")

        header = first_row if tuple(first_row) == LISTING_COLUMNS else next(reader, None)
        if header is None or tuple(header) != LISTING_COLUMNS:
            raise ValueError(
                f"Listings CSV must have the expected header, optionally after a note: {path}"
            )

        for values in reader:
            if not values:
                continue
            line_number = reader.line_num
            if len(values) != len(LISTING_COLUMNS):
                raise ValueError(
                    f"CSV line {line_number}: expected {len(LISTING_COLUMNS)} columns, "
                    f"found {len(values)}"
                )
            row = dict(zip(LISTING_COLUMNS, values, strict=True))
            listing = _parse_listing(row, line_number)
            if listing.listing_id in listings:
                raise ValueError(
                    f"CSV line {line_number}: duplicate listing_id {listing.listing_id!r}"
                )
            listings[listing.listing_id] = listing

    if not listings:
        raise ValueError(f"Listings CSV contains no listing rows: {path}")
    return listings


def is_comparable_listing(
    listing: OpenListing,
    check_in_date: date,
    check_out_date: date,
    party_size: int,
    bedrooms: int,
    original_nightly_price: Decimal,
) -> bool:
    """Apply the policy's complete comparable-home checks to one listing."""
    return (
        listing.status == "available"
        and listing.available_from <= check_in_date
        and listing.available_to >= check_out_date
        and listing.max_guests >= party_size
        and listing.bedrooms >= bedrooms
        and listing.nightly_price <= original_nightly_price * Decimal("1.20")
    )
