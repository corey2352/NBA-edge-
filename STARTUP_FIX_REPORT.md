# NBA Edge startup spinner fix

## What changed
- Removed the automatic The Odds API request from the post-login startup path. Optional sportsbook calls can no longer hold the entire app behind a spinner.
- Kept the password gate and `APP_PASSWORD` behavior unchanged.
- Reduced NBA.com request connect/read timeouts from `(2, 5)` to `(1, 2)` seconds.
- Added safe handling for unexpected schedule errors, a clear post-login diagnostic, and a retry button that clears the schedule cache.
- The app now renders the page with an explicit schedule-unavailable or no-games state rather than appearing blank.

## Verification actually performed
- `python -m py_compile *.py`: passed.
- `pytest -q`: 31 passed.
- Live NBA.com request: not performed/verified in this environment.
- Streamlit Cloud login/browser and iPhone viewport: not performed.

## Important behavior
Sportsbook spreads/totals are not automatically fetched in this hotfix. This is intentional to isolate startup from optional provider delays. Schedule data remains NBA.com-backed. Odds integration can be reintroduced behind an explicit manual refresh after the NBA.com schedule path is verified.
