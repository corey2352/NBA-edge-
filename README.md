# NBA Edge — Streamlit application

NBA Edge is a mobile-first Streamlit NBA analytics application. The project now uses NBA.com stats endpoints for its basketball schedule, team rosters and player game logs. Ball Don't Lie has been removed from the live application data path.

## Deployment

- Streamlit Cloud main file: `app.py`
- Python dependencies: `requirements.txt`
- Required secret only when the password gate is enabled: `APP_PASSWORD`
- Optional `ODDS_API_KEY`: sportsbook spreads, totals and prop markets. The game schedule still loads without it.
- Optional `ANTHROPIC_API_KEY`: screenshot-based slip OCR.
- `BDL_API_KEY` is no longer read or required. You can remove it from Streamlit Cloud Secrets.

## NBA.com data integration

`data_edge.py` is the centralized NBA.com adapter. It uses:

- `https://stats.nba.com/stats/scoreboardv3` — schedule for a requested date.
- `https://stats.nba.com/stats/commonteamroster` — current-season team roster.
- `https://stats.nba.com/stats/playergamelogs` — league player game-log dataset, filtered locally to the selected roster players.
- A static directory of NBA team IDs/names, avoiding an unnecessary provider request for team identity.

The adapter sends browser-style NBA stats headers, applies bounded retries and timeouts, validates the `resultSets` schema, caches results, and returns safe diagnostic categories. It never sends an API key or Authorization header to NBA.com.

**Important limitation:** NBA stats endpoints are public-facing NBA.com endpoints but are not a guaranteed, supported third-party public API contract. NBA.com can change schemas, throttle requests, or block cloud-host IP ranges. This environment could not make outbound requests to `stats.nba.com` (DNS/network unavailable), so live access from your Streamlit Cloud deployment has not been verified. Use Settings → TEST NBA.COM DATA ACCESS after deployment. If Streamlit Cloud receives HTTP 403/429 or a block page, the next step is a documented alternative source or a permitted NBA data feed—not another Ball Don't Lie key.

## Injury data

NBA publishes its official injury report at [NBA.com Injury Report](https://www.nba.com/players/injury-report). Reports are published as PDFs and updated during the day. This project currently links to the official report and retains manual availability overrides, but it does **not** yet parse the PDF into structured automatic player injury records. Do not treat manual overrides as official live injury data.

## Current implemented behavior

- Schedule retrieval is separate from odds retrieval. Scheduled games can be shown even if no sportsbook markets are returned.
- The Odds API remains optional and supplies spreads/totals/props only where available.
- Both selected teams' NBA.com rosters are loaded from `CommonTeamRoster`.
- Player game logs are requested in one cached league-level call and filtered to roster player IDs.
- Players without logs remain visible but receive no fabricated projection.
- Existing projection engine, seven derived markets, manual injury controls, slip checker, and bottom navigation are retained.
- NBA-wide defense-versus-position averages are intentionally withheld. The prior selected-team sample was not a genuine league average and must not be represented as one.

## Known limitations / next development tasks

1. Verify NBA.com ScoreboardV3, CommonTeamRoster and PlayerGameLogs live from Streamlit Cloud.
2. Add robust fallbacks for NBA.com cloud-host blocking, while keeping provider labels visible.
3. Parse the official NBA injury-report PDFs and map player names to NBA IDs; track report timestamp and status source.
4. Add confirmed starting lineups and distinguish confirmed/projected roles.
5. Implement full-team minute allocation with position/role constraints and realistic injury/return redistribution.
6. Implement true league-wide defense-versus-position data and actual league baselines. Current DvP is unavailable, not inferred.
7. Complete cold/hot shooting, blowout, overtime and combined scenario models with independently explainable assumptions.
8. Add distribution calibration, probability validation and custom-line workflows. Current probability estimates are not calibrated.
9. Add persistent pregame snapshots and chronological backtesting. No accuracy or profitability claim is supported yet.
10. Run actual Streamlit browser and iPhone viewport checks at 375, 390 and 430 CSS pixels. These were not possible in this environment.
11. Audit the mobile bottom navigation in deployed Safari; Streamlit's own toolbar/browser UI can differ by app version and device.

## Tests

Run:

```bash
pytest -q
python -m py_compile app.py core.py data_edge.py edge_ui.py engine.py props.py slip.py
```

The automated tests use mocked NBA.com responses. Passing tests prove parsing and internal behavior only; they do not prove NBA.com will allow requests from your deployed host.


## Password/login troubleshooting

The login now uses an explicit **Unlock NBA Edge** submit button and trims accidental
leading/trailing whitespace from the password and configured secret. If login still
does not unlock:

1. Open Streamlit Cloud → your app → **Manage app** → **Settings** → **Secrets**.
2. Confirm the secret name is exactly `APP_PASSWORD` (case-sensitive).
3. Set it as a quoted TOML string, for example `APP_PASSWORD = "your chosen password"`.
4. Save and reboot the app. Enter the same password and tap **Unlock NBA Edge**.
5. If the password is accepted but the page takes too long, check **Manage app → Logs**.
   NBA.com and optional odds requests now have shorter timeouts; a provider failure should
   show an error instead of waiting through multiple long retries.

Do not paste your real password into chat, GitHub, screenshots, or source files.

## Startup responsiveness hotfix (2026-12-29)

The post-login startup path now requests the NBA.com schedule before optional odds data. NBA.com and Odds API requests use short connect/read timeouts and do not perform automatic retries during initial page rendering. This prevents an unavailable optional odds provider or slow NBA.com response from holding the whole app in a long retry cycle after the password is accepted. Provider failures remain visible as diagnostics; this does not bypass authentication or fabricate games. The deployed Streamlit Cloud app still needs a live verification because this environment cannot run Streamlit or reach NBA.com.
