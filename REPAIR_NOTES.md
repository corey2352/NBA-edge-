# Repair notes
- Schedule and odds: The Odds API only. NBA.com and ESPN scoreboard schedule code removed.
- Rosters and player game logs: ESPN (previously NBA.com).
- "Los Angeles Clippers" is mapped to the app's "LA Clippers" so that game loads.
- The Odds API lists upcoming/live games only; past dates show as not listed.
- ESPN responses were tested with mocks, not the live service. ESPN's endpoints are unofficial and can change.
- Older tests for the removed NBA.com/ESPN scoreboard paths were replaced.
Older .md files in this folder describe the previous design.

## Streamlit Secrets
APP_PASSWORD = "your-password"
ODDS_API_KEY = "your-odds-api-key"
# Optional, only for reading slip screenshots
ANTHROPIC_API_KEY = "your-key"
