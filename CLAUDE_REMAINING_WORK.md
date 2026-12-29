# CLAUDE HANDOFF — Finish NBA Edge after NBA.com provider migration

You are continuing an existing NBA Edge Streamlit project. Do not rebuild it from scratch. Inspect the attached repository/ZIP and preserve working behavior. The owner works entirely from an iPhone, GitHub and Streamlit Cloud, so return complete files/project ZIPs and exact mobile-friendly deployment instructions. No instructions that require the owner to manually rewrite large code blocks.

## User-approved visual direction

The uploaded NBA Edge screenshots are the primary visual reference. The user explicitly approved:
- Faithful recreation of the reference design, not a generic dashboard.
- Bottom navigation.
- Dedicated player detail page.
- Dark premium NBA analytics design, mobile-first.
- Test widths 375px, 390px and 430px.
- Main Today screen shows game cards and Game Favors for both teams.
- Player list is compact, with every roster player present even without odds.
- All seven markets on one player detail page: PTS, REB, AST, PRA, PR, PA, RA.
- Keep the existing Streamlit deployment entry point `app.py` and preserve the slip checker.

## Critical provider change already implemented

The user explicitly instructed: stop troubleshooting Ball Don't Lie and get basketball data from NBA.com instead. The current project has already been migrated away from BDL for its live data paths.

**Do not reintroduce Ball Don't Lie. Do not request `BDL_API_KEY`. Do not show BDL error text.**

`data_edge.py` is now the centralized NBA.com adapter and uses:
- `https://stats.nba.com/stats/scoreboardv3` with `GameDate` and `LeagueID=00` for the schedule.
- `https://stats.nba.com/stats/commonteamroster` with `TeamID`, `Season`, `LeagueID=00` for team rosters.
- `https://stats.nba.com/stats/playergamelogs` with season filters for player game logs.
- Local 30-team ID/name directory in `TEAM_DIRECTORY`, `TEAM_BY_ID`, `TEAM_BY_NAME`.

The adapter has browser-style NBA headers, bounded retries, timeouts, response schema parsing (`resultSets` / `resultSet`), caching and safe `ProviderError` categories. It does not send an API key or Authorization header to NBA.com.

**Live access is NOT verified.** The execution environment could not resolve `stats.nba.com` because outbound DNS/network access was unavailable. NBA stats endpoints are public-facing NBA.com endpoints but not a guaranteed third-party public API contract; cloud hosts may be throttled or blocked. After deploy, use Settings → TEST NBA.COM DATA ACCESS. If the cloud host receives 403/429/block HTML, investigate and document that exact behavior. Do not claim the provider works unless the deployed app proves it. Do not replace failed live data with fake stats.

Official data references to verify against current documentation/source:
- NBA.com Stats `ScoreboardV3` endpoint (stats.nba.com).
- NBA.com Stats `CommonTeamRoster` endpoint (stats.nba.com).
- NBA.com Stats `PlayerGameLogs` endpoint (stats.nba.com).
- Official NBA injury report page: https://www.nba.com/players/injury-report (reports are PDFs and update during the day).
- NBA API community endpoint documentation for endpoint parameters: https://github.com/swar/nba_api/tree/master/docs/nba_api/stats/endpoints

## Current project architecture and important files

- `app.py`: Streamlit entry point, password gate, Odds API markets, schedule fetch, navigation state and fixed mobile bottom navigation.
- `edge_ui.py`: all primary page rendering and styling; Today, Players, Matchups, Injuries, Scenarios, Results, Settings.
- `data_edge.py`: NBA.com provider adapter. Key functions: `get`, `_result_rows`, `teams`, `roster`, `_all_player_logs`, `logs`, `games_for_date`, `defensive_logs`, `clear_provider_cache`, `_normalize_log`, `_date_sort_key`.
- `core.py`: `parse_games`, `normalize_nba_game` (legacy alias `normalize_bdl_game` retained only for compatibility), minutes parsing, base stats helpers.
- `engine.py`: baseline rate projections, probability approximation, minutes allocation, team projections, Game Favors, defense profile.
- `props.py`: legacy player prop page, still uses The Odds API and NBA.com game logs.
- `slip.py`: slip OCR and NBA.com player log lookup; no BDL requests.
- `test_core.py`, `test_engine.py`, `test_data_edge.py`: automated tests.
- `.streamlit/secrets.toml.example`: no BDL key; optional ODDS and Anthropic credentials.
- `README.md`: current provider/deployment/limitations notes.
- `IMPLEMENTATION_REPORT.md`: truthful summary of migration and test status.

