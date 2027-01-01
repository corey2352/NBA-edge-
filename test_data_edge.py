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


def test_zone_color_follows_the_defense_rank():
    from player import zone_color, GOOD, FAIR, BAD, NONE
    assert zone_color(25, 2) == GOOD and zone_color(21, 2) == GOOD
    assert zone_color(11, 2) == FAIR and zone_color(20, 2) == FAIR
    assert zone_color(10, 2) == BAD
    assert zone_color(None, 2) == NONE and zone_color(25, 0) == NONE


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


def test_league_defense_from_box_scores(monkeypatch):
    import data_edge, shots
    def block(code, pos, pts):
        return {"team": {"abbreviation": code}, "statistics": [{"labels": ["MIN", "PTS", "REB", "AST"],
                "athletes": [{"athlete": {"position": {"abbreviation": pos}}, "stats": ["30", pts, "4", "5"]}]}]}
    def fake(provider, url, params=None):
        if url.endswith("scoreboard"):
            return {"events": [{"id": "1", "season": {"type": 2}, "status": {"type": {"completed": True}}, "competitions": [
                {"competitors": [{"team": {"abbreviation": "LAL"}}, {"team": {"abbreviation": "DEN"}}]}]}]}
        return {"header": {"competitions": [{"competitors": [{"team": {"id": "1", "abbreviation": "LAL"}}]}]},
                "plays": [{"shootingPlay": True, "pointsAttempted": 2, "scoringPlay": True, "team": {"id": "1"},
                           "coordinate": {"x": 25, "y": 1}, "participants": [{"athlete": {"id": "7"}}]}],
                "boxscore": {"players": [block("LAL", "G", "20"), block("DEN", "G", "30")]}}
    monkeypatch.setattr(data_edge, "_fetch", fake)
    shots.league.clear(); shots._summary.clear()
    table = shots.league("2026-12-29")
    lal, den = data_edge.ID_BY_ABBR["LAL"], data_edge.ID_BY_ABBR["DEN"]
    assert table["positions"]["G"][lal]["PTS"] == (30.0, 2) and table["positions"]["G"][den]["PTS"] == (20.0, 1)
    assert table["zones"][den]["At rim"] == (2.0, 2) and table["zones"][lal]["At rim"] == (0.0, 1)
    shots.league.clear(); shots._summary.clear()


def test_foul_risk_only_trims_foul_prone_players_in_bad_matchups():
    import model
    games = lambda pf: [{"min": "30", "pf": pf} for _ in range(10)]
    prone, clean = model.foul_profile(games(5), 24, 20), model.foul_profile(games(1), 24, 20)
    assert prone["level"] == "High" and prone["factor"] == .95 and prone["trouble"] == 100
    assert clean["level"] == "Low" and clean["factor"] == 1
    assert model.foul_profile(games(5), 16, 20)["factor"] > 1
    assert model.foul_profile(games(5), None, None)["factor"] == 1
    assert model.foul_profile(games(5)[:3], 24, 20) is None


def test_started_games_are_detected():
    from datetime import datetime, timezone
    from core import game_started
    now = datetime(2026, 12, 30, 1, 59, tzinfo=timezone.utc)
    assert game_started({"commence_time": "2026-12-30T00:00:00Z"}, now)
    assert not game_started({"commence_time": "2026-12-30T03:00:00Z"}, now)
    assert not game_started({}, now)


def test_hot_streak_and_short_games_do_not_run_away():
    import engine, model
    def game(pts, mins="34", fga=16): return {"min": mins, "pts": pts, "reb": 4, "ast": 3, "fga": fga, "fta": 4}
    hot = [game(30)] * 5 + [game(18)] * 25
    base = engine.baseline(hot)
    points = base["rates"]["PTS"] * base["minutes"]
    assert 19 < points < 24
    assert engine.baseline([game(4, "6", 3)] + [game(20)] * 12)["minutes"] == 34
    avg = dict.fromkeys(("At rim", "Paint"), 10.0)
    soft = {"At rim": (14, 30), "Paint": (10, 15)}
    assert 1 < model.zone_factor({"At rim": 40, "Paint": 0}, soft, avg) <= 1.05
    assert model.zone_factor({"At rim": 4, "Paint": 0}, soft, avg) == 1


def test_returning_player_is_limited_and_teammates_come_down():
    import model
    def game(n, pts=20, mins="32"):
        return {"min": mins, "pts": pts, "reb": 5, "ast": 4, "fga": 15, "fta": 4, "tov": 2,
                "team": {"id": 1}, "game": {"id": n, "date": f"2026-12-{n:02d}"}}
    players = [{"id": i, "first_name": "P", "last_name": str(i), "team": {"id": 1, "full_name": "T"}} for i in (1, 2)]
    logs = {1: [game(n) for n in range(10, 0, -1)],
            2: [game(n, 26 if n > 10 else 16) for n in range(16, 0, -1)]}
    statuses, notes = model.apply_injuries(players, logs, {"other": {}}, {})
    assert statuses[1] == "returning" and "6" in notes[1]
    assert model.apply_injuries(players, logs, {}, {})[0][1] == "not playing"
    back = model.returners(players, logs, statuses)
    assert back == {1: 6} and model.return_minutes(logs, 1, 6) == 27.2
    block = {k: v for k, v in zip(("PTS", "REB", "AST"), (24.0, 5.0, 4.0))}
    row = {"player": players[1], "minutes": 34.0, "stats": dict(block), "scenarios": {"normal": dict(block)}}
    model.teammate_back([row], logs, [1, 2], back)
    assert row["stats"]["PTS"] < 24 and row["back_effect"]["PTS"] < 0


