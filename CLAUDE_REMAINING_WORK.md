# Claude continuation — remaining NBA Edge work

The current project has been inspected and partially hardened. Do not discard the existing architecture or replace the app with a mock dashboard.

## Project architecture

- `app.py`: Streamlit entry point, APP_PASSWORD gate, The Odds API schedule/spreads/totals, single bottom navigation render.
- `edge_ui.py`: mobile-first UI pages, player detail, matchup, injury controls, scenario lab, Settings diagnostics.
- `core.py`: pure game parsing, seven-stat market map, minute parsing, basic historical checker.
- `data_edge.py`: centralized BDL API client, retries, error categories, cursor pagination, roster fallback, logs and defensive sample loader.
- `engine.py`: weighted per-minute baseline, team allocation, heuristic injury/blowout adjustments, scenarios, DvP sample comparison, custom-line probability helper.
- `props.py`: legacy separate player prop line page; not currently wired into main page navigation as the primary player detail line source.
- `slip.py`: preserved image OCR and slip checker; BDL API now routes through `data_edge.pages`.
- Tests: `test_core.py`, `test_engine.py`, `test_data_edge.py`.

## Completed in the previous pass

- Centralized BDL client and explicit Authorization header from `BDL_API_KEY`.
- Retry/timeout/error categories for 401, 403, 404, 429, 5xx, network timeout, invalid JSON/schema.
- Cursor pagination with deduplication and safety cap.
- `/players/active` fallback to `/players` on 401.
- Official BDL tier table researched: `/players/active`, `/player_injuries`, and `/stats` require ALL-STAR or GOAT; `/players` and `/teams` are Free. `/players/active` is not obsolete.
- Roster UI no longer disappears solely because historical `/stats` is restricted.
- No-log projections show unavailable (`—`) rather than fake zero values.
- Stable widget keys and separation of game widget key from stored game selection.
- Fixed bottom navigation container CSS.
- Season/recent blend 45/25/20/10 and sample-dependent cold/hot scoring variability.
- Custom-line normal-approximation probability based on historical game-level variance.
- 29 unit tests pass; compileall passes.

## Important API diagnosis

The reported endpoint is `GET https://api.balldontlie.io/v1/players/active`.

Current official docs: https://docs.balldontlie.io/

The endpoint exists and supports `team_ids[]` and cursor pagination. Its current tier table lists it as unavailable on Free and available on ALL-STAR/GOAT. `/players` is available on Free and supports `team_ids[]`. `/stats` (Game Player Stats) also requires ALL-STAR/GOAT. The authorization header format is `Authorization: YOUR_API_KEY` and is correct in this code.

Do not claim the user's key is invalid or demand an upgrade without running the in-app Settings → TEST BALL DONT LIE ACCESS diagnostics. A working `/teams` plus working `/players` but 401 on `/players/active` indicates the active endpoint tier restriction. If `/players` works but `/stats` fails, the roster can load but player projections cannot be built from BDL logs.

## Reported Streamlit widget issue

Old trace named assignment to `st.session_state.edge_game` and `edge_nav` inside `edge_ui.render()` immediately before rerun. The current uploaded ZIP did not contain that exact old source line. The updated project uses `edge_game_picker` for the selectbox and `edge_game` for the selected-game value; all dynamically created widgets should retain explicit stable keys. Still run a real Streamlit runtime test and exercise game change → Players → detail → Back → another game → refresh.

## High-priority unfinished implementation