## Already completed in this migration

1. Removed BDL API client and BDL secret reads from active app path.
2. Added NBA.com ScoreboardV3 schedule adapter and conversion into the event shape consumed by UI.
3. Added static NBA team directory with 30 teams.
4. Added NBA.com CommonTeamRoster adapter; maps roster player ID/name/position/team into existing engine format.
5. Added cached NBA.com PlayerGameLogs retrieval, normalized box-score fields, player/team/game objects and chronological sorting.
6. Schedule remains independent of The Odds API; sportsbook lines are optional and only merged by exact home/away team pair.
7. Updated Settings diagnostics to test NBA.com and removed BDL credentials from example secrets.
8. Updated slip checker and legacy props integration to use NBA.com logs.
9. Explicitly withholds fake defense-versus-position numbers; current `defensive_logs()` returns empty data until a real league-wide calculation is implemented.
10. Added tests for NBA resultSet parsing, HTTP categories, NBA headers/no auth key, team directory, log normalization and ScoreboardV3 event normalization.
11. Local tests currently reported: **31 passed**. Syntax compilation passed.

## Current test/verification boundaries

- `python -m py_compile *.py`: passed.
- `pytest -q`: 31 passed.
- Live NBA.com request: NOT verified (DNS/network unavailable in build environment).
- Streamlit launch/runtime: NOT verified (Streamlit is not installed in build environment).
- Streamlit Cloud deploy: NOT verified.
- iPhone Safari visual testing: NOT performed.
- 375/390/430px viewport checks: NOT performed.
- Backtest and predictive accuracy: NOT performed.

Never upgrade these statuses without actually running the corresponding tests.

## First priority: verify and harden the NBA.com data path

Inspect `data_edge.py` carefully. Validate current endpoint names, parameter casing and response schemas against current NBA.com responses/docs. Specific tasks:

1. Test `scoreboardv3` response shape and make sure `scoreboard.games` is parsed correctly. Confirm whether the endpoint returns `gameTimeUTC`, `gameStatusText`, `homeTeam.teamCity/teamName`, `awayTeam.teamCity/teamName` as currently expected. Normalize all team names to the same names in `TEAM_BY_NAME` (e.g. LA Clippers, Golden State Warriors, New Orleans Pelicans).
2. Verify `commonteamroster` parameter names and result set `CommonTeamRoster`. Confirm name, ID, position and team fields. Handle missing/renamed columns gracefully and preserve the player row with a warning rather than crashing.
3. Verify `playergamelogs` parameters and result set name `PlayerGameLogs`. If one league-wide response is too large or blocked, fetch per team or in controlled chunks with caching. Keep request volume low. Validate the `GAME_DATE` format and ensure latest game logs are actually sorted newest-first.
4. Validate season string calculation for season dates (e.g. calendar year 2026 should map to `2026-27` when month >= October, otherwise prior season).
5. If stats.nba.com blocks Streamlit Cloud, determine whether NBA.com official CDN endpoints provide a legitimate fallback for the requested data. Clearly label fallback coverage and never fabricate. Do not add a paid provider without owner approval.
6. Improve Settings diagnostic to show endpoint-by-endpoint success, last successful request, row counts, cache freshness and safe error category. Never show secret keys or headers.
7. Remove obsolete comments/aliases that imply BDL is still an active source. A compatibility function name may remain only if necessary, but no HTTP calls or secret reads to BDL.

## Complete the product requirements — do not just write a plan

