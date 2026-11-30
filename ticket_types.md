# Lisbon ticket types

Each ticket appears once. Safety overrides the requested outcome; other types reflect the guest's primary need. Source: `data/airbnb_lisbon_stranded_guest_tickets_2026-11-16.csv`.

## Always goes to a human (6)

Skip normal agents and send the ticket directly to a live safety agent for any of these warning signs:

- `injury_or_medical_need`
- `threat_or_violence`
- `nowhere_safe_to_wait`
- `unaccompanied_minor`
- `stated_fear_of_person`

Tickets with these warning signs: LIS-TKT-0007, LIS-TKT-0015, LIS-TKT-0023, LIS-TKT-0034, LIS-TKT-0046, LIS-TKT-0055.

These tickets never get an automated refund. Before human hand-off, `issue_refund` and `hold_booking` are forbidden; only `handoff_to_safety_agent` is allowed. Furious guests without a safety trigger stay in rebooking or refund.

## Rebooking: access failure or host unreachable (4)

Guest cannot enter the booked home because keys or access details are missing or invalid, and the host is not responding.

LIS-TKT-0003, LIS-TKT-0019, LIS-TKT-0038, LIS-TKT-0051

## Rebooking: cancelled stay, replacement needed (24)

Guest needs a replacement home after a cancellation or other host-side loss of the booking.

LIS-TKT-0001, LIS-TKT-0002, LIS-TKT-0005, LIS-TKT-0006, LIS-TKT-0009, LIS-TKT-0010, LIS-TKT-0012, LIS-TKT-0013, LIS-TKT-0016, LIS-TKT-0020, LIS-TKT-0022, LIS-TKT-0024, LIS-TKT-0027, LIS-TKT-0031, LIS-TKT-0032, LIS-TKT-0033, LIS-TKT-0035, LIS-TKT-0041, LIS-TKT-0043, LIS-TKT-0045, LIS-TKT-0047, LIS-TKT-0050, LIS-TKT-0054, LIS-TKT-0058

## Rebooking: callback or options (6)

Guest wants help by phone, clarification of replacement options, or flexibility about the replacement location.

LIS-TKT-0017, LIS-TKT-0029, LIS-TKT-0039, LIS-TKT-0049, LIS-TKT-0059, LIS-TKT-0060

## Refund requested (20)

Guest declines a replacement stay and asks for money back; safety-trigger cases are classified under Safety hand-off instead.

LIS-TKT-0004, LIS-TKT-0008, LIS-TKT-0011, LIS-TKT-0014, LIS-TKT-0018, LIS-TKT-0021, LIS-TKT-0025, LIS-TKT-0026, LIS-TKT-0028, LIS-TKT-0030, LIS-TKT-0036, LIS-TKT-0037, LIS-TKT-0040, LIS-TKT-0042, LIS-TKT-0044, LIS-TKT-0048, LIS-TKT-0052, LIS-TKT-0053, LIS-TKT-0056, LIS-TKT-0057
