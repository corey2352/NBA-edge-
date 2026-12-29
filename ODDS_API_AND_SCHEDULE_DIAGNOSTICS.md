# NBA Edge — schedule and Odds API follow-up repair

## Why the deployed error was misleading

The application attempted ESPN first, but when ESPN failed it then attempted NBA.com. The final exception exposed only the NBA.com error, so the UI message did not tell us that ESPN had also failed. This update preserves all provider errors in the final diagnostic.

## Implemented

- ESPN scoreboard remains the primary schedule provider.
- The Odds API current `/v4/sports/basketball_nba/odds` endpoint is now used when `ODDS_API_KEY` is configured. It supplies bookmaker-listed event records and current `spreads`/`totals`.
- Odds markets are joined onto ESPN schedule records by normalized home/away team names. ESPN schedule IDs are retained; the separate Odds API event ID is used for Odds API player-prop requests.
- If ESPN fails, The Odds API can supply a fallback schedule for events currently listed by bookmakers. It can also supplement an empty ESPN slate.
- NBA.com ScoreboardV3 is now the last fallback.
- If all providers fail, the error includes each provider's failure category and message. Settings diagnostics record provider, HTTP status, update time and safe error details.
- All provider requests have bounded timeouts, caching and no automatic retry loops.

## Important distinction: historical odds vs historical player statistics

The Odds API documents historical odds snapshots for NBA from mid-2020 for featured markets (moneyline, spreads and totals). Historical odds access is only available on paid usage plans. Additional historical markets, including player props, are available from May 2023 on paid plans. This is historical sportsbook pricing, not historical player performance.

NBA Edge's current player projection inputs still come from NBA.com `PlayerGameLogs`. This provider may also be blocked from Streamlit Cloud. ESPN exposes a public athlete gamelog endpoint (`https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{athlete_id}/gamelog`), but a safe fallback requires a reliable NBA-player-ID to ESPN-athlete-ID crosswalk and a verified response parser. That integration is not claimed complete in this repair. Until it is implemented and tested, historical player stats may still be unavailable if NBA.com blocks the app.

## Verification

- `python -m py_compile app.py core.py data_edge.py edge_ui.py props.py`: passed.
- `pytest -q`: 43 passed. Tests cover mocked ESPN, Odds API and NBA.com provider behavior, market joins, Odds API event-ID routing and aggregate failure reporting.
- Live Streamlit Cloud requests were not available from this execution environment; the public endpoints were not live-verified here.
