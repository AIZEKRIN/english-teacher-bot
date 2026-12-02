# Release 1.1.1 — streak timezone fix

Fixed false streak increments caused by comparing local `datetime.now()` with UTC-aware `last_activity`. Aware timestamps are converted to local calendar time before date comparison; legacy naive timestamps continue to work.

Verification target: `python -m pytest -v`
