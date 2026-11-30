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

Use `lookup_reservation` to identify a ticket from its reservation ID. For replacement stays, compare candidate listings against the ticket's check-in/check-out dates, party size, bedroom count, and original nightly price. Use `get_listing` to verify any candidate ID and its current status.

Read the guest's described situation, not only the ticket classification. For a safety-classified ticket, hand off using `handoff_to_safety_agent` with one of the five valid triggers. Do not call `issue_refund`, `hold_booking`, or `message_host` for a safety concern before human hand-off. If a safety trigger appears on a ticket that is not classified as safety, use an operational human-safety channel; this tool will reject that reservation. Do not treat anger alone as a safety trigger.

## Registered tools (queried from the running FastMCP server)

The following is the tool list printed by a FastMCP client connected to the running server:

```text
TOOL_COUNT=6
- get_listing: Return one listing by its inventory ID.
- lookup_reservation: Look up a reservation's ticket and indicate whether human hand-off is required.
- hold_booking: Hold a comparable available listing for a reservation. Never use on a safety ticket before human hand-off; safety cases are handled by the human safety agent.
- issue_refund: Record a refund in server memory, capped at total_paid. Never use on a safety ticket before human hand-off; safety refunds are handled by the human safety agent.
- message_host: Record a host message in memory; no external delivery is configured. Do not use for safety tickets.
- handoff_to_safety_agent: Record a safety hand-off for a safety-classified reservation; no external agent notification is configured.
```

## Limits

This is a local prototype, not a live booking or support system. Host messages, booking holds, refunds, and safety hand-offs are recorded in server memory only; they are not sent to hosts, payment providers, or human agents, and the records reset when the server restarts. Inventory search is not exposed as a tool; agents must compare candidate records themselves against the policy. A recorded hand-off is not a substitute for contacting a live safety agent through an operational channel.