def test_tuning_follows_what_past_games_show():
    import engine, model
    def game(pts):
        return {"min": "30", "pts": pts, "reb": 5, "ast": 4, "fga": 15, "fta": 4}
    new_role = {p: [game(20)] * 20 + [game(10)] * 20 for p in range(8)}  # newest first
    blend = model.tune(new_role)
    assert blend["PTS"] < 0 and blend["REB"] == 0
    assert model.tune({1: new_role[1][:8]})["PTS"] == 0
    hot = [game(30)] * 5 + [game(10)] * 25
    pts = lambda b: b["rates"]["PTS"] * b["minutes"]
    assert pts(engine.baseline(hot, {"PTS": .75})) < pts(engine.baseline(hot))


def test_heavily_favored_games_trim_starters_and_block_overs():
    import model, player
    def row(starter, mins):
        block = {"PTS": 20.0, "REB": 5.0}
        return {"starter": starter, "minutes": mins, "stats": dict(block), "scenarios": {"normal": dict(block)}}
    rows = [row(True, 34.0), row(False, 20.0)]
    model.apply_blowout_risk(rows, -6)
    assert rows[0]["minutes"] == 34 and not rows[0]["blowout"]
    model.apply_blowout_risk(rows, 13)
    assert rows[0]["blowout"] and rows[0]["minutes"] < 32 and rows[0]["stats"]["PTS"] < 20
    assert rows[0]["scenarios"]["normal"] == rows[0]["stats"] and rows[1]["stats"]["PTS"] > 20
    assert player.verdict(25, 20, 28, 28, True)[0] == "red"


def test_live_scores_are_read_from_the_scoreboard():
    import data_edge
    def side(where, name, score):
        return {"homeAway": where, "score": score, "team": {"displayName": name}}
    def event(state, detail):
        return {"competitions": [{"status": {"type": {"state": state, "shortDetail": detail}},
                                  "competitors": [side("home", "Charlotte Hornets", "97"), side("away", "Orlando Magic", "77")]}]}
    found = data_edge.parse_scores({"events": [event("in", "1:06 - 4th")]})
    assert found[("Orlando Magic", "Charlotte Hornets")] == {"state": "in", "clock": "1:06 - 4th", "away": "77", "home": "97"}
    assert data_edge.parse_scores({"events": [event("pre", "7:00 PM")]}) == {}


def test_grading_a_past_game_only_uses_earlier_games():
    import data_edge, model
    side = lambda where, name, code: {"homeAway": where, "score": "90", "team": {"displayName": name, "abbreviation": code}}
    board = {"events": [{"id": 7, "competitions": [{"status": {"type": {"completed": True, "state": "post"}},
             "competitors": [side("home", "Charlotte Hornets", "CHA"), side("away", "Orlando Magic", "ORL")]}]}]}
    assert data_edge.parse_finals(board)[0]["away_team"] == "Orlando Magic"
    def game(n):
        return {"min": "30", "pts": 10, "team": {"id": 1}, "game": {"id": str(n), "date": f"2026-12-{n:02d}"}}
    players = [{"id": i, "team": {"id": 1}} for i in (1, 2, 3)]
    logs = {1: [game(n) for n in (9, 7, 6, 5)], 2: [game(n) for n in (6, 5)], 3: [game(n) for n in (7, 3)]}
    history, actual, statuses = model.before_game(logs, players, "7")
    assert set(actual) == {1, 3} and [g["game"]["id"] for g in history[1]] == ["6", "5"]
    assert statuses == {2: "out", 3: "returning"}


def test_long_absences_are_not_counted_twice_and_boosts_are_capped():
    import engine, model
    def game(n, pts=25):
        return {"min": "34", "pts": pts, "reb": 6, "ast": 4, "fga": 18, "fta": 6,
                "team": {"id": 1}, "game": {"id": str(n), "date": f"2026-12-{n:02d}"}}
    players = [{"id": i, "position": "F", "team": {"id": 1}} for i in (1, 2)]
    logs = {1: [game(n) for n in range(20, 0, -1)], 2: [game(n, 20) for n in range(5, 0, -1)]}
    rows = engine.project_team(players, logs, {2: "out"})
    assert abs(rows[0]["minutes"] - 34) < .01 and abs(rows[0]["stats"]["PTS"] - 25) < .5
    block = {"PTS": 30.0, "REB": 6.0, "AST": 4.0}
    row = {"player": players[0], "stats": dict(block), "scenarios": {"normal": dict(block)}}
    model.limit_matchup([row], {1: {"PTS": 25.0, "REB": 6.0, "AST": 4.0}})
    assert abs(row["stats"]["PTS"] - 26.5) < .01
    chance, low, high = model.over_chance([20, 30] * 10, 25, 24.5)
    assert .4 < chance < .6 and low == 20 and high == 30
    assert model.over_chance([20] * 3, 20, 19.5) is None


def test_short_games_are_explained_from_the_box_score():
    import model
    past = [{"min": "36", "fga": 18, "fgm": 9, "fta": 6}] * 10
    kinds = lambda line, margin: [k for k, _ in model.under_reasons(line, past, 36, margin)]
    assert kinds({"min": "26", "fga": 13, "fgm": 3, "fta": 5, "pf": 2}, 25) == ["Blowout", "Cold shooting"]
    assert kinds({"min": "24", "fga": 12, "fgm": 6, "fta": 5, "pf": 5}, 3)[0] == "Foul trouble"
    assert kinds({"min": "36", "fga": 18, "fgm": 9, "fta": 6, "pf": 1}, 3) == ["Normal swing"]


def test_cold_night_history():
    import model
    def game(n, fgm):
        return {"min": "33", "pts": 2 * fgm, "fga": 16, "fgm": fgm, "game": {"date": f"2026-12-{n:02d}"}}
    games = [game(n, 4 if n % 4 == 0 else 9) for n in range(20, 0, -1)]
    found = model.cold_nights(games)
    assert found["all"] == (5, 20) and found["points"] == 8 and found["back_to_back"] == (5, 19)
    assert model.cold_nights(games[:6]) is None


