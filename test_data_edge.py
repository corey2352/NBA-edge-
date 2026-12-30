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


def test_injury_report_marks_players_and_manual_choice_wins():
    import model
    report = d.parse_injuries({"injuries": [{"displayName": "Los Angeles Clippers", "injuries": [
        {"athlete": {"displayName": "Sam Test Jr."}, "status": "Out"},
        {"athlete": {"displayName": "Al Day"}, "status": "Day-To-Day"}]}]})
    team = {"id": 1, "full_name": "LA Clippers"}
    players = [{"id": i, "first_name": f, "last_name": l, "team": team}
               for i, f, l in ((1, "Sam", "Test"), (2, "Al", "Day"))]
    statuses, _ = model.apply_injuries(players, {}, report, {})
    assert statuses == {1: "out", 2: "questionable"}
    assert model.apply_injuries(players, {}, report, {1: "active"})[0][1] == "active"
    with pytest.raises(d.ProviderError):
        d.parse_injuries({"wrong": []})


def test_healthy_roster_keeps_usual_minutes():
    from engine import rotation_minutes
    raw = {i: 30.0 for i in range(6)}
    assert rotation_minutes(raw, 0, {}) == raw
    deep = rotation_minutes({**{i: 32.0 for i in range(7)}, 7: 10.0, 8: 8.0}, 0, {})
    assert abs(sum(deep.values()) - 240) < 1e-6 and 32 - deep[0] < 8 - deep[8]
    assert rotation_minutes(raw, 30, {})[0] == 35


def test_book_line_is_one_a_book_offers_and_names_match():
    from core import name_key, parse_props
    books = [{"markets": [{"key": "player_points", "outcomes": [{"name": "Over", "description": "P", "point": x}]}]}
             for x in (20.5, 21.5, 21.5)]
    assert parse_props({"bookmakers": books}, "player_points") == {"P": 21.5}
    assert name_key("P.J. O'Neil-Smith III") == name_key("PJ ONeil Smith")


def test_starters_parsed_and_projected():
    import data_edge, model
    payload = {"boxscore": {"players": [{"team": {"abbreviation": "GS"}, "statistics": [{"athletes": [
        {"starter": True, "athlete": {"id": "1"}}, {"starter": False, "athlete": {"id": "2"}}]}]}]}}
    assert list(data_edge.parse_starters(payload).values()) == [[1]]
    assert data_edge.parse_starters({}) == {}
    rows = [{"player": {"id": i}, "minutes": 0 if i == 1 else 40 - i} for i in range(1, 9)]
    assert model.projected_starters(rows, [1, 7]) == [7, 2, 3, 4, 5]


def test_zone_is_green_only_when_good_for_the_line():
    from player import zone_color, GOOD, FAIR, BAD, NONE
    assert zone_color(25, True, 2) == GOOD
    assert zone_color(25, False, 2) == FAIR
    assert zone_color(5, True, 2) == BAD
    assert zone_color(13, True, 2) == FAIR
    assert zone_color(None, True, 2) == NONE and zone_color(25, True, 0) == NONE


def test_scoring_types_from_play_descriptions():
    import shots
    play = lambda kind, text="": {"type": {"text": kind}, "text": text}
    assert shots.how(play("Jump Shot", "A makes jumper (B assists)"), 3) == "Catch and shoot"
    assert shots.how(play("Jump Shot"), 2) == "Self-made jumpers"
    assert shots.how(play("Pullup Jump Shot", "(B assists)"), 2) == "Self-made jumpers"
    assert shots.how(play("Putback Dunk Shot"), 2) == "Putbacks"
    assert shots.how(play("Cutting Layup Shot"), 2) == "Cuts and lobs"
    assert shots.how(play("Driving Layup Shot"), 2) == "Drives"
    assert shots.how({}, 1) == "Free throws"
    payload = {"header": {"competitions": [{"competitors": [{"team": {"id": "1", "abbreviation": "LAL"}}]}]},
               "plays": [{"shootingPlay": True, "pointsAttempted": 1, "scoringPlay": True, "team": {"id": "1"},
                          "coordinate": {"x": -214748340, "y": -214748365}, "participants": [{"athlete": {"id": "7"}}]}]}
    assert shots.parse(payload)[0][2:] == ("FT", True, 1, "Free throws")


def test_full_roster_does_not_crush_minutes():
    import engine
    usual = [35, 34, 32, 30, 29, 24, 22, 19, 17, 15, 13, 12, 10, 9, 8, 7, 6]
    out = engine.rotation_minutes(dict(enumerate(usual)), 0, {})
    assert all(usual[i] - out[i] < 1.5 for i in out)
    assert sum(sorted(out.values(), reverse=True)[:engine.ROTATION]) <= 240.001
    assert engine.position({"position": "G"}) == "G" and engine.position({"position": "F"}) == "F"


def test_pace_from_box_score_and_starter_call():
    import data_edge, model
    team = {"statistics": [{"name": "fieldGoalsMade-fieldGoalsAttempted", "displayValue": "40-90"},
                           {"name": "freeThrowsMade-freeThrowsAttempted", "displayValue": "20-25"},
                           {"name": "offensiveRebounds", "displayValue": "10"}, {"name": "turnovers", "displayValue": "12"}]}
    assert data_edge.parse_pace({"boxscore": {"teams": [team, team]}}) == 103.0
    assert data_edge.parse_pace({}) is None
    assert model.pace_factor(96, 104) > 1 > model.pace_factor(104, 96)
    assert model.pace_factor(None, 100) == 1
    assert model.starter_call(103, 1) == "good" and model.starter_call(96, -1) == "bad"
    assert model.starter_call(99.5, 1) == "mixed" and model.starter_call(None, 9) == "mixed"


def test_injuries_move_the_expected_margin():
    import model
    assert model.injury_loss([("out", 28)]) == 7 and model.injury_loss([("questionable", 28)]) == 3.5
    assert model.injury_loss([("long-term out", 28)]) == 0 and model.injury_loss([("out", 40)] * 3) == 10
    assert model.expected_margin(-4.5, 0, 0) == 4.5
    assert model.expected_margin(-4.5, 7, 0) == 1.0
    assert model.expected_margin(-4.5, 0, 7) == 8.0
    assert model.expected_margin(None, 0, 0) is None
