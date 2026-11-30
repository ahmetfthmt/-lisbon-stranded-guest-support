"""FastMCP server for the Lisbon open-listings inventory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal
import math
from pathlib import Path
from threading import Lock
from typing import Any

from fastmcp import Context, FastMCP

from lisbon_stranded_guest_support.listings import (
    DEFAULT_LISTINGS_PATH,
    OpenListing,
    is_comparable_listing,
    load_open_listings,
)
from lisbon_stranded_guest_support.reservations import (
    DEFAULT_TICKETS_PATH,
    ReservationTicket,
    load_reservation_tickets,
)


def create_server(
    listings_path: Path = DEFAULT_LISTINGS_PATH,
    tickets_path: Path = DEFAULT_TICKETS_PATH,
) -> FastMCP:
    @asynccontextmanager
    async def lifespan(_: FastMCP) -> AsyncIterator[dict[str, Any]]:
        listings = load_open_listings(listings_path)
        tickets = load_reservation_tickets(tickets_path)
        yield {
            "listings_by_id": listings,
            "tickets_by_reservation": tickets,
            "held_listing_ids": set(),
            "inventory_lock": Lock(),
        }

    mcp = FastMCP("Lisbon Guest Support", lifespan=lifespan)

    @mcp.tool
    def get_listing(listing_id: str, ctx: Context) -> dict[str, str | int | bool | None]:
        """Return one listing by its inventory ID."""
        listings: dict[str, OpenListing] = ctx.lifespan_context["listings_by_id"]
        listing = listings.get(listing_id)
        if listing is None:
            raise ValueError(f"No open listing found with ID {listing_id!r}")
        state = ctx.lifespan_context
        with state["inventory_lock"]:
            result = listing.as_tool_result()
            if listing_id in state["held_listing_ids"]:
                result["status"] = "on_hold"
            return result

    @mcp.tool
    def lookup_reservation(
        reservation_id: str, ctx: Context
    ) -> dict[str, str | bool]:
        """Look up a reservation's ticket and indicate whether human hand-off is required."""
        tickets: dict[str, ReservationTicket] = ctx.lifespan_context[
            "tickets_by_reservation"
        ]
        ticket = tickets.get(reservation_id)
        if ticket is None:
            raise ValueError(f"No ticket found for reservation {reservation_id!r}")
        return ticket.as_tool_result()

    @mcp.tool
    def search_open_listings(
        check_in_date: date,
        check_out_date: date,
        party_size: int,
        bedrooms: int,
        original_nightly_price: float,
        ctx: Context,
    ) -> list[str]:
        """Find available listing IDs meeting the stay, capacity, bedroom, and price rules."""
        if check_out_date <= check_in_date:
            raise ValueError("check_out_date must be after check_in_date")
        if party_size < 1:
            raise ValueError("party_size must be at least 1")
        if bedrooms < 0:
            raise ValueError("bedrooms must not be negative")
        if not math.isfinite(original_nightly_price) or original_nightly_price <= 0:
            raise ValueError("original_nightly_price must be a positive finite number")

        state = ctx.lifespan_context
        listings: dict[str, OpenListing] = state["listings_by_id"]
        with state["inventory_lock"]:
            return [
                listing.listing_id
                for listing in listings.values()
                if listing.listing_id not in state["held_listing_ids"]
                and is_comparable_listing(
                    listing,
                    check_in_date,
                    check_out_date,
                    party_size,
                    bedrooms,
                    Decimal(str(original_nightly_price)),
                )
            ]

    @mcp.tool
    def hold_booking(reservation_id: str, listing_id: str, ctx: Context) -> dict[str, str]:
        """Hold a comparable available listing for a reservation. Never use on a safety ticket before human hand-off; safety cases are handled by the human safety agent."""
        state = ctx.lifespan_context
        tickets: dict[str, ReservationTicket] = state["tickets_by_reservation"]
        ticket = tickets.get(reservation_id)
        if ticket is None:
            raise ValueError(f"No ticket found for reservation {reservation_id!r}")
        if ticket.requires_human:
            raise ValueError(
                "Safety tickets must be handed off to a human; this booking tool cannot hold them"
            )

        listings: dict[str, OpenListing] = state["listings_by_id"]
        listing = listings.get(listing_id)
        if listing is None:
            raise ValueError(f"No open listing found with ID {listing_id!r}")

        with state["inventory_lock"]:
            if listing_id in state["held_listing_ids"]:
                raise ValueError(f"Listing {listing_id!r} is already on hold")
            if not is_comparable_listing(
                listing,
                ticket.check_in_date,
                ticket.check_out_date,
                ticket.party_size,
                ticket.bedrooms,
                ticket.nightly_price,
            ):
                raise ValueError(
                    f"Listing {listing_id!r} does not meet the reservation's "
                    "comparable-home requirements"
                )
            state["held_listing_ids"].add(listing_id)

        return {
            "reservation_id": reservation_id,
            "listing_id": listing_id,
            "status": "on_hold",
        }

    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
