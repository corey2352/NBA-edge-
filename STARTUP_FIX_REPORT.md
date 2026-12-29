# Startup and authentication behavior

The `APP_PASSWORD` gate is preserved. A successful password check reruns into the authenticated app shell without waiting for schedule, roster, player-statistics or odds requests. Schedule retrieval is user-triggered and uses bounded provider requests with no retry loop.

The Streamlit Cloud and mobile-browser startup flow could not be live-tested in this environment. See `CHANGE_REPORT.md` for exact verification results.
