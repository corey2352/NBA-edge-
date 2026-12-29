# NBA Edge implementation report

Build date: 2026-12-29

## Source audit

Project supplied: `nba_edge_mobile_rebuild.zip` (31 archive entries; 12 source/docs/test files plus Python/pytest cache artifacts).

Main architecture is a small Streamlit application: `app.py` owns page routing and odds retrieval; `edge_ui.py` renders pages; `data_edge.py` loads Ball Don't Lie data; `engine.py` calculates projections; `core.py` contains pure parsing and market helpers; `props.py` contains a legacy prop-line page; `slip.py` contains the slip OCR/checker; tests are in `test_core.py` and `test_engine.py`.

## Two reported errors

### BDL HTTP 401

- **Request location:** `data_edge.py`, `roster()`.
- **Old request:** `GET https://api.balldontlie.io/v1/players/active`.
- **Auth source:** `st.secrets['BDL_API_KEY']`.
- **Old header:** `Authorization: <key>`; this matches official documentation.
- **Endpoint status:** endpoint is current and documented.
- **Subscription finding:** current official BDL NBA tier table says `/players/active`, `/player_injuries`, and game `/stats` require ALL-STAR or GOAT; `/players` and `/teams` are Free-tier endpoints.
- **Most likely explanation:** if the configured account is Free, `/players/active` returns 401 because it is not included. If account is ALL-STAR/GOAT, a 401 could instead indicate invalid/wrong key, account/league mismatch or another provider-side entitlement issue.
- **Implemented fix:** centralized BDL client and automatic fallback to `/players?team_ids[]=...` if `/players/active` returns 401. Historical stats errors no longer cause the roster UI to disappear; unavailable projections show `—`.
- **Verification:** official documentation inspected; fallback and HTTP behavior covered by mocked unit tests. No live credential was supplied, so no account-level authentication or live subscription test was possible.

### StreamlitWidgetAlreadyInstantiatedError

- **Reported old trace:** assignment to `st.session_state.edge_game` and `edge_nav` followed by `st.rerun()` inside the old `edge_ui.render()` path.
- **Uploaded project state:** current ZIP did not contain the exact old line shown in the trace. The game selectbox used `game_picker`, and the stored selection used `edge_game`, so the direct same-key assignment conflict was not reproducible by source inspection.
- **Implemented hardening:** dedicated `edge_game_picker` key distinct from `edge_game`; stable unique keys for navigation, player filter, player detail, scenarios, injury controls, slip checker and legacy prop widgets; navigation rendered once; changing games clears player detail selection; app page state remains separate from widget-owned keys.
- **Verification:** static widget-key inventory and Python syntax checks; no Streamlit runtime was available to reproduce the original exception end-to-end.

## Implemented changes

- `data_edge.py`: centralized Ball Don't Lie request handling, auth, retries, timeouts, HTTP categories, JSON schema validation, pagination, duplicate prevention, pagination cap and active-player fallback.
- `app.py`: stable page routing, dedicated widget keys, safer Odds API response handling/retries and fixed mobile navigation container.
- `edge_ui.py`: roster/statistics loading separated; roster remains visible if stats endpoint is restricted; no-history projections display unavailable; custom line probability interaction; hot/cold scenario view; BDL diagnostic controls.
- `engine.py`: season/recent per-minute blend (45/25/20/10), player-specific observed efficiency variability for cold/hot shocks, historical market variance probability helper, combined-market variance from game-level combined observations.
- `core.py`: parses minutes including seconds instead of truncating them.
- `slip.py`: Ball Don't Lie calls route through the shared client; widget keys added.
- `props.py`: widget keys added; shared client errors handled.
- `test_data_edge.py`: mocked API tests added.
- `.streamlit/secrets.toml.example`, `.gitignore`, `README.md` added/updated.

## Tests actually executed

- Python `compileall`: passed.
- Pytest: 29 passed.
- API tests: mocked only; no live BDL credentials or API calls.
- Streamlit runtime: not run; Streamlit is not installed in this isolated build environment and package installation was blocked by unavailable network/DNS.
- Browser/visual testing: not run.
- 375px / 390px / 430px viewport testing: not run.
- Predictive backtesting: not run; no historical pregame snapshots or durable results store.

## Feature status

| Feature | Status | Notes |
|---|---|---|
| NBA odds schedule/spread/total | Existing integration retained | No live key verification |
| BDL shared API client | Implemented, mocked-tested | Live key not verified |
| Active roster 401 fallback | Implemented, mocked-tested | Uses `/players` fallback |
| Full active roster | Partial | Provider records only; not guaranteed inactive/deep bench |
| Player historical logs | Existing integration retained | Requires ALL-STAR or GOAT per current BDL tier table |
| Seven markets | Implemented | Derived from PTS/REB/AST |
| Weighted baseline | Implemented | 45/25/20/10 assumed, not optimized |
| Minute allocation | Partial | Proportional historical minute allocation with 48-minute caps |
| Cold/hot scenarios | Partial | Uses observed player-level scoring efficiency variability where sample allows |
| Blowout | Heuristic | Role-based minutes; not calibrated |
| Injury redistribution | Heuristic | 35% missing-player production proxy; not teammate on/off model |
| Returning-star redistribution | Not implemented | `returning` currently remains active in the rotation only |
| True NBA-wide DvP | Not implemented | Existing sample is selected-team opponent box scores |
| Game Favors | Partial | Starter/bench modeled change vs baselines, not comprehensive environment model |
| Custom-line probabilities | Implemented, uncalibrated | Normal approximation using historical variance |
| Automatic sportsbook player props | Not integrated into primary detail | Legacy props page remains separate |
| Backtesting/results storage | Not implemented | Requires persistence and pregame snapshots |
| Fixed mobile navigation CSS | Implemented, unverified | No browser render available |
| Slip checker | Preserved | API now uses shared BDL adapter |

## Remaining blockers

1. Live BDL credentials and account tier must be tested in deployed Settings.
2. If `/players` fallback works but `/stats` is 401, historical projection data needs NBA ALL-STAR or GOAT entitlement or a verified alternate provider.
3. Complete inactive/deep-bench roster source is still required.
4. Official injury and confirmed lineup feeds need integration.
5. Historical teammate on/off data, role/usage redistribution and return-from-absence modeling need implementation.
6. True league-wide positional defensive baselines need a complete league dataset.
7. Distribution calibration, empirical simulation, walk-forward backtesting and persistent storage remain.
8. Streamlit launch and real iPhone viewport verification must be performed after deployment.
