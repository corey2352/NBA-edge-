# NBA Edge implementation report — NBA.com migration

## Scope completed in this update

- Removed Ball Don't Lie from the live schedule, roster, player-statistics and slip-checker data paths.
- Replaced the provider adapter in `data_edge.py` with NBA.com stats endpoints.
- Changed `app.py` to normalize NBA.com ScoreboardV3 records.
- Added NBA.com team ID/name directory and roster normalization.
- Added cached league-level player game-log retrieval and normalization.
- Kept The Odds API optional and separate from schedule existence.
- Updated Settings diagnostics to test NBA.com rather than BDL.
- Updated slip checker and legacy props helper to use NBA.com player game logs.
- Removed BDL secret from `.streamlit/secrets.toml.example`.
- Replaced BDL documentation with NBA.com data coverage and deployment limitations.

## Provider endpoints used

| Data | Endpoint | Implementation status | Live verified |
|---|---|---|---|
| Schedule | `stats.nba.com/stats/scoreboardv3` | Implemented | No — outbound DNS/network unavailable here |
| Team roster | `stats.nba.com/stats/commonteamroster` | Implemented | No |
| Player game logs | `stats.nba.com/stats/playergamelogs` | Implemented | No |
| Team identity | Local NBA team ID directory | Implemented | Static mapping, not a live call |
| Injuries | NBA.com official injury report PDF page | Link/manual override only; PDF parsing unfinished | No structured ingestion |
| Starting lineups | Not implemented | Unfinished | No |
| True league-wide DvP | Not implemented | Unfinished | No |
| Odds/markets | The Odds API | Existing integration preserved | Not live verified |

NBA.com stats endpoints are public-facing endpoints, but are not guaranteed third-party API contracts. They can be rate-limited or blocked on cloud hosting. No credential or subscription upgrade is required by this adapter, but network access is not guaranteed.

## Files changed

- `data_edge.py` — complete NBA.com adapter and normalized models.
- `core.py` — NBA.com ScoreboardV3 event normalization; legacy function name remains as an alias for compatibility.
- `app.py` — imports and schedule provider wording updated.
- `edge_ui.py` — provider errors, team roster messaging, Settings diagnostics, injury report link and DvP limitations updated.
- `slip.py` — player logs retrieved through NBA.com adapter.
- `props.py` — removed BDL dependencies; uses NBA.com logs and documents injury ingestion limitation.
- `test_data_edge.py` — mocked NBA.com response, schema, HTTP, normalization and season tests.
- `test_core.py` — ScoreboardV3 normalization tests.
- `.streamlit/secrets.toml.example` — removed BDL key.
- `README.md` — rewritten deployment/provider/limitation notes.
- `CLAUDE_REMAINING_WORK.md` — replaced with current continuation handoff.

## Test results actually executed

- Python syntax compilation: passed for all project Python files.
- Pytest: 31 passed.
- NBA.com live request: not verified; environment DNS lookup for `stats.nba.com` failed.
- Streamlit runtime: not verified; Streamlit package is not installed in this execution environment.
- Streamlit Cloud runtime: not verified.
- Mobile Safari visual testing: not performed.
- Backtesting / model accuracy: not performed.

## Required Streamlit secrets

- `APP_PASSWORD` — required only if password gate remains enabled.
- `ODDS_API_KEY` — optional, for sportsbook markets.
- `ANTHROPIC_API_KEY` — optional, for slip image OCR.
- `BDL_API_KEY` — no longer required; remove it if desired.

## Important

Do not describe the NBA.com endpoints as live verified until the deployed Settings → TEST NBA.COM DATA ACCESS action succeeds. If NBA.com blocks Streamlit Cloud, implement a clearly labeled alternative data provider rather than reintroducing BDL or showing synthetic player data.

## Password accepted but app appears stuck — startup hotfix

- Reordered startup requests so the NBA schedule loads before optional Odds API markets.
- Reduced NBA.com request timeout from `(4, 12)` to `(2, 5)` seconds.
- Disabled automatic NBA.com retries during initial page rendering; retry loops could make the app appear frozen after login.
- Reduced Odds API request timeout from `(4, 10)` to `(2, 5)` seconds and disabled automatic retries on the initial page load.
- Added clear loading labels for schedule and optional market retrieval.
- Preserved the password gate and `APP_PASSWORD` secret requirement.

Verification after this hotfix:
- Python syntax compilation: passed.
- Pytest: 31 passed.
- Streamlit runtime/login test: not run (Streamlit is not installed in this environment).
- Live NBA.com/Odds API test: not run (outbound provider access unavailable here).
- Streamlit Cloud/iPhone Safari test: not run.

If the password is accepted but it still hangs after deployment, the exact Streamlit Cloud log traceback is required; do not share the password or secret values.
