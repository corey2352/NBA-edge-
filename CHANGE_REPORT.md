# NBA Edge repair report — 2026-12-29

## Changes made

- Replaced NBA.com-first schedule retrieval with ESPN public scoreboard as primary provider.
- Added ESPN date parameter, schema validation, normalization and ESPN game IDs, abbreviations, tipoff, status, score and venue fields.
- Added The Odds API current events/markets as an independent schedule fallback and spread/total enrichment source; NBA.com ScoreboardV3 remains the last schedule fallback.
- Matched ESPN game IDs to distinct Odds API event IDs so player-prop requests do not incorrectly send ESPN IDs to The Odds API.
- Changed aggregate schedule errors to retain and display the ESPN, Odds API (if configured) and NBA.com failure reasons instead of masking ESPN's failure with only the NBA.com message.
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
- `pytest -q`: 43 passed.
- Streamlit server smoke test: not run; the `streamlit` executable is not installed in the execution runtime.
- Live provider integration: not run successfully; DNS/network restriction prevented reaching ESPN, and NBA.com was not verified.
- Browser/iPhone viewport and real sidebar interaction: not tested.
- Backtest/projection performance: not run; no claims made.

## Remaining limitations

- The Odds API only returns events currently listed by bookmakers; it is not a full historical schedule provider and an empty result is not proof of no game.
- Roster and historical stats still rely on NBA.com. If Cloud blocks those endpoints, schedule and sportsbook markets may work while player projection views still show roster/stat errors. ESPN's public athlete gamelog endpoint is a candidate for the next historical-stat fallback, but it has not yet been implemented or schema-verified in this project.
- The Odds API historical odds endpoints are paid-plan features; they are distinct from historical player game logs. Historical player performance data must come from a box-score/gamelog source.
- Automated injury/news, advanced opportunity metrics, live game box scores, full league-wide DvP and backtesting remain outstanding.
- Mobile layout needs a real iPhone Safari check after deployment.

## Secrets and dependencies

No new required secrets or paid providers. Preserve `APP_PASSWORD`; `ODDS_API_KEY` and `ANTHROPIC_API_KEY` remain optional. No dependency changes were required.