1. **Provider live verification:** run the BDL Settings diagnostic on deployed Streamlit Cloud with the user's actual key; record status per endpoint. Never print credentials.
2. **Roster coverage:** verify the `/players` fallback actually returns all currently assigned player records for both teams; identify whether inactive, two-way and deep-bench players require a separate feed. Keep no-odds players visible.
3. **Historical statistics:** if `/stats` is accessible, validate its current response schema, cursor pagination and player-ID mapping. If unavailable, report required tier and investigate a legitimate alternative rather than fabricating stats.
4. **Automatic injuries:** integrate a documented BDL `player_injuries` endpoint only when entitlement permits; map injury statuses to the manual controls and preserve manual overrides.
5. **Confirmed/projected lineups:** integrate documented lineups/projected lineups where the subscription provides them; label confirmed vs projected.
6. **Minutes model:** replace simple proportional allocation with a position/role-constrained rotation optimizer; support minutes restrictions, multiple OUT players, bench roles and exactly 240 regulation team-minutes where roster coverage supports it. Keep a separate overtime scenario.
7. **Injury redistribution:** replace the 35% proxy in `engine.py::project_team` with actual teammate on/off samples where available. Model minutes, FGA/2PA/3PA/FTA, usage, assists, rebound opportunities and efficiency together without double counting. Show sample sizes and a clearly labeled fallback when missing.
8. **Returning players:** implement BEFORE vs AFTER team-wide rotation, including restrictions and temporary opportunity reversal. Current `returning` status is not a return engine.
9. **True DvP:** build league-wide PG/SG/SF/PF/C allowed stats and actual NBA league averages. Current `data_edge.py::defensive_logs` uses selected-team opponents only. Never label this as a league average. Position mapping must respect BDL broad G/F classifications; do not invent PG/SG for generic G.
10. **Game Favors:** model both teams' starters and bench separately using actual minutes/opportunity, injuries, returns, total, spread, implied scores, pace and DvP. Keep insufficient-data labels. Current `engine.py::game_favors_detail` compares output against baselines and is only partial.
11. **Player markets and odds:** integrate player props into primary player detail with provider/source labels and caching. Never load odds on every scenario rerun. Maintain no-line player projections.
12. **Distributions:** replace the uncalibrated normal approximation in `engine.py::market_probability` with a tested empirical or simulation distribution. Use game-level combined outcomes to preserve covariance. Add probability calibration and uncertainty.
13. **Scenarios:** implement separate competitive, blowout, cold, hot, overtime, injury, return, minutes and role adjustments, combinable from baseline. Current cold/hot are variability-based scoring shocks; blowout and injury remain heuristics.
14. **Game consistency:** compare sum of player projections with team implied scores and warn about missing coverage or implausible team totals.
15. **Backtesting/storage:** add SQLite or deployment-appropriate durable storage, pregame snapshots, completed game reconciliation, walk-forward splits, MAE/RMSE/bias/Brier/log loss/calibration, and baseline comparisons. Never claim profitability without validated price-aware testing.
16. **Mobile verification:** run Streamlit and browser tests at 375, 390 and 430 CSS px. Confirm fixed bottom navigation, safe area, no overflow, readable cards and stable navigation. Screenshots must be real runtime captures.

## Files to modify first

- `data_edge.py`: provider coverage, injuries/lineups, complete roster source, defensive dataset.
- `engine.py`: minutes/role/injury/return models, DvP, scenario combinations, distribution simulation, consistency checks.
- `edge_ui.py`: display data provenance, injury feed, complete all-seven market detail, Game Favors and scenario interactions.
- `app.py`: runtime/navigation integration, refresh diagnostics.
- `props.py`: merge or integrate legacy prop lines into the primary player detail page without repeated odds credit use.
- `slip.py`: preserve current functionality and shared client.
- `test_*.py`: expand real behavior tests for each change.

## Required acceptance tests

- Test API success, 401, 403, 404, 429, timeout, 5xx, invalid JSON, empty response, pagination and repeated cursor.
- Verify roster fallback after active endpoint 401 and verify no duplicate player IDs.
- Verify players remain visible when stats endpoint is restricted; all missing projections show unavailable rather than zero.
- Verify 240 minute allocation when enough eligible players are available; no negative minutes; respect per-player restrictions.
- Verify multiple OUT, star return, minute restriction and scenario combinations from the unmodified baseline.
- Verify cold shooting does not change minutes, rebounds or assists.
- Verify hot/cold effects are based on observed player-specific data and unavailable when sample is inadequate.
- Verify PTS+REB=PR, PTS+AST=PA, REB+AST=RA, PTS+REB+AST=PRA in every scenario.
- Verify market probabilities remain 0–1, over+under=1, and combined variance is derived from combined game logs.
- Verify true league averages are calculated from all relevant league data, not the two selected teams.
- Verify game selection, page navigation, player details, filters, back action and refresh without widget exceptions.
- Run the complete test suite and report actual outcomes.

## Environment and delivery caveats

The previous build environment had no Streamlit installation and could not install packages because DNS/network access was unavailable. Python `compileall` passed and 29 pytest tests passed, but Streamlit runtime, live API, browser, mobile viewport and backtesting tests were not run. Re-run them in an environment with the requirements installed before calling this production-ready.

Preserve Streamlit Cloud main file `app.py`, required secrets `APP_PASSWORD`, `ODDS_API_KEY`, `BDL_API_KEY`, optional `ANTHROPIC_API_KEY`, and the existing dark reference design. Keep the bottom navigation and dedicated player detail page. Return a complete project ZIP and explicit truthful test report.
