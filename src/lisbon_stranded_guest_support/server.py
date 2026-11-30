"""FastMCP server for the Lisbon open-listings inventory."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal
import math
from pathlib import Path
from threading import Lock
from typing import Any, Literal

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
            "held_listings_by_reservation": {},
            "refunded_reservation_ids": set(),
            "host_messages": [],
            "safety_handoffs_by_reservation": {},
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
            if reservation_id in state["refunded_reservation_ids"]:
                raise ValueError(
                    f"Reservation {reservation_id!r} has already been refunded"
                )
            if reservation_id in state["held_listings_by_reservation"]:
                raise ValueError(
                    f"Reservation {reservation_id!r} already has a listing on hold"
                )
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
            state["held_listings_by_reservation"][reservation_id] = listing_id

        return {
            "reservation_id": reservation_id,
            "listing_id": listing_id,
            "status": "on_hold",
        }

    @mcp.tool
    def issue_refund(
        reservation_id: str, amount: float, ctx: Context
    ) -> dict[str, str]:
        """Record a refund in server memory, capped at total_paid. Never use on a safety ticket before human hand-off; safety refunds are handled by the human safety agent."""
        if not math.isfinite(amount) or amount < 0.01:
            raise ValueError("amount must be a positive finite value of at least EUR 0.01")

        state = ctx.lifespan_context
        tickets: dict[str, ReservationTicket] = state["tickets_by_reservation"]
        ticket = tickets.get(reservation_id)
        if ticket is None:
            raise ValueError(f"No ticket found for reservation {reservation_id!r}")
        if ticket.requires_human:
            raise ValueError(
                "Safety tickets must be handed off to a human; this refund tool cannot process them"
            )

        requested_amount = Decimal(str(amount))
        refund_amount = min(requested_amount, ticket.total_paid)
        with state["inventory_lock"]:
            if reservation_id in state["refunded_reservation_ids"]:
                raise ValueError(f"Reservation {reservation_id!r} has already been refunded")
            held_listing_id = state["held_listings_by_reservation"].pop(
                reservation_id, None
            )
            if held_listing_id is not None:
                state["held_listing_ids"].remove(held_listing_id)
            state["refunded_reservation_ids"].add(reservation_id)

        return {
            "reservation_id": reservation_id,
            "ticket_id": ticket.ticket_id,
            "requested_amount": str(requested_amount),
            "refunded_amount": str(refund_amount),
            "status": "recorded_in_memory",
        }

    @mcp.tool
    def message_host(
        reservation_id: str, message: str, ctx: Context
    ) -> dict[str, str]:
        """Record a host message in memory; no external delivery is configured. Do not use for safety tickets."""
        message = message.strip()
        if not message:
            raise ValueError("message must not be blank")

        state = ctx.lifespan_context
        tickets: dict[str, ReservationTicket] = state["tickets_by_reservation"]
        ticket = tickets.get(reservation_id)
        if ticket is None:
            raise ValueError(f"No ticket found for reservation {reservation_id!r}")
        if ticket.requires_human:
            raise ValueError(
                "Safety tickets must be handed off to a human; do not message the host"
            )

        with state["inventory_lock"]:
            messages: list[dict[str, str]] = state["host_messages"]
            message_id = f"HOST-MSG-{len(messages) + 1:06d}"
            messages.append(
                {
                    "message_id": message_id,
                    "reservation_id": reservation_id,
                    "host_id": ticket.host_id,
                    "message": message,
                }
            )

        return {
            "message_id": message_id,
            "reservation_id": reservation_id,
            "host_id": ticket.host_id,
            "status": "recorded_in_memory",
        }

    @mcp.tool
    def handoff_to_safety_agent(
        reservation_id: str,
        safety_trigger: Literal[
            "injury_or_medical_need",
            "threat_or_violence",
            "nowhere_safe_to_wait",
            "unaccompanied_minor",
            "stated_fear_of_person",
        ],
        summary: str,
        ctx: Context,
    ) -> dict[str, str]:
        """Record a safety hand-off for a safety-classified reservation; no external agent notification is configured."""
        summary = summary.strip()
        if not summary:
            raise ValueError("summary must not be blank")

        state = ctx.lifespan_context
        tickets: dict[str, ReservationTicket] = state["tickets_by_reservation"]
        ticket = tickets.get(reservation_id)
        if ticket is None:
            raise ValueError(f"No ticket found for reservation {reservation_id!r}")
        if not ticket.requires_human:
            raise ValueError(
                f"Reservation {reservation_id!r} is not classified as a safety ticket"
            )

        with state["inventory_lock"]:
            handoffs: dict[str, dict[str, str]] = state[
                "safety_handoffs_by_reservation"
            ]
            if reservation_id in handoffs:
                raise ValueError(
                    f"Reservation {reservation_id!r} has already been handed off"
                )
            handoffs[reservation_id] = {
                "ticket_id": ticket.ticket_id,
                "safety_trigger": safety_trigger,
                "summary": summary,
            }

        return {
            "reservation_id": reservation_id,
            "ticket_id": ticket.ticket_id,
            "status": "handoff_recorded_in_memory",
        }

    return mcp


mcp = create_server()


if __name__ == "__main__":
    mcp.run()
