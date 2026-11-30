import asyncio
import csv
import json
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from lisbon_stranded_guest_support.listings import LISTING_COLUMNS, load_open_listings
from lisbon_stranded_guest_support.reservations import DEFAULT_TICKETS_PATH
from lisbon_stranded_guest_support.server import create_server


def _listing_row(*, rating: str = "4.75") -> dict[str, str]:
    return {
        "listing_id": "LST-100001",
        "host_id": "HOST-4001",
        "neighborhood": "Alfama",
        "bedrooms": "1",
        "max_guests": "2",
        "title": "Sunny Lisbon flat",
        "nightly_price": "95.50",
        "available_from": "2026-11-16",
        "available_to": "2026-11-20",
        "status": "available",
        "instant_book": "True",
        "rating": rating,
    }


def _write_csv(path: Path, *, preamble: bool, rating: str = "4.75") -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        if preamble:
            output.write("Lisbon Open Listings Export (16 Nov 2026)\n")
        writer = csv.DictWriter(output, fieldnames=LISTING_COLUMNS)
        writer.writeheader()
        writer.writerow(_listing_row(rating=rating))


def _write_listing_rows(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=LISTING_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.parametrize("preamble", [False, True])
def test_loads_listings_with_optional_note_and_blank_rating(
    tmp_path: Path, preamble: bool
) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=preamble, rating="")

    listings = load_open_listings(csv_path)

    assert len(listings) == 1
    listing = listings["LST-100001"]
    assert listing.rating is None
    assert str(listing.nightly_price) == "95.50"


def test_rejects_duplicate_listing_ids(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=LISTING_COLUMNS)
        writer.writeheader()
        writer.writerow(_listing_row())
        writer.writerow(_listing_row())

    with pytest.raises(ValueError, match="duplicate listing_id"):
        load_open_listings(csv_path)


def test_server_loads_inventory_at_startup(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=True, rating="")
    server = create_server(csv_path)

    async def get_listing() -> str:
        async with Client(server) as client:
            result = await client.call_tool("get_listing", {"listing_id": "LST-100001"})
            return result.content[0].text

    listing = json.loads(asyncio.run(get_listing()))

    assert listing["listing_id"] == "LST-100001"
    assert listing["rating"] is None


def test_lookup_reservation_returns_small_typed_result(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path, DEFAULT_TICKETS_PATH)

    async def lookup() -> str:
        async with Client(server) as client:
            result = await client.call_tool(
                "lookup_reservation", {"reservation_id": "RES-2026-10007"}
            )
            return result.content[0].text

    ticket = json.loads(asyncio.run(lookup()))

    assert ticket == {
        "ticket_id": "LIS-TKT-0007",
        "reservation_id": "RES-2026-10007",
        "guest_requested": "refund",
        "expected_outcome": "safety",
        "requires_human": True,
    }


def test_lookup_reservation_reports_unknown_id(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def lookup() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "lookup_reservation", {"reservation_id": "RES-DOES-NOT-EXIST"}
            )

    with pytest.raises(ToolError, match="No ticket found"):
        asyncio.run(lookup())


def test_search_open_listings_applies_all_policy_filters(tmp_path: Path) -> None:
    rows = [
        _listing_row().copy(),
        {**_listing_row(), "listing_id": "LST-100002", "nightly_price": "120.01"},
        {**_listing_row(), "listing_id": "LST-100003", "status": "on_hold"},
        {**_listing_row(), "listing_id": "LST-100004", "max_guests": "1"},
        {**_listing_row(), "listing_id": "LST-100005", "bedrooms": "0"},
        {**_listing_row(), "listing_id": "LST-100006", "available_from": "2026-11-17"},
        {**_listing_row(), "listing_id": "LST-100007", "available_to": "2026-11-19"},
    ]
    rows[0]["nightly_price"] = "120.00"
    csv_path = tmp_path / "listings.csv"
    _write_listing_rows(csv_path, rows)
    server = create_server(csv_path)

    async def search() -> list[str]:
        async with Client(server) as client:
            result = await client.call_tool(
                "search_open_listings",
                {
                    "check_in_date": "2026-11-16",
                    "check_out_date": "2026-11-20",
                    "party_size": 2,
                    "bedrooms": 1,
                    "original_nightly_price": 100.0,
                },
            )
            return json.loads(result.content[0].text)

    listing_ids = asyncio.run(search())

    assert listing_ids == ["LST-100001"]
    assert set(listing_ids).issubset({row["listing_id"] for row in rows})
