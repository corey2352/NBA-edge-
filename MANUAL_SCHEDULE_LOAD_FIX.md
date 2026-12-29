# Manual schedule loading

The authenticated app shell does not automatically request external data. The user selects a date and taps **Load NBA schedule**. ESPN is the primary schedule provider; NBA.com ScoreboardV3 is the secondary fallback. A valid empty ESPN slate is displayed as no games, while provider failures are surfaced with a manual refresh path.

See `CHANGE_REPORT.md` for current provider order, test coverage and known limitations.
