# NBA Edge experimental upgrade

Run: `streamlit run app.py`
Test: `python -m pytest -q`

Secrets: APP_PASSWORD, ODDS_API_KEY, BDL_API_KEY; ANTHROPIC_API_KEY optional for slip OCR. Never commit secrets.

New modules: engine.py (pure heuristic projection), data_edge.py (cached BDL adapter), edge_ui.py (game, player, matchup and scenario interface). Existing slip checker preserved.

Important limitations:
- No live API credentials were available. Endpoint, pagination, provider plan, data schema and deployment are unverified.
- Active roster endpoint is filtered by current team; it is not a guaranteed complete official game-day roster.
- Defense uses recent opponent player box scores grouped by listed position; comparison is pooled from selected opponents, not the full NBA league average. No matchup tracking or pace adjustment.
- Injury and return scenarios are manual; no official injury feed or historical on/off usage. Returning status does not automatically restore medically verified workload.
- Projected starters are top historical minute players, not confirmed lineups.
- Opportunity allocation is a heuristic, not shot-level or possession-level modeling. Cold shooting is an illustrative 18% points reduction. Blowout risk and minutes are heuristic and not calibrated.
- No historical backtesting, durable database, scheduled jobs, true mobile viewport tests, or real deployment verification.
- Prop line loading makes one request per market on first uncached request; check provider credits. Market availability and names need live verification.
- Install requirements before deployment; merge existing requirements if your repository has additional dependencies.
