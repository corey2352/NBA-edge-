# NBA Edge — Streamlit application

NBA Edge is the existing mobile-first Streamlit NBA analytics application. This repair keeps the existing projection engine, player/game pages, manual availability controls, scenarios, results/settings views and slip checker. It does not replace the project with a new app.

## Deployment

- Streamlit Cloud main file: `app.py`
- Python dependencies: `requirements.txt`
- Required secret when the password gate is enabled: `APP_PASSWORD`
- Optional but strongly recommended `ODDS_API_KEY`: current NBA events, spreads/totals and player props; used as a schedule fallback if ESPN fails
- Optional `ANTHROPIC_API_KEY`: slip screenshot OCR
- `BDL_API_KEY` is not read or required

## Schedule and scoreboard providers

`data_edge.py` now uses the following bounded, cached provider order for a selected date:

1. ESPN public scoreboard: `https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=YYYYMMDD&limit=500`
2. The Odds API current NBA odds/events: `https://api.the-odds-api.com/v4/sports/basketball_nba/odds?regions=us&markets=spreads,totals`
3. NBA.com ScoreboardV3 fallback: `https://stats.nba.com/stats/scoreboardv3?GameDate=YYYY-MM-DD&LeagueID=00`

ESPN game records are normalized to the existing event format with ESPN game ID, home/away names and abbreviations, UTC tipoff, status, scores and venue when present. When `ODDS_API_KEY` is configured, The Odds API is queried independently for current bookmaker-listed events and spread/total markets. Markets are joined to ESPN games by normalized home/away names; the ESPN game ID remains the schedule ID and the distinct Odds API event ID is stored for player-prop requests. If ESPN fails or returns an empty slate, current bookmaker-listed Odds API events can provide a fallback schedule. NBA.com remains the last fallback. An Odds API empty result is not treated as proof that there are no games, because that provider only returns events currently listed by bookmakers.

If all providers fail, the error includes the ESPN, Odds API (when configured) and NBA.com outcomes instead of showing only the final NBA.com failure. Settings diagnostics also show each provider separately. Schedule results are cached for five minutes; Odds API event/market results are cached for two minutes. Network calls have finite connect/read timeouts and no retry loop. The authenticated app shell does not call external providers automatically; the user explicitly loads the selected date.

## Player / roster data coverage

- Team directory: static NBA team IDs, full names and abbreviations (30 teams).
- Roster: NBA.com `CommonTeamRoster`, cached one hour.
- Historical player game logs: NBA.com `PlayerGameLogs`, cached six hours; filtered locally to the selected roster. This remains the current historical player-stat provider and is still vulnerable to NBA.com cloud-host blocking; ESPN player-gamelog fallback is not yet implemented in this project.
- Box-score fields parsed: minutes, points, rebounds, assists, steals, blocks, turnovers, FGM/FGA, 3PM/3PA, FTM/FTA and shooting percentages when present.
- Advanced opportunity fields (usage rate, rebound chances, potential assists, touches, drives and assist opportunities), automated injury/news ingestion and confirmed starting status are not currently provided. They are not substituted with averages or fabricated zeros; the UI notes these limitations.
- NBA.com roster and historical-stat requests remain independent from schedule loading. Their failures are caught in the player view and do not block the app shell or schedule.
- NBA-wide defense-versus-position remains unavailable rather than being estimated from an incomplete selected-team sample.

## Navigation and startup

The old fixed bottom navigation has been removed. Streamlit's native top-left sidebar toggle (hamburger) opens the app navigation. The sidebar contains Today, Players, Matchups, Injuries, Scenarios, Results, Settings and Slip checker. It starts collapsed and uses native touch-friendly controls.

After a successful password check, the app renders immediately. Schedule retrieval is user-triggered with **Load NBA schedule**; refresh clears cached schedule data and requires a fresh manual load. The existing `APP_PASSWORD` secret and constant-time password comparison are preserved.

## Diagnostics

Settings includes provider status diagnostics with provider name, success/failure, HTTP status when available, last update time and a short safe error description. Secrets and authorization headers are not shown. Schedule, roster, player logs and optional odds failures are not treated as the same provider failure.

## Tests and verification

Run:

```bash
python -m py_compile app.py core.py data_edge.py edge_ui.py engine.py props.py slip.py
pytest -q
```

The test suite includes mocked ESPN event normalization, date parameter construction, ESPN timeout handling, ESPN-first behavior, Odds API market parsing/joining and fallback schedule behavior, NBA.com fallback and aggregate provider failure diagnostics. Passing mocked tests verifies local parsing and fallback logic only.

Live endpoint checks and Streamlit Cloud/browser/mobile tests were not possible in the repair environment: outbound DNS resolution failed for ESPN and the `streamlit` executable was not installed in the runtime. The actual ESPN/NBA.com response from the deployed Cloud host therefore remains unverified. The hamburger interaction is Streamlit's native sidebar, but iPhone Safari viewport testing remains outstanding.

## Existing feature limitations retained

Automatic injury PDF parsing, confirmed lineup ingestion, complete role-constrained minute redistribution, robust league-wide DvP, fully validated probability calibration, persistent snapshots and chronological backtesting are not implemented by this repair. Existing projection/scenario calculations have been retained rather than replaced with placeholder models. No profitability or prediction-accuracy claim is made.

## Streamlit Cloud deployment

1. Download/unzip the project and upload the contents of `nba_edge_manual_schedule` to the existing GitHub repository, preserving its current project files and history.
2. In Streamlit Cloud, open the existing app and confirm **Main file path** is `app.py`.
3. In **Manage app → Settings → Secrets**, preserve `APP_PASSWORD` and any existing optional keys. Do not paste secrets into GitHub or the ZIP.
4. Commit/push the updated project and reboot the existing Streamlit Cloud app.
5. Enter the existing password. The main app should render without waiting for data providers.
6. Open the sidebar hamburger at the top-left, choose Today, select a date and tap **Load NBA schedule**. Use Refresh to request fresh schedule data.
7. Open Settings → Provider status & diagnostics to inspect the schedule provider result.

No new paid API subscription or required secret was added.