def test_shots_with_and_without_a_teammate():
    import model
    def game(n, fga, fgm):
        return {"min": "30", "pts": 2 * fgm, "fga": fga, "fgm": fgm, "game": {"id": str(n)}}
    mine = [game(1, 20, 10), game(2, 20, 8), game(3, 14, 7), game(4, 14, 7)]
    with_him, without = model.shots_without(mine, [game(3, 1, 0), game(4, 1, 0)])
    assert with_him["fga"] == 14 and without["fga"] == 20 and without["fgm"] == 9 and without["pct"] == 45
    assert model.shot_line([]) is None


def test_depth_chart_gives_exact_positions():
    import data_edge
    ref = "http://x/seasons/2027/athletes/8?lang=en"
    payload = {"depthchart": [{"positions": {
        "pg": {"athletes": [{"id": "5"}, {"id": "7"}]},
        "sg": {"athletes": [{"id": "7"}, {"rank": 2, "athlete": {"$ref": ref}}]}}}]}
    assert data_edge.parse_depth(payload) == {5: {"PG": 1}, 7: {"PG": 2, "SG": 1}, 8: {"SG": 2}}
    assert data_edge.parse_depth({}) == {}


def test_quarter_stats_come_from_plays_and_must_match_the_box_score():
    import shots
    def play(q, points=None, made=True, who=(1,), kind="Jump Shot", text="makes"):
        return {"period": {"number": q}, "type": {"text": kind}, "text": text, "shootingPlay": points is not None,
                "pointsAttempted": points, "scoringPlay": made, "participants": [{"athlete": {"id": str(i)}} for i in who]}
    found = shots.parse_periods({"plays": [play(1, 3), play(4, 1), play(2, 2, who=(2, 1), text="makes (A assists)"),
                                           play(3, kind="Defensive Rebound", made=False)]})
    assert found[1] == {1: {"PTS": 3, "FGA": 1, "FGM": 1, "3PA": 1, "3PM": 1}, 4: {"PTS": 1, "FTA": 1}, 2: {"AST": 1}, 3: {"REB": 1}}


def test_every_part_of_game_stat_can_be_counted():
    import player, shots
    from core import STATS
    for stat in player.PART_STATS:
        keys = [player.FIELDS[stat]] if stat in player.FIELDS else STATS[stat]
        assert all(k in shots.PLAY_KEYS for k in keys), stat

def test_quarter_filter_keeps_only_games_that_match_the_box_score(monkeypatch):
    import shots
    monkeypatch.setattr(shots, "_periods", lambda event: {7: {1: {"PTS": 6}, 3: {"PTS": 4}}})
    logs = [{"pts": 10, "game": {"id": "a"}}, {"pts": 12, "game": {"id": "b"}}]
    assert shots.period_values(7, logs, "1H", ["pts"]) == {"a": 6}
    assert shots.period_values(7, logs, "2H", ["pts"]) == {"a": 4}


def test_yellow_defense_leaves_projection_alone_green_raises_red_lowers():
    import model
    ranks = {"F": {t: {"PTS": (allowed, rank)} for t, allowed, rank in ((1, 30.0, 3), (2, 44.0, 18), (3, 50.0, 27), (4, 36.0, 9))}}
    assert model.defense_factor(ranks, "F", 2, "PTS") == 1
    assert model.defense_factor(ranks, "F", 3, "PTS") > 1
    assert model.defense_factor(ranks, "F", 1, "PTS") < 1
    zones = {"At rim": (30.0, 25), "Paint": (10.0, 15)}
    league = {"At rim": 25.0, "Paint": 20.0}
    assert model.zone_factor({"Paint": 50}, zones, league) == 1
    assert model.zone_factor({"At rim": 50}, zones, league) > 1


def test_over_chance_rises_every_time_the_line_is_lowered():
    import model
    history = [12, 18, 25, 9, 21, 17, 30, 14, 19, 22]
    chances = [model.over_chance(history, 19, line)[0] for line in (24.5, 23.5, 22.5, 21.5, 20.5, 19.5, 18.5, 17.5)]
    assert all(b > a for a, b in zip(chances, chances[1:])), chances

def test_pick_record_grades_learns_slowly_and_survives_bad_files(tmp_path):
    import picks
    assert picks.side(.7) == "Over" and picks.side(.3) == "Under" and picks.side(.5) == "No pick"
    assert picks.side(.7, blowout=True) == "No pick"
    assert picks.result("Over", 19.5, 22) == "Hit" and picks.result("Under", 19.5, 22) == "Miss"
    assert picks.result("Over", 20, 20) == "Push"
    row = {"date": "d", "game": "g", "away": "a", "home": "h", "pid": 1, "name": "n", "stat": "PTS", "line": 19.5,
           "projection": 20.0, "raw": 20.0, "chance": .6, "pick": "Over", "actual": 16, "minutes": 30, "result": "Miss"}
    assert picks.correction([row] * 29, "PTS") == 0
    assert -.05 <= picks.correction([row] * 40, "PTS") < 0
    assert picks.correction([row] * 1000, "PTS") == -.05
    assert picks.correction([{**row, "minutes": 5}] * 100, "PTS") == 0
    path = tmp_path / "picks.json"
    picks.save({"k": row, "bad": {"line": "x"}}, path)
    assert picks.load(path) == {"k": row}
    path.write_text("not json")
    assert picks.load(path) == {}
    assert picks.merge({"k": row}, {"k": {**row, "line": 1.0}})["k"]["line"] == 19.5  # graded stays


