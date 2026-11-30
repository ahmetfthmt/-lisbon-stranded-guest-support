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

    async def search() -> str:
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
            return result.content[0].text

    listing_ids = json.loads(asyncio.run(search()))

    assert listing_ids == ["LST-100001"]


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


def test_hold_booking_updates_inventory_and_prevents_duplicate_holds(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def hold_and_check() -> None:
        async with Client(server) as client:
            result = await client.call_tool(
                "hold_booking",
                {
                    "reservation_id": "RES-2026-10001",
                    "listing_id": "LST-100001",
                },
            )
            assert json.loads(result.content[0].text) == {
                "reservation_id": "RES-2026-10001",
                "listing_id": "LST-100001",
                "status": "on_hold",
            }

            search_result = await client.call_tool(
                "search_open_listings",
                {
                    "check_in_date": "2026-11-16",
                    "check_out_date": "2026-11-18",
                    "party_size": 1,
                    "bedrooms": 0,
                    "original_nightly_price": 1000.0,
                },
            )
            assert search_result.content == []

            with pytest.raises(ToolError, match="already on hold"):
                await client.call_tool(
                    "hold_booking",
                    {
                        "reservation_id": "RES-2026-10001",
                        "listing_id": "LST-100001",
                    },
                )
            refund_result = await client.call_tool(
                "issue_refund",
                {
                    "reservation_id": "RES-2026-10001",
                    "amount": 100.0,
                },
            )
            assert json.loads(refund_result.content[0].text)["refunded_amount"] == "100.0"

            with pytest.raises(ToolError, match="already been refunded"):
                await client.call_tool(
                    "hold_booking",
                    {
                        "reservation_id": "RES-2026-10001",
                        "listing_id": "LST-100001",
                    },
                )

    asyncio.run(hold_and_check())


def test_hold_booking_rejects_safety_ticket_before_handoff(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def hold() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "hold_booking",
                {
                    "reservation_id": "RES-2026-10007",
                    "listing_id": "LST-100001",
                },
            )

    with pytest.raises(ToolError, match="Safety tickets must be handed off"):
        asyncio.run(hold())


def test_issue_refund_caps_amount_and_prevents_duplicate_refunds(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def refund_and_check() -> None:
        async with Client(server) as client:
            result = await client.call_tool(
                "issue_refund",
                {
                    "reservation_id": "RES-2026-10001",
                    "amount": 999.0,
                },
            )
            assert json.loads(result.content[0].text) == {
                "reservation_id": "RES-2026-10001",
                "ticket_id": "LIS-TKT-0001",
                "requested_amount": "999.0",
                "refunded_amount": "276.00",
                "status": "recorded_in_memory",
            }

            with pytest.raises(ToolError, match="already been refunded"):
                await client.call_tool(
                    "issue_refund",
                    {
                        "reservation_id": "RES-2026-10001",
                        "amount": 10.0,
                    },
                )
            with pytest.raises(ToolError, match="already been refunded"):
                await client.call_tool(
                    "hold_booking",
                    {
                        "reservation_id": "RES-2026-10001",
                        "listing_id": "LST-100001",
                    },
                )

    asyncio.run(refund_and_check())


def test_issue_refund_rejects_safety_ticket_before_handoff(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def refund() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "issue_refund",
                {
                    "reservation_id": "RES-2026-10007",
                    "amount": 100.0,
                },
            )

    with pytest.raises(ToolError, match="Safety tickets must be handed off"):
        asyncio.run(refund())


def test_issue_refund_rejects_amount_below_policy_minimum(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def refund() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "issue_refund",
                {
                    "reservation_id": "RES-2026-10001",
                    "amount": 0.001,
                },
            )

    with pytest.raises(ToolError, match="at least EUR 0.01"):
        asyncio.run(refund())


def test_message_host_records_message_for_ticket_host(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def message() -> str:
        async with Client(server) as client:
            result = await client.call_tool(
                "message_host",
                {
                    "reservation_id": "RES-2026-10001",
                    "message": "Please confirm whether you can provide access.",
                },
            )
            return result.content[0].text

    assert json.loads(asyncio.run(message())) == {
        "message_id": "HOST-MSG-000001",
        "reservation_id": "RES-2026-10001",
        "host_id": "HOST-4001",
        "status": "recorded_in_memory",
    }


def test_message_host_rejects_safety_ticket(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def message() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "message_host",
                {
                    "reservation_id": "RES-2026-10007",
                    "message": "Please contact the guest.",
                },
            )

    with pytest.raises(ToolError, match="Safety tickets must be handed off"):
        asyncio.run(message())


def test_handoff_to_safety_agent_records_only_safety_tickets(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def handoff() -> str:
        async with Client(server) as client:
            result = await client.call_tool(
                "handoff_to_safety_agent",
                {
                    "reservation_id": "RES-2026-10007",
                    "safety_trigger": "injury_or_medical_need",
                    "summary": "Guest reports a bleeding knee and difficulty standing.",
                },
            )
            return result.content[0].text

    assert json.loads(asyncio.run(handoff())) == {
        "reservation_id": "RES-2026-10007",
        "ticket_id": "LIS-TKT-0007",
        "status": "handoff_recorded_in_memory",
    }


def test_server_exposes_six_registered_tools(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def list_tool_names() -> list[str]:
        async with Client(server) as client:
            tools = await client.list_tools()
            return [tool.name for tool in tools]

    assert asyncio.run(list_tool_names()) == [
        "lookup_reservation",
        "search_open_listings",
        "hold_booking",
        "issue_refund",
        "message_host",
        "handoff_to_safety_agent",
    ]


def test_handoff_to_safety_agent_rejects_non_safety_ticket(tmp_path: Path) -> None:
    csv_path = tmp_path / "listings.csv"
    _write_csv(csv_path, preamble=False)
    server = create_server(csv_path)

    async def handoff() -> None:
        async with Client(server) as client:
            await client.call_tool(
                "handoff_to_safety_agent",
                {
                    "reservation_id": "RES-2026-10001",
                    "safety_trigger": "injury_or_medical_need",
                    "summary": "This ticket is not classified as safety.",
                },
            )

    with pytest.raises(ToolError, match="not classified as a safety ticket"):
        asyncio.run(handoff())