### A. Today / game schedule
- Show all NBA games for selected date, including games with no sportsbook odds.
- Game cards: away/home teams, logos where feasible, local game time, spread/total only when The Odds API provides them, implied team totals only when both spread and total exist.
- Do not claim the Odds API markets are current when cache is stale; show update timestamp and missing line labels.
- Game selection must persist across navigation and reruns. Changing date must clear stale selected game/player context.
- Game Favors for BOTH teams, starters and bench separately. Only use evidence-supported classifications; neutral/insufficient data otherwise. Explain why. Don't equate high game total with every player's over.

### B. Full roster and player details
- Load every player returned by both NBA.com team roster endpoints regardless of odds availability.
- Clearly distinguish NBA roster availability from game-day active/inactive status. CommonTeamRoster is not a definitive game-day active list.
- Player list should show player/team/position/role/status/minutes, PTS/REB/AST/PRA and matchup/volume indicators where supported.
- Dedicated player detail page with all seven markets together: PTS, REB, AST, PRA, PR, PA, RA.
- Show sportsbook line only when supplied. Projection-only players must remain visible.
- Recent game logs, last 3/5/10/15, season, home/away and splits only when sample data exists; always show sample sizes.
- Never show 0 as a substitute for missing statistics. Use unavailable labels.

### C. Projection engine
Inspect `engine.py` and improve current code rather than replacing it with averages. Current implementation is a baseline per-minute model with heuristics. Validate all seven market identities. Separate measured values, estimates and missing data. Make per-minute and minutes assumptions configurable. Shrink small samples. Avoid double-counting correlated adjustments. Provide honest calculation explanations.

### D. Minutes and injury redistribution
- Team regulation budget approximately 240 minutes; no player above reasonable caps; handle OUT, QUESTIONABLE, RETURNING, limited minutes and multiple absences jointly.
- Current `allocate()` is proportional with caps, not position/role constrained. Replace with realistic role/position allocation while keeping total team minutes coherent. Do not assume all players gain equal minutes.
- Returning player must reduce teammate opportunity where supported.
- NBA.com injury report currently exists as an official PDF page at https://www.nba.com/players/injury-report. Implement structured PDF ingestion only if reliable; use NBA's published PDF source and track report timestamp. Do not invent a JSON API. Map names to NBA player IDs carefully, preserve ambiguous names as unresolved.
- If PDF parsing isn't reliable in Streamlit Cloud, show the official report link and maintain manual overrides with clear labels.
- Manual changes must recalculate selected team immediately from baseline and not consume additional Odds API credits.

### E. Scenario engine
Implement independently from baseline, not repeatedly stacked adjustments:
- Normal.
- Cold shooting: same minutes and shot attempts; change points efficiency only; don't arbitrarily reduce rebounds/assists.
- Hot shooting.
- Blowout: team- and player-specific minutes, bench/starting roles and team winning/losing context.
- Competitive game.
- Overtime (explicit scenario or probabilistic component, clearly labeled).
- Injury and return scenarios.
- Custom minutes/role adjustments.
- Combinations (e.g. injury + cold + blowout).
- Show baseline, scenario value, absolute/percentage changes, assumptions and source quality.
- Ensure PRA=PTS+REB+AST; PR=PTS+REB; PA=PTS+AST; RA=REB+AST for every scenario.

### F. Defense versus position
- Current code intentionally withholds DvP; do not relabel selected-team samples as league average.
- Build PG/SG/SF/PF/C opponent allowances for PTS, REB, AST, PRA, PR, PA, RA plus three-pointers/efficiency/opportunity only if reliable data supports them.
- Calculate actual NBA league-wide averages from league-wide source data, not hardcoded constants or just two selected teams.
- Include sample size, season and recent trend, pace-adjusted values only if supported, clear positional mapping limitations and conservative shrinkage.
- If NBA.com endpoints do not support a robust computation without excessive requests, explain exactly what source is missing and leave this section unavailable rather than fabricating.

### G. Probability / custom lines / Game Favors
- Current `engine.market_probability()` is a normal approximation based on historical variance and is explicitly uncalibrated. Do not claim calibration.
- Keep probabilities between 0 and 1; over + under = 1; account for pushes appropriately.
- Combined markets should use game-level combined historical values/covariance where enough samples exist.
- Custom line entry should work when sportsbook line unavailable.
- Add sample count, volatility, model range and data quality.
- Game Favors must distinguish game environment from player vs sportsbook line.

