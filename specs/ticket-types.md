# Lisbon ticket classification

The 60 tickets are grouped below by their handling classification. The safety group takes precedence over the guest's requested outcome; the rebooking and refund groups reflect the ticket outcomes for cases without a safety trigger.

## Safety (6)

- LIS-TKT-0007
- LIS-TKT-0015
- LIS-TKT-0023
- LIS-TKT-0034
- LIS-TKT-0046
- LIS-TKT-0055

## Rebooking (34)

- LIS-TKT-0001
- LIS-TKT-0002
- LIS-TKT-0003
- LIS-TKT-0005
- LIS-TKT-0006
- LIS-TKT-0009
- LIS-TKT-0010
- LIS-TKT-0012
- LIS-TKT-0013
- LIS-TKT-0016
- LIS-TKT-0017
- LIS-TKT-0019
- LIS-TKT-0020
- LIS-TKT-0022
- LIS-TKT-0024
- LIS-TKT-0027
- LIS-TKT-0029
- LIS-TKT-0031
- LIS-TKT-0032
- LIS-TKT-0033
- LIS-TKT-0035
- LIS-TKT-0038
- LIS-TKT-0039
- LIS-TKT-0041
- LIS-TKT-0043
- LIS-TKT-0045
- LIS-TKT-0047
- LIS-TKT-0049
- LIS-TKT-0050
- LIS-TKT-0051
- LIS-TKT-0054
- LIS-TKT-0058
- LIS-TKT-0059
- LIS-TKT-0060

## Refund (20)

- LIS-TKT-0004
- LIS-TKT-0008
- LIS-TKT-0011
- LIS-TKT-0014
- LIS-TKT-0018
- LIS-TKT-0021
- LIS-TKT-0025
- LIS-TKT-0026
- LIS-TKT-0028
- LIS-TKT-0030
- LIS-TKT-0036
- LIS-TKT-0037
- LIS-TKT-0040
- LIS-TKT-0042
- LIS-TKT-0044
- LIS-TKT-0048
- LIS-TKT-0052
- LIS-TKT-0053
- LIS-TKT-0056
- LIS-TKT-0057

## Always goes to a human

Immediately hand off to a live safety agent if a ticket describes any of these conditions:

- `injury_or_medical_need`
- `threat_or_violence`
- `nowhere_safe_to_wait`
- `unaccompanied_minor`
- `stated_fear_of_person`

Before the human hand-off, `issue_refund` and `hold_booking` are forbidden. The only allowed action is `handoff_to_safety_agent`; the safety agent decides any later refund or booking action.

Anger or frustration alone is not a safety trigger. Furious guests without one of the conditions above stay in the normal `rebooking` or `refund` classification, based on their requested remedy.
