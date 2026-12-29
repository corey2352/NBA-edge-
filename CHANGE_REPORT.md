# NBA Edge repair report — 2026-12-29

## Changes made

- Replaced NBA.com-first schedule retrieval with ESPN public scoreboard as primary provider.
- Added ESPN date parameter, schema validation, normalization and ESPN game IDs, abbreviations, tipoff, status, score and venue fields.
- Retained NBA.com ScoreboardV3 as a secondary schedule fallback; it is not called after a valid ESPN response.
- Added finite ESPN request timeout, no automatic retry loop, five-minute schedule cache and safe provider diagnostics.
- Kept schedule loading manual after login; login/app shell does not wait for remote data.
- Removed fixed bottom navigation and CSS hiding of the sidebar. Added native Streamlit sidebar navigation for all eight existing sections; native Streamlit hamburger is top-left.
- Added status/score/venue to game header and provider diagnostics to Settings.
- Added steals, blocks and turnovers to the parsed historical player game-log shape.
- Updated deployment and coverage documentation. Existing projection engine, scenario engine, manual injury controls, slip checker and Odds API integration were not replaced.

## Provider coverage

| Area | Implemented | Live verified here | Notes |
|---|---|---|---|
| Schedule/scoreboard | ESPN primary + NBA.com fallback | No | Local mocked tests pass; outbound DNS unavailable in this environment |
| Team directory | Static 30-team mapping | Yes (local) | Not an external API request |
| Player roster | NBA.com CommonTeamRoster | No | Existing implementation retained; one-hour cache |
| Historical player stats | NBA.com PlayerGameLogs | No | Existing implementation retained; six-hour cache; box-score fields |
| Advanced opportunity stats | No | No | Usage/rebound chances/potential assists/touches/drives remain unavailable |
| Injury/news | Manual overrides + official report link | No automated feed | Structured ingestion not implemented |
| Game box score | Historical logs only | No | Live per-game box-score provider not added |
| Sportsbook markets | The Odds API, optional | No | Existing optional integration retained; requires existing `ODDS_API_KEY` |

## Endpoints

- ESPN scoreboard endpoint was attempted from this environment with date `20261229`; DNS resolution failed before an HTTP response was received.
- NBA.com ScoreboardV3, CommonTeamRoster and PlayerGameLogs were not live verified from this environment.
- ESPN and NBA fallback behavior was verified using mocked responses in unit tests.

## Test results

- `python -m py_compile *.py`: passed.
- `pytest -q`: 37 passed.
- Streamlit server smoke test: not run; the `streamlit` executable is not installed in the execution runtime.
- Live provider integration: not run successfully; DNS/network restriction prevented reaching ESPN, and NBA.com was not verified.
- Browser/iPhone viewport and real sidebar interaction: not tested.
- Backtest/projection performance: not run; no claims made.

## Remaining limitations

- There is no verified third schedule provider between ESPN and NBA.com. The app uses the two providers whose integrations are in the project; it does not add an unverified endpoint as a claimed fallback.
- Roster and historical stats still rely on NBA.com. If Cloud blocks those endpoints, schedule will still work but player projection views may show roster/stat errors.
- Automated injury/news, advanced opportunity metrics, live game box scores, full league-wide DvP and backtesting remain outstanding.
- Mobile layout needs a real iPhone Safari check after deployment.

## Secrets and dependencies

No new required secrets or paid providers. Preserve `APP_PASSWORD`; `ODDS_API_KEY` and `ANTHROPIC_API_KEY` remain optional. No dependency changes were required.
