"""FastMCP server for the Lisbon open-listings inventory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal
import math
from pathlib import Path
from typing import Any

from fastmcp import Context, FastMCP

from lisbon_stranded_guest_support.listings import (
    DEFAULT_LISTINGS_PATH,
    OpenListing,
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
        yield {"listings_by_id": listings, "tickets_by_reservation": tickets}

    mcp = FastMCP("Lisbon Guest Support", lifespan=lifespan)

    @mcp.tool
    def get_listing(listing_id: str, ctx: Context) -> dict[str, str | int | bool | None]:
        """Return one listing by its inventory ID."""
        listings: dict[str, OpenListing] = ctx.lifespan_context["listings_by_id"]
        listing = listings.get(listing_id)
        if listing is None:
            raise ValueError(f"No open listing found with ID {listing_id!r}")
        return listing.as_tool_result()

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

        price_ceiling = Decimal(str(original_nightly_price)) * Decimal("1.20")
        listings: dict[str, OpenListing] = ctx.lifespan_context["listings_by_id"]
        return [
            listing.listing_id
            for listing in listings.values()
            if listing.status == "available"
            and listing.available_from <= check_in_date
            and listing.available_to >= check_out_date
            and listing.max_guests >= party_size
            and listing.bedrooms >= bedrooms
            and listing.nightly_price <= price_ceiling
        ]

    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
