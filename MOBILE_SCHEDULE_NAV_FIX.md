# NBA.com schedule/data migration

This build removes Ball Don't Lie from the application data path and moves basketball data retrieval to NBA.com stats endpoints.

- Schedule: NBA.com `ScoreboardV3` (`stats.nba.com/stats/scoreboardv3`).
- Team rosters: NBA.com `CommonTeamRoster` (`stats.nba.com/stats/commonteamroster`).
- Player game logs: NBA.com `PlayerGameLogs` (`stats.nba.com/stats/playergamelogs`).
- Sportsbook markets remain optional and continue to come from The Odds API.
- No BDL API key or subscription is required or read.

The bottom-navigation layout from the preceding mobile hotfix is retained. Automated syntax and unit tests passed (31 tests). Actual iPhone browser layout and live NBA.com access were not verified in this environment. NBA.com stats endpoints may block or rate-limit cloud hosting; use Settings → TEST NBA.COM DATA ACCESS after deploying.

Automatic injury report parsing, confirmed lineups, true league-wide defense-versus-position, fully developed scenario engines and historical backtesting remain unfinished. See `CLAUDE_REMAINING_WORK.md` for the detailed implementation handoff.
