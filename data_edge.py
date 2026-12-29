"""Ball Don't Lie data adapter with centralized auth, retries, pagination and diagnostics.

The adapter never exposes credentials in exceptions or user-facing messages.
"""
from __future__ import annotations

from typing import Any

import requests
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE = "https://api.balldontlie.io/v1/"


class ProviderError(RuntimeError):
    """Safe provider error carrying a diagnostic category and HTTP status."""

    def __init__(self, category: str, message: str, status_code: int | None = None):
        super().__init__(message)
        self.category = category
        self.status_code = status_code


def _api_key() -> str:
    try:
        key = str(st.secrets.get("BDL_API_KEY", "")).strip()
    except Exception:
        key = ""
    if not key:
        raise ProviderError("configuration", "Add BDL_API_KEY to Streamlit Secrets.")
    return key


def _session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        status=2,
        backoff_factor=0.4,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    return session


_SESSION = _session()


def get(path: str, **params: Any) -> dict:
    """GET one BDL endpoint and validate its JSON object response."""
    key = _api_key()
    url = BASE + path.lstrip("/")
    try:
        response = _SESSION.get(
            url,
            headers={"Authorization": key},
            params=params,
            timeout=(5, 25),
        )
    except requests.Timeout as exc:
        raise ProviderError("timeout", f"Ball Don't Lie timed out while requesting {path}.") from exc
    except requests.RequestException as exc:
        raise ProviderError("network", f"Ball Don't Lie could not be reached for {path}.") from exc

    if response.status_code == 401:
        raise ProviderError(
            "unauthorized_or_tier",
            f"Ball Don't Lie rejected access to {path} (HTTP 401). The key may be invalid, or this endpoint may not be included in the account tier.",
            401,
        )
    if response.status_code == 403:
        raise ProviderError("forbidden", f"Ball Don't Lie denied access to {path} (HTTP 403).", 403)
    if response.status_code == 404:
        raise ProviderError("not_found", f"Ball Don't Lie endpoint or resource was not found: {path} (HTTP 404).", 404)
    if response.status_code == 429:
        raise ProviderError("rate_limited", f"Ball Don't Lie rate limit reached for {path} (HTTP 429).", 429)
    if response.status_code >= 500:
        raise ProviderError("provider_outage", f"Ball Don't Lie is temporarily unavailable for {path} (HTTP {response.status_code}).", response.status_code)
    if not response.ok:
        raise ProviderError("request_error", f"Ball Don't Lie rejected {path} (HTTP {response.status_code}).", response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError("invalid_json", f"Ball Don't Lie returned invalid JSON for {path}.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), (list, dict)):
        raise ProviderError("invalid_schema", f"Ball Don't Lie returned an unexpected response format for {path}.")
    return payload


def pages(path: str, max_pages: int = 100, **params: Any) -> list[dict]:
    """Read every cursor page, stop on missing/repeated cursor, de-duplicate IDs."""
    rows: list[dict] = []
    cursor = None
    seen_cursors = set()
    seen_ids = set()
    for _ in range(max_pages):
        query = {**params, "per_page": 100}
        if cursor is not None:
            query["cursor"] = cursor
        payload = get(path, **query)
        page_rows = payload.get("data", [])
        if not isinstance(page_rows, list):
            raise ProviderError("invalid_schema", f"Ball Don't Lie returned non-list data for {path}.")
        for row in page_rows:
            if not isinstance(row, dict):
                continue
            row_id = row.get("id")
            if row_id is None or row_id not in seen_ids:
                rows.append(row)
                if row_id is not None:
                    seen_ids.add(row_id)
        next_cursor = (payload.get("meta") or {}).get("next_cursor")
        if next_cursor is None:
            break
        if next_cursor in seen_cursors:
            raise ProviderError("pagination_cycle", f"Ball Don't Lie repeated a pagination cursor for {path}; results may be incomplete.")
        seen_cursors.add(next_cursor)
        cursor = next_cursor
    else:
        if cursor is not None:
            raise ProviderError("pagination_limit", f"Ball Don't Lie exceeded the {max_pages}-page safety limit for {path}; results may be incomplete.")
    return rows


@st.cache_data(ttl=86400, show_spinner=False)
def teams() -> list[dict]:
    return pages("teams")


@st.cache_data(ttl=3600, show_spinner=False)
def roster(team_ids: tuple[int, ...]) -> list[dict]:
    """Prefer active players; fall back to all team-assigned player records.

    /players/active requires ALL-STAR or higher according to current BDL docs.
    /players is documented as available on Free and supports team_ids[].
    """
    team_ids = tuple(int(t) for t in team_ids)
    try:
        rows = pages("players/active", **{"team_ids[]": list(team_ids)})
    except ProviderError as exc:
        if exc.status_code != 401:
            raise
        # This endpoint is documented as free and returns all player records.
        # A failed fallback will propagate the safe error rather than hiding it.
        rows = pages("players", **{"team_ids[]": list(team_ids)})
    filtered = [p for p in rows if ((p.get("team") or {}).get("id") in team_ids)]
    # Defensive deduplication by provider player ID.
    by_id = {p.get("id"): p for p in filtered if p.get("id") is not None}
    return list(by_id.values())


@st.cache_data(ttl=3600, show_spinner=False)
def logs(ids: tuple[int, ...], season: int) -> dict:
    result = {i: [] for i in ids}
    for start in range(0, len(ids), 10):
        for row in pages("stats", **{"player_ids[]": list(ids[start:start + 10]), "seasons[]": season}):
            pid = (row.get("player") or {}).get("id")
            if pid in result:
                result[pid].append(row)
    for values in result.values():
        values.sort(key=lambda g: g.get("game", {}).get("date", ""), reverse=True)
    return result


@st.cache_data(ttl=3600, show_spinner=False)
def defensive_logs(team_ids: tuple[int, ...], season: int, limit: int = 15):
    """Selected-game opponents' position sample, NOT an NBA-wide league average."""
    from collections import defaultdict
    from engine import position
    result = {t: defaultdict(list) for t in team_ids}
    league = defaultdict(list)
    for tid in team_ids:
        games = pages("games", **{"team_ids[]": tid, "seasons[]": season})
        finished = [g for g in games if str(g.get("status", "")).lower() in ("final", "final/ot")]
        finished.sort(key=lambda g: g.get("date", ""), reverse=True)
        for game in finished[:limit]:
            rows = pages("stats", **{"game_ids[]": game["id"]})
            for row in rows:
                if (row.get("team") or {}).get("id") == tid or not row.get("min"):
                    continue
                pos = position(row.get("player", {}))
                result[tid][pos].append(row)
                league[pos].append(row)
    return dict(result), dict(league)
