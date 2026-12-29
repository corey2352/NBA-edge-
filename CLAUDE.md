# NBA Edge AI
Owner uses only an iPhone and is nontechnical. Give tap-by-tap steps; run all commands yourself.
Never commit secrets. Never show invented or sample numbers as real. Keep tests passing.
Secrets (Streamlit): APP_PASSWORD, ODDS_API_KEY.

## Setup tasks
- Add .streamlit/config.toml with `[theme] base="dark"`.
- Add .github/workflows/test.yml running pytest on every push.

## Build order (one per session, with tests)
1. Stats data: choose a provider that works from cloud servers (stats.nba.com often blocks them). Stable player IDs. Persistent database.
2. Baseline minutes, PTS, REB, AST and combos, with intervals. Backtest without future data.
3. Injuries, lineups, on/off splits with shrinkage, volume redistribution that conserves team totals, returning players.
4. Blowout and overtime models, trained and calibrated on history.
5. Player props, scenario simulator, results and accuracy pages, scheduled refresh.
Potential assists and rebound chances need tracking data: confirm a source before promising them.
