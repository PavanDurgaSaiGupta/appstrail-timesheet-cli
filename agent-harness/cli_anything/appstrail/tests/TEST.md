# Test Plan — cli-anything-appstrail

## Test Inventory Plan
- `test_core.py`: Unit tests for Firestore value encoding/decoding, IST date & ISO week calculations, and input validation.
- Live E2E verification: Run installed `cli-anything-appstrail --json` commands against `https://timesheet.appstrail.in` (read-only verification of `auth`, `dashboard`, `project`, `allocation`, `timesheet week`, `request list`, `profile show`).

## Unit Test Plan (`test_core.py`)
1. `firebase_client.py`:
   - `encode_value` / `decode_value` round-trip for `None`, `bool`, `int`, `float`, `str`, `datetime`, `list`, `dict`.
   - `decode_doc` extracts `id` from resource `name` and flattens `fields`.
2. `portal.py`:
   - `date_to_ist_midnight` + `timestamp_to_ist_date` round-trip (verifying `2026-10-12` IST <-> `2026-10-11T18:30:00Z`).
   - `iso_week_str` and `week_bounds` for standard weeks and invalid week formats.
   - `parse_date_str` for ISO dates, `today`, `yesterday`, and invalid dates.
