# NBA Edge AI — mobile-first Streamlit rebuild

## Run / deploy

```bash
pip install -r requirements.txt
streamlit run app.py
```

The Streamlit Cloud main file remains `app.py`. Python 3.11 or 3.12 is recommended for deployment compatibility; the code was syntax-checked under Python 3.13 in the build environment.

## Required Streamlit Secrets

Copy the names from `.streamlit_secrets.toml.example` into **Streamlit Cloud → App → Settings → Secrets**. Do not commit actual credentials.

- `APP_PASSWORD`: password gate for the app.
- `ODDS_API_KEY`: The Odds API schedule, spreads and totals.
- `BDL_API_KEY`: Ball Don't Lie team/player/statistics data.
- `ANTHROPIC_API_KEY`: optional slip screenshot reading only.

## BDL roster HTTP 401 — verified documentation findings

The project requested `GET https://api.balldontlie.io/v1/players/active`, which is a real, documented endpoint; it has not been removed. The current official NBA tier table states:

- `/teams` and `/players`: Free, ALL-STAR and GOAT.
- `/players/active`, `/player_injuries`, and `/stats` (game player stats): ALL-STAR and GOAT, not Free.

The API documents the header as `Authorization: YOUR_API_KEY`; this project uses that exact format and reads `BDL_API_KEY` from Streamlit Secrets. The 401 response can mean an invalid key or an endpoint not included in the account tier.

**Implemented fallback:** if `/players/active` returns 401, the app tries the documented `/players` endpoint with `team_ids[]` and cursor pagination. This can restore team-assigned player records on a Free key. Historical `/stats` remains tier restricted; if it returns 401, the app keeps the roster visible and marks projections unavailable instead of showing false zero projections.

In Settings, **TEST BALL DONT LIE ACCESS** checks `/teams`, `/players/active`, `/players`, and `/stats` from the deployed app. A successful `/teams` request plus failed `/players/active` and successful `/players` strongly indicates an active-endpoint tier restriction rather than a completely invalid key. This does not reveal the user's subscription billing details.

Official documentation: https://docs.balldontlie.io/

## Implemented in this update

- Centralized Ball Don't Lie API client in `data_edge.py`.
- Correct Authorization header, trimmed secret, request timeout, transient retries, safe status categories, JSON validation, cursor pagination, duplicate-ID protection, pagination safety limit, and no credential exposure in errors.
- `/players/active` → `/players` fallback on HTTP 401.
- Player roster loading separated from historical stats loading, so roster rows remain visible if `/stats` is blocked.
- Full roster returned by the provider remains visible even if an individual player has no logs or no sportsbook line; unavailable projections display as `—` rather than zero.
- Slip-checker Ball Don't Lie requests now use the shared client and pagination.
- Explicit stable widget keys across app navigation, game picker, filters, player detail, scenarios, slip checker and legacy props page.
- Separate app navigation key from selected-game state; changing games clears the open player detail state.
- Fixed bottom navigation container with safe-area spacing and compact mobile controls.
- Baseline now blends season, last 10, last 5 and last 3 per-minute production using default weights 45/25/20/10. These are assumptions, not optimized weights.
- Cold/hot scoring shocks use each player's observed scoring-efficiency variability where at least five games support an estimate; no artificial adjustment is applied when the sample cannot estimate variability.
- Added custom-line probability estimate using historical game-level market variance. Combined markets are formed from each game's actual combined result, preserving observed covariance. Probabilities are explicitly uncalibrated.
- Added a BDL access diagnostic in Settings.

## Actual limitations — do not interpret as completed

- **Rosters:** `/players` fallback is a team-assigned player directory, not a guaranteed official inactive/deep-bench roster snapshot. Two-way and historical roster status can be incomplete.
- **Statistics:** `/stats` requires ALL-STAR or GOAT according to the current official tier table. A Free key may show player records but not historical projections.
- **Injuries:** the current main UI still uses manual overrides. Automatic official injury reports are not integrated into the primary page.
- **Injury redistribution:** still a conservative 35% opportunity proxy distributed by baseline minutes. It is not teammate on/off analysis and does not jointly model usage, touches, attempts, assists, rebound chances or efficiency.
- **Returning players:** a `returning` status currently means available; no validated full-team return redistribution or minutes restriction model exists.
- **Minutes:** 240-minute team allocation is proportional to available historical minutes with per-player caps. It does not build a position-constrained 5-player rotation, coach-specific substitutions, overtime allocation or a full rotation for players without logs.
- **Defense vs position:** the comparison sample is drawn from the selected teams' recent opponent box scores. It is not an NBA-wide league average. Do not call it a true league rank.
- **Position:** Ball Don't Lie broad positions such as G/F may not map reliably to PG/SG/SF/PF. Those are left unclassified for DvP rather than guessed.
- **Game Favors:** currently summarizes modeled changes versus individual historical baselines, not a fully evidence-weighted game-wide starter/bench environment model.
- **Scenarios:** cold/hot are variability-based scoring-efficiency shocks; blowout is a role-based heuristic. Injury scenario aliases are not independent on/off models. Overtime and player-specific competitive-game distributions are not implemented.
- **Probabilities:** normal approximation from historical variance; no calibration, reliability study or profit claim. No sportsbook prop lines are automatically loaded in the primary player page.
- **Backtesting / persistence:** no durable prediction database, pregame snapshots, final-stat reconciliation or walk-forward model validation.
- **UI verification:** no Streamlit runtime, browser or mobile viewport renderer was available in the build environment. The responsive CSS was statically inspected, not visually verified at 375/390/430px.

## Tests run in this package build

Run `python -m pytest -q`.

The current suite covers parsing, core projection arithmetic, minute budget allocation, all seven market identities, scenario consistency, cold/hot sample behavior, probability bounds, BDL auth header, status classification, pagination, roster fallback and safe timeout errors. It does not prove live API access, Streamlit rendering, prediction accuracy or profitability.

## Updating from an iPhone

1. Download the updated ZIP from this chat and extract it in the iPhone Files app.
2. Open your GitHub repository in Safari or the GitHub app.
3. Replace the existing project files with the extracted files (keep your repository's existing Streamlit main path as `app.py`).
4. Do not upload `.streamlit/secrets.toml`, real API keys, `__pycache__` or `.pytest_cache`.
5. Commit the changes to the branch connected to Streamlit Cloud.
6. Open Streamlit Cloud, select the app and use **Reboot** if it does not redeploy automatically.
7. Confirm `APP_PASSWORD`, `ODDS_API_KEY`, and `BDL_API_KEY` exist under app Secrets. Optional slip OCR requires `ANTHROPIC_API_KEY`.
8. In the app, open More → Settings → **TEST BALL DONT LIE ACCESS** and review each endpoint result.

If Streamlit Cloud uses a different repository path, preserve that existing path; do not change the main file unless the repository structure has changed.
