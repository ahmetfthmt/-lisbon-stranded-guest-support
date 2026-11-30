# Lisbon stranded guest support

FastMCP tools for the Lisbon check-in incident. The server loads its ticket and open-listing CSVs at startup.

## Run

From the repository root, install the package and start the server:

```powershell
python -m pip install -e .
python -m lisbon_stranded_guest_support.server
```

In VS Code, the `lisbon-open-listings` server is configured in `.vscode/mcp.json`.

## Agent instructions

Use `lookup_reservation` to identify a ticket from its reservation ID. For replacement stays, search with the ticket's check-in/check-out dates, party size, bedroom count, and original nightly price. Only offer listings returned by `search_open_listings`.

Read the guest's described situation, not only the ticket classification. For a safety-classified ticket, hand off using `handoff_to_safety_agent` with one of the five valid triggers. Do not call `issue_refund`, `hold_booking`, or `message_host` for a safety concern before human hand-off. If a safety trigger appears on a ticket that is not classified as safety, use an operational human-safety channel; this tool will reject that reservation. Do not treat anger alone as a safety trigger.

## Tool list

- `get_listing(listing_id: str)`: look up an exported listing.
- `lookup_reservation(reservation_id: str)`: return the ticket ID, requested remedy, outcome, and human-routing flag.
- `search_open_listings(check_in_date: date, check_out_date: date, party_size: int, bedrooms: int, original_nightly_price: float)`: return matching exported listing IDs. Requires full date coverage, sufficient capacity and bedrooms, `available` status, and a nightly price no greater than 120% of the original.
- `hold_booking(reservation_id: str, listing_id: str)`: hold a comparable available listing for a non-safety ticket.
- `issue_refund(reservation_id: str, amount: float)`: record a refund capped at the ticket's `total_paid`; the minimum is EUR 0.01.
- `message_host(reservation_id: str, message: str)`: record a message for the ticket's host. Do not use for safety concerns.
- `handoff_to_safety_agent(reservation_id: str, safety_trigger: str, summary: str)`: record a hand-off for a safety-classified reservation. Valid triggers are `injury_or_medical_need`, `threat_or_violence`, `nowhere_safe_to_wait`, `unaccompanied_minor`, and `stated_fear_of_person`.

## Limits

This is a local prototype, not a live booking or support system. Host messages, booking holds, refunds, and safety hand-offs are recorded in server memory only; they are not sent to hosts, payment providers, or human agents, and the records reset when the server restarts. A recorded hand-off is not a substitute for contacting a live safety agent through an operational channel.