def test_best_picks_need_research_behind_them():
    import picks
    hot = [24, 25, 22, 26, 18, 23, 27, 21, 25, 17, 22, 24]
    good = lambda **k: picks.research(**{"line": 19.5, "projection": 22.0, "chance": .68, "history": hot, "minutes": 32,
                                         "status": "active", "tiers": [1], "blowout_starter": False, **k})
    score, why = good()
    assert .6 < score < .9 and "Last 10: 8/10" in why
    assert good(history=hot[:9]) is None
    assert good(minutes=15) is None
    assert good(status="questionable") is None
    assert good(tiers=[-1]) is None and good(tiers=[]) is None and good(tiers=[0])
    assert good(history=[18]*6 + [24]*9) is None  # under half of the last ten
    assert good(tiers=[1], full_strength=[10] * 6) is None
    assert good(blowout_starter=True) is None
    assert good(chance=.55) is None
    assert good(projection=30.0) is None
    assert good(history=[10] * 12) is None
    row = {"date": "d", "away": "a", "pick": "Over", "score": .7}
    records = {str(i): {**row, "pid": i // 2, "score": .9 - i / 100} for i in range(10)}
    picks.mark_best(records, "d", "a")
    assert [k for k, r in records.items() if r["best"]] == ["0", "2", "4"]


def test_pra_is_ranked_on_its_own_total_not_dragged_down_by_one_part():
    import shots
    def game(team, pts, reb, ast):
        return ([], [("F", 99, {"PTS": pts, "REB": reb, "AST": ast})])
    recent = {1: ["a"], 2: ["b"], 3: ["c"]}
    data = {"a": game(1, 30, 3, 5), "b": game(2, 20, 9, 5), "c": game(3, 10, 6, 5)}
    ranks = shots.position_ranks(recent, data)["F"][1]
    assert ranks["REB"][1] == 1 and ranks["PTS"][1] == 3
    assert ranks["PRA"] == (38, 3)


def test_combo_lines_follow_their_own_defense_rank():
    import model
    stats = {"PTS": 10.0, "REB": 8.0, "AST": 4.0}
    factors = {"PTS": 1.0, "REB": .95, "AST": 1.0}
    def fix(rank):
        return model.line_fix({"F": {5: {"PRA": (30.0, rank)}}}, "SF", 5, stats, factors)["PRA"]
    ratio = (10 + 8 * .95 + 4) / 22
    assert abs(fix(18) * ratio - 1) < 1e-9  # yellow: PRA unchanged
    assert fix(4) == 1  # red: keeps the cut
    assert abs(fix(25) * ratio - 1) < 1e-9  # green never lowers


def test_defense_splits_by_exact_position_only_when_nearly_everyone_has_one():
    import model, shots
    def line(who, pts):
        return ("F", 99, {"PTS": pts, "REB": 1, "AST": 1, "id": who, "spot": None})
    recent, data = {1: ["a"]}, {"a": ([], [line(7, 20), line(8, 10)])}
    ranks = shots.position_ranks(recent, data, spots={7: {"SF": 1}, 8: {"PF": 1}})
    assert ranks["SF"][1]["PTS"][0] == 20 and ranks["PF"][1]["PTS"][0] == 10 and ranks["F"][1]["PTS"][0] == 15
    assert "SF" not in shots.position_ranks(recent, data, spots={7: {"SF": 1}})
    assert model.position_key(ranks, "SF") == "SF" and model.position_key({}, "SF") == "F"


def test_each_side_needs_the_matching_defense_and_no_lean_against():
    import picks
    up = [{"fga": 18, "fgm": 10}] * 5 + [{"fga": 14, "fgm": 6}] * 10
    flat = [{"fga": 15, "fgm": 7}] * 15
    def marks(tier, games):
        return picks.signals([tier], 32, 32, games, True, False)
    assert not picks.veto("Over", marks(1, flat)) and picks.veto("Under", marks(1, flat))
    assert not picks.veto("Under", marks(-1, flat)) and picks.veto("Over", marks(-1, flat))
    assert not picks.veto("Over", marks(0, up)) and picks.veto("Under", marks(0, flat))  # neutral is fine for overs only
    assert not picks.veto("Under", marks(-1, up))  # a tough defense is enough
    met = lambda a, n: picks.signals([0], 30, 30, flat, False, False, (a, n))[-1][1]
    assert met(3, 3) == 1 and met(0, 4) == -1 and met(2, 4) == 0 and met(2, 2) == 0


def test_h2h_is_a_small_nudge_and_needs_three_meetings():
    import model
    def game(opp, pts):
        return {"min": "30", "pts": pts, "reb": 5, "ast": 5, "team": {"id": 1},
                "game": {"home_team_id": 1, "visitor_team_id": opp}}
    def row():
        stats = {"PTS": 20.0, "REB": 5.0, "AST": 5.0}
        return {"player": {"id": 7}, "stats": dict(stats), "scenarios": {"normal": dict(stats)}}
    logs = {7: [game(3, 20)] * 20 + [game(2, 40)] * 2}
    assert model.apply_h2h([row()], logs, {}, 2)[0]["stats"]["PTS"] == 20
    out = model.apply_h2h([row()], logs, {7: [game(2, 40)] * 4}, 2)[0]
    assert abs(out["stats"]["PTS"] - 20.6) < 1e-9 and out["stats"]["REB"] == 5


def test_recent_games_do_not_drive_the_projection():
    from engine import baseline
    def game(i, pts):
        return {"min": "30", "pts": pts, "reb": 5, "ast": 5, "fga": 15, "fgm": 7, "fta": 0, "game": {"date": f"d{i}"}}
    hot = [game(i, 30) for i in range(5)] + [game(i, 15) for i in range(5, 40)]
    assert baseline(hot)["rates"]["PTS"] * 30 < 22  # season average is 16.9, last five is 30


def test_record_saves_to_github_and_comes_back_after_a_restart(tmp_path, monkeypatch):
    import base64, gzip, json
    import picks
    files, branches, calls = {}, {"main": "abc"}, []

    class Reply:
        def __init__(self, code, body=None, content=b""):
            self.status_code, self.ok, self._body, self.content = code, code < 400, body, content
        def json(self):
            return self._body

    def fake(method, url, headers=None, params=None, json=None, timeout=None):
        calls.append((method, url))
        assert headers["Authorization"] == "Bearer secret-key" and "secret-key" not in url
        path = url.split("/repos/me/app", 1)[1]
        if path == "":
            return Reply(200, {"default_branch": "main"})
        if path.startswith("/git/ref/heads/"):
            name = path.rsplit("/", 1)[1]
            return Reply(200, {"object": {"sha": branches[name]}}) if name in branches else Reply(404)
        if path == "/git/refs":
            branches["picks-data"] = json["sha"]
            return Reply(201, {})
        name = path[len("/contents/"):]
        if method == "PUT":
            assert json["branch"] == "picks-data" and (name not in files or json.get("sha") == "s")
            files[name] = base64.b64decode(json["content"])
            return Reply(200, {})
        if name == "record":
            found = [{"name": n.split("/")[1], "sha": "s"} for n in files if n.startswith("record/")]
            return Reply(200, found) if found else Reply(404)
        if name in files:
            return Reply(200, {"sha": "s"}, files[name])
        return Reply(404)

    monkeypatch.setattr(picks.requests, "request", fake)
    monkeypatch.setattr(picks, "PATH", tmp_path / "picks.json")
    monkeypatch.setattr(picks, "_remote", {"token": "", "repo": "", "synced": False, "tried": 0.0, "error": "", "unsent": set()})
    row = {"date": "2026-12-30", "game": "g", "away": "a", "home": "h", "pid": 1, "name": "n", "stat": "PTS", "line": 19.5,
           "projection": 20.0, "raw": 20.0, "chance": .6, "pick": "Over"}
    picks.configure("secret-key", "me/app")
    assert picks.load() == {}
    picks.save({"k": row})
    assert picks.status() == ("on", "") and "picks-data" in branches
    assert json.loads(gzip.decompress(files["record/2026-12-30.json.gz"])) == {"k": row}
    (tmp_path / "picks.json").unlink()  # a restart erases the server copy
    picks._remote.update(synced=False, tried=0.0)
    assert picks.load() == {"k": row}
    # a copy that is missing rows must not wipe them
    (tmp_path / "picks.json").unlink()
    picks.save({"j": {**row, "pid": 2}})
    assert set(json.loads(gzip.decompress(files["record/2026-12-30.json.gz"]))) == {"k", "j"}
    monkeypatch.setattr(picks.requests, "request", lambda *a, **k: Reply(401))
    picks.save({"m": {**row, "pid": 3}})
    state, reason = picks.status()
    assert state == "error" and "secret-key" not in reason and "rejected" in reason


def test_long_absent_teammate_still_counts_through_the_season_share():
    import model
    def game(i, pts):
        return {"game": {"id": i, "date": f"{100 - i:03d}"}, "min": "30", "pts": pts, "reb": 5, "ast": 5,
                "fga": 10, "fgm": 5, "fg3a": 0, "fg3m": 0, "fta": 0, "ftm": 0, "tov": 0, "team": {"id": 1}}
    # newest first: the last 12 games without him (25 points), 12 earlier games with him (15 points)
    logs = {1: [game(i, 25 if i < 12 else 15) for i in range(24)], 2: [game(i, 20) for i in range(12, 24)]}
    stats = {"PTS": 21.0, "REB": 5.0, "AST": 5.0}
    row = {"player": {"id": 1}, "minutes": 30, "stats": dict(stats), "scenarios": {"normal": dict(stats)},
           "adjustments": {s: {"injury_proxy": 0.0} for s in stats}}
    model.teammate_out([row], logs, [1, 2], [2])
    assert row["stats"]["PTS"] > 22  # part of the projection's weight was on games with him


def test_defense_counts_shots_allowed_to_a_position():
    import picks, shots
    box = {"boxscore": {"players": [{"team": {"abbreviation": "BOS"}, "statistics": [{"keys": ["x"], "labels": ["PTS", "REB", "AST", "FG"],
           "athletes": [{"athlete": {"id": "5", "position": {"abbreviation": "G"}}, "stats": ["12", "3", "4", "5-11"]}]}]}]}}
    rows = shots.parse_players(box)
    if rows:
        assert rows[0][2]["FGA"] == 11
    data = {"a": ([], [("F", 99, {"PTS": 1, "REB": 1, "AST": 1, "FGA": 20})])}
    assert shots.position_ranks({1: ["a"]}, data)["F"][1]["FGA"][0] == 20
    marks = picks.signals([0], 30, 30, [{"fga": 10, "fgm": 5}], True, False, allowed=(19.0, 27, 1))
    assert ("Shots allowed", 1, "19.0 per player at his position (#27)") in marks


def test_foul_and_turnover_risk_block_overs_only():
    import picks
    def game(mins, pf, tov):
        return {"min": str(mins), "pf": pf, "tov": tov}
    clean = [game(32, 2, 2)] * 12
    assert [v for _, v, _ in picks.risk_marks(clean)] == [0, 0]
    fouls = [game(24, 5, 2)] * 3 + [game(33, 2, 2)] * 9
    loose = [game(25, 2, 5)] * 3 + [game(33, 2, 2)] * 9
    soft = [("Defense", 1, "Soft")]
    for games, word in ((fouls, "Foul"), (loose, "Turnover")):
        marks = soft + picks.risk_marks(games)
        assert word in picks.veto("Over", marks) and not picks.veto("Under", [("Defense", -1, "Tough")] + marks[1:])
    assert not picks.veto("Over", soft + picks.risk_marks(clean))


def test_no_unders_when_minutes_are_going_up():
    import model, picks
    tough = [("Defense", -1, "Tough")]
    assert not picks.veto("Under", tough)
    assert "blowout" in picks.veto("Under", tough + picks.bench_mark(2.0))
    assert picks.veto("Under", tough + [("Minutes", 1, "24 projected vs 20 usual")]) == ""
    assert picks.bench_mark(0.0) == []
    def row(starter):
        return {"starter": starter, "minutes": 28 if starter else 18, "stats": {"PTS": 10.0}, "scenarios": {}}
    rows = model.apply_blowout_risk([row(True), row(False)], -10.5)
    assert abs(rows[0]["blowout_trim"] - 1.575) < 1e-9 and rows[0]["blowout_boost"] == 0 and rows[1]["blowout_boost"] > 0


def test_missing_opposing_rebounder_blocks_rebound_unders():
    import picks
    players = [{"id": "c", "team": {"id": 2}, "first_name": "Big", "last_name": "Man"}, {"id": "g", "team": {"id": 2}}]
    hist = {"c": [{"min": "30", "reb": 11}] * 5, "g": [{"min": "30", "reb": 3}] * 5}
    assert picks.missing_rebounders(players, hist, {"c": "out", "g": "out"}, 2) == ["Big Man"]
    assert picks.missing_rebounders(players, hist, {}, 2) == []
    marks = [("Defense", -1, "Tough"), ("Rebounder out", 1, "x")]


def test_game_dates_are_us_dates():
    import data_edge
    assert data_edge._us_date("2026-12-30T03:30:00.000+00:00") == "2026-12-29"
    assert data_edge._us_date("2026-12-30") == "2026-12-30" and data_edge._us_date(None) == ""


def test_no_star_under_when_a_top_teammate_is_out_or_the_book_is_far_away():
    import picks
    players = [{"id": i, "team": {"id": 1}, "first_name": n, "last_name": "X"} for i, n in ((1, "Me"), (2, "Star"), (3, "Sub"))]
    hist = {2: [{"min": "34", "pts": 27}] * 10, 3: [{"min": "30", "pts": 8}] * 10}
    assert picks.missing_scorers(players, hist, {2: "out", 3: "out"}, 1, 1) == ["Star X"]
    assert picks.missing_scorers(players, hist, {2: "long-term out"}, 1, 1) == []
    marks = [("Defense", -1, "Tough"), ("Scorer out", 1, "x")]
    cold = [20, 22, 24, 21, 25, 23, 22, 26, 20, 24, 23, 21]
    under = lambda projection: picks.research(33.5, projection, .26, cold, 31, "active", [-1, -1, -1], False)
    assert under(30.0) and under(22.0) is None


def test_a_lean_that_is_not_a_pick_says_why():
    import edge_ui
    def game(i, pts):
        return {"min": "30", "pts": pts}
    r = {"base": {"splits": {"Season": [game(i, 25) for i in range(12)]}}, "stats": {"PTS": 24.0}, "minutes": 30,
         "status": "active", "starter": True, "no_over": True}
    lean = {"r": r, "stat": "PTS", "line": 20.5, "chance": .7, "blocked": ""}
    assert "blowout" in edge_ui._why_not({}, lean, "Over")
    assert edge_ui._why_not({}, {**lean, "blocked": "Tough defense."}, "Over") == "Tough defense."
    assert "58%" in edge_ui._why_not({}, {**lean, "chance": .52}, "Over")


def test_favorites_add_and_remove(tmp_path, monkeypatch):
    import picks
    monkeypatch.setattr(picks, "PATH", tmp_path / "picks.json")
    picks.toggle_favorite("2026-12-31", 7, "A at B", "Some Player")
    assert [f["pid"] for f in picks.favorites("2026-12-31")] == [7] and picks.favorites("2027-01-01") == []
    picks.toggle_favorite("2026-12-31", 7, "A at B", "Some Player")
    assert picks.favorites("2026-12-31") == []


def test_blowout_chance_rises_with_the_spread():
    from core import blowout_chance
    values = [blowout_chance(s) for s in (0, 5, 10.5, 15)]
    assert blowout_chance(None) is None and values == sorted(values)
    assert .10 < values[0] < .16 and .22 < values[2] < .30 and blowout_chance(-10.5) == values[2]



def test_neutral_defense_over_only_needs_nothing_against_it():
    import picks
    neutral = [("Defense", 0, "Neutral"), ("Minutes", 0, "")]
    assert not picks.veto("Over", neutral)
    assert picks.veto("Over", neutral + [("Shots", -1, "")])
    assert picks.veto("Under", neutral)


def test_other_leans_count_in_the_days_results():
    import edge_ui
    rows = [{"best": True, "result": "Hit"}, {"result": "Miss"}, {"result": "Hit"}, {"result": None}]
    assert edge_ui._day_score(rows) == [["⭐ Best picks", "1-0", "100%", "0"], ["Other leans", "1-1", "50%", "1"],
                                        ["All together", "2-1", "67%", "1"]]


def test_starter_over_is_warned_between_9_and_13():
    import edge_ui
    r = {"starter": True, "blowout": True, "no_over": False}
    assert edge_ui._warned(r, "Over") and not edge_ui._warned(r, "Under")
    assert not edge_ui._warned({**r, "no_over": True}, "Over")
    assert not edge_ui._warned({**r, "starter": False}, "Over")


def test_no_under_star_when_a_key_teammate_sits():
    import picks
    team = {"id": 1}
    me = {"id": 1, "team": team}
    fox = {"id": 2, "team": team, "first_name": "Key", "last_name": "Guard"}
    hist = {2: [{"min": "30", "pts": 13, "ast": 6, "reb": 4, "team": team}] * 10}
    row = lambda without: {"player": me, "out_rates": [([2], {"without": {"AST": without}, "with": {"AST": 5}})]}
    mark = lambda r, status="long-term out": picks.key_teammate_mark([me, fox], hist, {2: status}, r, ("ast",))
    assert mark(row(7)) and mark({"player": me, "out_rates": []}, "out")
    assert not mark(row(4)) and not mark(row(7), "active")
    marks = [("Defense", -1, "")] + mark(row(7))
    assert "without Key Guard" in picks.veto("Under", marks)
    assert not picks.veto("Over", [("Defense", 1, "")] + mark(row(7)))


def test_graded_numbers_come_from_the_pregame_record():
    import edge_ui
    mine = {"MIN": 36, "PTS": 20, "REB": 5, "AST": 6, "PRA": 31}
    out = edge_ui._pregame(mine, [{"stat": "PTS", "projection": 18.9, "projected_minutes": 32.9}])
    assert out["MIN"] == 32.9 and out["PTS"] == 18.9 and round(out["PRA"], 1) == 29.9


def test_minute_facts_are_saved_with_who_is_out():
    import edge_ui
    me = {"id": 1, "team": {"id": 9}}
    ctx = {"players": [me, {"id": 2, "team": {"id": 9}}, {"id": 3, "team": {"id": 8}}], "statuses": {2: "out", 3: "out"},
           "lineups": {9: (True, [1])}, "game": {"spread": -4.5, "total": 230}}
    r = {"player": me, "starter": True, "status": "active",
         "base": {"minutes": 31.0, "splits": {"Season": [{"min": "30"}, {"min": "0"}, {"min": "34"}]}}}
    out = edge_ui._minute_facts(ctx, r)
    assert out["recent_minutes"] == [30, 34] and out["teammates_out"] == {"2": "out"}
    assert out["lineup_confirmed"] and out["starter"] and out["spread"] == -4.5


def test_kalshi_lines_are_read_for_the_right_date():
    markets = [{"event_ticker": "KXNBAPTS-26DEC31SASCHA", "yes_sub_title": "Stephon Castle: 15+ points",
                "yes_ask_dollars": "0.7200", "no_ask_dollars": "0.3000"},
               {"event_ticker": "KXNBAPTS-27JAN01AAABBB", "yes_sub_title": "Other Day: 10+ points", "yes_ask": 50},
               {"event_ticker": "KXNBAPTS-26DEC31SASCHA", "yes_sub_title": "no number here"}]
    out = d.parse_kalshi(markets, "PTS", "26DEC31")
    assert out == [{"name": "Stephon Castle", "stat": "PTS", "need": 15, "yes": .72, "no": .30}]


def test_kalshi_pick_needs_estimate_recent_games_and_a_real_price():
    import edge_ui
    history = [20, 22, 19, 24, 21, 18, 23, 20, 25, 22] * 2
    offers = [{"need": n, "yes": .8 if n < 20 else .5, "no": .5} for n in (10, 15, 18, 20, 25, 30)]
    yes = edge_ui.kalshi_pick(history, 21.5, offers, "Yes", .8)
    assert yes["need"] == 18 and yes["hits"] == 10
    assert edge_ui.kalshi_pick(history, 21.5, offers, "No", .8)["need"] == 25
    assert edge_ui.kalshi_pick(history, 21.5, [{"need": 10, "yes": .97, "no": None}], "Yes", .7) is None
    assert edge_ui.kalshi_pick(history[:5], 21.5, offers, "Yes", .7) is None


def test_kalshi_big_payout_needs_low_price_and_projection_past_the_number():
    import edge_ui
    history = [20, 22, 19, 24, 21, 18, 23, 20, 25, 22] * 2
    offers = [{"need": 18, "yes": .8, "no": .2}, {"need": 21, "yes": .4, "no": .6}, {"need": 25, "yes": .2, "no": .4}]
    assert edge_ui.kalshi_big(history, 22.0, offers, "Yes", 2)["need"] == 21
    assert edge_ui.kalshi_big(history, 20.0, offers, "Yes", 2) is None
    assert edge_ui.kalshi_big(history, 22.0, offers, "No", 2)["need"] == 25
    assert edge_ui.kalshi_big(history, 22.0, offers, "Yes", 3) is None


def test_more_minutes_is_said_only_when_it_explains_the_miss():
    import picks
    castle = {"pick": "Under", "result": "Miss", "line": 7.5, "projection": 6.33, "projected_minutes": 31.5,
              "minutes": 35, "why": "More minutes"}
    assert picks.miss_reason(castle) == "Big night"
    assert picks.miss_reason({**castle, "minutes": 40}) == "More minutes"
    assert picks.miss_reason({**castle, "pick": "Over", "why": "Blowout"}) == "Blowout"
    assert picks.miss_reason({**castle, "result": "Hit", "why": ""}) == ""


def test_no_under_when_he_has_played_more_lately():
    import picks
    games = [{"min": "28"}] * 5 + [{"min": "18"}] * 10
    assert "lately" in picks.veto("Under", [("Defense", -1, "Tough")] + picks.recent_minutes_mark(games, 22))
    assert picks.recent_minutes_mark(games, 27) == []


def test_results_filter_and_pregame_chance():
    import edge_ui
    rows = [{"pick": "Over", "chance": .7, "best": True, "result": "Hit"},
            {"pick": "Under", "chance": .2, "best": False, "result": "Miss"},
            {"pick": "Under", "chance": .4, "best": True}]
    assert edge_ui._pick_chance(rows[1]) == .8
    assert edge_ui._filtered(rows, "All", "All") == [rows[1], rows[0], rows[2]]
    assert edge_ui._filtered(rows, "⭐ Best picks", "Winners") == [rows[0]]
    assert edge_ui._filtered(rows, "Other leans", "Losers") == [rows[1]]


def test_over_needs_recent_defense_and_main_zone_not_tough():
    import picks
    flat = [{"fga": 15, "fgm": 7}] * 15
    def marks(season, l10, l5, zone):
        return picks.signals([season], 32, 32, flat, True, False) + picks.over_marks(
            [("L10", l10), ("L5", l5)], ("Paint", zone))
    assert not picks.veto("Over", marks(1, 0, 1, 0))
    assert "last 10" in picks.veto("Over", marks(1, -1, 1, 1))
    assert "last 5" in picks.veto("Over", marks(1, 1, -1, 1))
    assert "in his main shot zone" in picks.veto("Over", marks(1, 1, 1, -1))
    assert picks.veto("Over", marks(-1, 1, 1, 1))  # tough for the season, even if soft lately
    assert picks.veto("Under", marks(-1, 1, 1, 1)) == picks.veto("Under", marks(-1, -1, -1, -1)) == ""
    assert bool(picks.veto("Over", marks(0, 1, 1, 1))) == bool(picks.veto("Over", marks(0, 0, 0, 0)))  # green adds nothing


def test_over_defense_reads_recent_ranks_and_main_zone():
    import edge_ui
    ctx = {"tids": [1, 2], "ranks": {}, "recent_ranks": {"L10": {"G": {2: {"PTS": (20, 5)}}}, "L5": {"G": {2: {"PTS": (25, 25)}}}},
           "zone_points": {7: {"Paint": 40, "Above the break 3": 12}}, "zones": {2: {"Paint": (30, 3)}}}
    r = {"player": {"id": 7, "position": "G", "team": {"id": 1}}}
    assert edge_ui._over_defense(ctx, r, "PTS", ("pts",)) == ([("L10", -1), ("L5", 1)], ("Paint", -1))
    assert edge_ui._over_defense(ctx, r, "REB", ("reb",)) == ([], None)


def test_filling_in_elsewhere_does_not_move_a_player():
    from data_edge import pick_spot
    assert pick_spot({"SF": 1, "SG": 2}, "G") == "SG"  # a guard stays a guard
    assert pick_spot({"SF": 1}, "G") == "SG" and pick_spot({"SG": 1}, "F") == "SF" and pick_spot({"C": 1}, "F") == "PF"
    assert pick_spot({"SG": 1}, "SF") == "SF" and pick_spot({"SG": 1}, "F", "Brandon Ingram") == "SF"
    assert pick_spot({"SF": 1, "SG": 2}, "G", "Anthony Black") == "PG"  # set by hand
    assert pick_spot({"C": 1, "PF": 2}, "F") == "PF"
    assert pick_spot(None, "G") is None


def test_check_list_line_has_what_is_needed_to_look_it_up():
    import edge_ui
    ctx = {"tids": [1, 2], "event": {"away_team_abbreviation": "ORL", "home_team_abbreviation": "DET"},
           "ranks": {"PG": {2: {"REB": (3, 10)}}}, "recent_ranks": {"L10": {"PG": {2: {"REB": (5, 25)}}}}}
    r = {"player": {"first_name": "Test", "last_name": "Guard", "exact": "PG", "team": {"id": 1, "abbreviation": "ORL"}},
         "position": "G", "stats": {"REB": 5.3}, "minutes": 32.0}
    x = edge_ui._check_entry(ctx, "Over", {"r": r, "stat": "REB", "line": 4.5, "chance": .59})
    assert edge_ui.check_line(x) == "Test Guard (PG, ORL vs DET) Over 4.5 REB | proj 5.3 | 59% | 32 min | DvP SZN #10 L10 #25 L5 —"


def test_best_spots_marks_soft_and_tough_matchups():
    import edge_ui
    def table(rank_pts, rank_reb):
        return {"PG": {2: {"PTS": (20, rank_pts), "REB": (3, rank_reb)}}}
    def row(pid, team, code):
        return {"player": {"id": pid, "first_name": "P", "last_name": str(pid), "exact": "PG", "team": {"id": team, "abbreviation": code}},
                "position": "G", "status": "active", "minutes": 30, "starter": True}
    ctx = {"tids": [1, 2], "rows": [row(7, 1, "ORL"), row(8, 2, "DET")], "ranks": table(28, 4),
           "recent_ranks": {"L10": table(25, 6), "L5": table(22, 25)}, "zones": {2: {"At rim": (30, 27), "Paint": (10, 3)}},
           "zone_points": {7: {"At rim": 20, "Paint": 2}}}
    found = {x["stat"]: x for x in edge_ui.matchup_spots(ctx)}
    assert found["PTS"]["kind"] == "good" and found["PTS"]["team"] == "ORL" and found["PTS"]["opponent"] == "DET"
    assert found["REB"]["kind"] == ""  # tough for the season but soft over the last 5: neither
    assert [(z["zone"], z["players"]) for z in edge_ui.zone_spots(ctx)] == [("At rim", ["P 7"])]


def test_players_who_barely_played_are_left_out_of_the_defense_average():
    import shots
    def line(pts, mins):
        return ("G", 99, {"PTS": pts, "REB": 1, "AST": 1, "MIN": mins})
    data = {"a": ([], [line(20, 30.0), line(0, 3.0)])}
    assert shots.position_ranks({1: ["a"]}, data)["G"][1]["PTS"][0] == 20
    assert shots.position_ranks({1: ["a"]}, data, least=0)["G"][1]["PTS"][0] == 10


def test_shot_chart_covers_every_game_and_shows_share_of_makes(monkeypatch):
    import base64, player, shots
    made = lambda zone, pts: (7, 1, zone, True, pts, "Drives")
    monkeypatch.setattr(shots, "games", lambda ids: {i: [made("At rim", 2), made("At rim", 2), made("Above break 3", 3)] for i in ids})
    zones = shots.player_zones(7, [{"game": {"id": str(n)}} for n in range(15)])
    share = {z["Zone"]: z["Share of makes"] for z in zones}
    assert share["At rim"] == 67 and share["Above break 3"] == 33 and zones[0]["Attempts/game"] == 2.0
    svg = base64.b64decode(player.court(zones, {}).split("base64,")[1].split('"')[0]).decode()
    assert "67% of makes" in svg


def test_game_card_says_what_the_game_is_best_for():
    import edge_ui
    def ctx(spread, total, pace, **row):
        return {"tids": [1, 2], "game": {"spread": spread, "total": total}, "pace": {1: pace, 2: pace}, "rows": [row]}
    assert edge_ui.best_for(ctx(-2, 238, 102))[0] == "Starter overs"
    assert edge_ui.best_for(ctx(-7, 215, 96))[0] == "Starter unders"
    assert edge_ui.best_for(ctx(-7, 227, 99.5))[0] == "No clear edge"
    assert edge_ui.best_for(ctx(-10, 238, 102))[0] == "Starter unders"
    assert edge_ui.best_for(ctx(-14, 238, 102))[0] == "Starter unders and bench overs"
    assert edge_ui.best_for(ctx(-12.5, 218, 99, no_over=True))[0] == "Starter unders and bench overs"
    assert edge_ui.best_for(ctx(None, None, None))[0] == "Not enough information yet"