### H. Backtesting and storage
- Implement persistent pregame snapshots if hosting storage is configured; Streamlit local filesystem is ephemeral unless an external persistent DB is configured.
- Chronological walk-forward evaluation only; no future-data leakage.
- MAE/RMSE/bias by market, role, minutes, injury and data coverage; compare season/last5/last10/per-minute baselines.
- Probability calibration and Brier/log loss only with legitimate historical lines and odds.
- Do not claim predictive accuracy or profitability before adequate evaluation.

### I. UI / mobile / navigation
- The uploaded reference screenshots remain primary. No generic Streamlit dashboard.
- User reports bottom navigation rendered as large vertical stacked buttons in iPhone Safari and obstructed page content. Latest CSS attempts a fixed five-column row. Actually test in browser if possible at 375/390/430 widths; inspect Streamlit's DOM for version-specific selectors. Ensure buttons are horizontally aligned, small, tappable, not overlapping content or browser chrome, and safe-area inset is respected.
- Avoid relying only on CSS selectors tied to Streamlit internal class names without testing.
- Ensure every page uses the same dark card system. No wide tables on mobile unless intentionally scrollable.
- Test navigation loops: Today → select game → Players → detail → back → Matchups → Injuries → Scenarios → Settings → Today, then change date/game and refresh.
- Fix all unstable/duplicate widget keys and state mutation after widget instantiation.

### J. Errors and diagnostics
- Show distinct categories for NBA.com 401/403 block, 404, 429, 5xx, timeout, malformed schema, empty legitimate response and parse error.
- No credentials, authorization headers or private request payloads in UI/logs.
- Do not hide provider errors by rendering an empty game list without explanation.
- Keep odds API errors separate from NBA schedule/roster/stats errors.

## Acceptance tests to add/run

- Unit: ScoreboardV3 response normalization; game dates; team names; all 30 team IDs; CommonTeamRoster schema and no duplicates; PlayerGameLogs schema/date sorting; player rows without odds; missing stats.
- API mocked: 200, 401/403, 404, 429, 500, timeout, HTML block page, empty schedule, empty roster, malformed resultSets, retries.
- Roster: both teams loaded, all pages/rows, no duplicates, no-odds players remain visible.
- Engine: all seven market identities; nonnegative projections; minute cap and team total; small sample shrinkage; baseline unchanged; missing values not zero-filled.
- Injury: star out, starter out, bench out, return, multiple out, minute restriction, no impossible rotation totals.
- Scenario: cold only, hot only, blowout only, overtime, injury+cold, cold+blowout, all combined, reset.
- Navigation: stable selected game, stable keys, no widget conflict across reruns.
- UI: 375/390/430 viewport, no horizontal page overflow, bottom nav not stacked or covering page, long player/team names, empty/error states.
- Integration: Streamlit launch and live NBA.com request from deployed app.
- Backtesting: only mark done after real historical data is evaluated chronologically.

## Deployment and secrets

Keep `app.py` as the Streamlit Cloud main file. Existing optional secrets:
- `APP_PASSWORD` if password gate is enabled.
- `ODDS_API_KEY` optional for sportsbook markets.
- `ANTHROPIC_API_KEY` optional for slip screenshot OCR.
- Do not require or read `BDL_API_KEY`.

Do not add paid providers or new required secrets without telling the owner first. Preserve `requirements.txt` compatibility and add only necessary dependencies.

## Final delivery requirements

Return a complete updated project ZIP, not snippets. Include:
1. Change report.
2. Provider coverage table (implemented / live verified / blocked / unavailable).
3. Error resolution report.
4. Actual projection methodology as coded.
5. Exact test commands and results, distinguishing syntax/unit/integration/live/browser/mobile/backtest.
6. Remaining unfinished items with exact files/functions and acceptance criteria.
7. iPhone-friendly GitHub upload and Streamlit Cloud redeploy steps.
8. Actual mobile screenshots only if genuinely captured from a running app.

Do not claim full completion if live NBA.com access, mobile browser tests, full injury engine, true league-wide DvP or backtesting remain unfinished. Work through as much implementation as possible before handoff.
