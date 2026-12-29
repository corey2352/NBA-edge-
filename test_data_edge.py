import ast
import pathlib

import pytest
import requests

import data_edge as d
from core import normalize_nba_game, parse_games


class Reply:
    def __init__(self, payload, status=200):
        self.payload, self.status_code, self.ok = payload, status, status < 400

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def event(**extra):
    return {"id": "e1", "commence_time": "2026-12-30T01:00:00Z", "home_team": "Los Angeles Clippers",
            "away_team": "Chicago Bulls", "bookmakers": [{"markets": [
                {"key": "spreads", "outcomes": [{"name": "Los Angeles Clippers", "point": -4}]},
                {"key": "totals", "outcomes": [{"name": "Over", "point": 230}]}]}], **extra}


@pytest.fixture
def serve(monkeypatch):
    d.clear_provider_cache()
    calls = []

    def use(result):
        def fake(url, **kwargs):
            calls.append(url)
            assert "nba.com" not in url
            if isinstance(result, Exception):
                raise result
            return result
        monkeypatch.setattr(requests, "get", fake)
        return calls
    return use


def test_schedule_normalizes_teams_date_and_odds(serve):
    calls = serve(Reply([event(), event(), {"id": "bad"}]))
    rows = d.games_for_date("2026-12-29", "k")
    assert len(rows) == 1 and calls[0].endswith("/sports/basketball_nba/odds")
    game = normalize_nba_game(rows[0])
    assert (game["id"], game["home_team"], game["away_team"]) == ("e1", "LA Clippers", "Chicago Bulls")
    parsed = parse_games([game], __import__("datetime").date(2026, 12, 29))[0]
    assert (parsed["spread"], parsed["total"]) == (-4, 230)


def test_empty_slate_is_not_an_error(serve):
    serve(Reply([]))
    assert d.games_for_date("2026-12-29", "k") == []


@pytest.mark.parametrize("result,category", [
    (Reply({}, 401), "unauthorized"), (Reply({}, 429), "rate_limited"), (Reply({}, 500), "request_error"),
    (Reply(ValueError()), "invalid_json"), (Reply({}), "invalid_schema"), (Reply([{}]), "invalid_schema"),
    (requests.Timeout("apiKey=SECRET"), "timeout"), (requests.ConnectionError("apiKey=SECRET"), "network")])
def test_failures_are_reported_without_the_key(serve, result, category):
    serve(result)
    with pytest.raises(d.ProviderError) as error:
        d.games_for_date("2026-12-29", "SECRET")
    assert error.value.category == category and "SECRET" not in str(error.value)


def test_missing_key(monkeypatch):
    monkeypatch.setattr(d, "get_odds_key", lambda: "")
    with pytest.raises(d.ProviderError, match="ODDS_API_KEY"):
        d.games_for_date("2026-12-29")


def test_environment_key_fallback(monkeypatch):
    monkeypatch.setattr(d.st, "secrets", {})
    monkeypatch.setenv("ODDS_API_KEY", "env")
    assert d.get_odds_key() == "env"


def test_espn_roster_and_logs(serve):
    serve(Reply({"athletes": [{"id": "7", "firstName": "A", "lastName": "B"}]}))
    assert d.roster((1610612744,), 2026)[0]["id"] == 7
    serve(Reply({"labels": ["MIN", "FG", "REB", "AST", "PTS"],
                 "events": {"1": {"atVs": "@", "gameDate": "2026-12-01T00:00Z",
                                  "team": {"abbreviation": "GS"}, "opponent": {"abbreviation": "NY"}}},
                 "seasonTypes": [{"displayName": "2026-27 Regular Season", "categories": [
                     {"events": [{"eventId": "1", "stats": ["30", "5-10", "4", "3", "12"]}]}]}]}))
    row = d.logs((7,), 2026)[7][0]
    assert (row["pts"], row["fga"], row["game"]["home_team_id"]) == (12, 10, 1610612752)


def test_espn_failure_names_espn(serve):
    serve(requests.ConnectionError())
    with pytest.raises(d.ProviderError, match="ESPN"):
        d.logs((7,), 2026)


def test_games_for_date_calls_match_signature():
    calls = []
    for path in pathlib.Path(__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) == "games_for_date":
                calls.append(len(node.args) + len(node.keywords))
    assert calls and all(1 <= n <= 2 for n in calls)


def test_app_starts():
    from streamlit.testing.v1 import AppTest
    app = AppTest.from_file("app.py", default_timeout=30)
    app.secrets["APP_PASSWORD"] = "pw"
    app.run()
    assert not app.exception
