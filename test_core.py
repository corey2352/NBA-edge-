from datetime import date

from core import check_leg, hit_rate, implied_totals, parse_games, parse_props, project


def test_home_favorite():
    assert implied_totals(220, -6) == (113, 107)


def test_home_underdog():
    assert implied_totals(220, 6) == (107, 113)


def test_parse_uses_central_date_and_home_spread():
    event = {
        "commence_time": "2026-12-30T01:00:00Z", "home_team": "H", "away_team": "A",
        "bookmakers": [{"markets": [
            {"key": "spreads", "outcomes": [{"name": "A", "point": 4}, {"name": "H", "point": -4}]},
            {"key": "totals", "outcomes": [{"name": "Over", "point": 230}]},
        ]}],
    }
    game = parse_games([event], date(2026, 12, 29))[0]
    assert (game["home_implied"], game["away_implied"]) == (117, 113)
    assert parse_games([event], date(2026, 12, 30)) == []


def test_check_leg_sides_and_small_sample():
    logs = [{"pts": 30, "reb": 5, "ast": 5, "min": "34"}] * 12
    assert check_leg(logs, "PTS", 20.5, "over")[2] == "green"
    assert check_leg(logs, "PTS", 20.5, "under")[2] == "red"
    assert check_leg(logs[:9], "PTS", 20.5, "over")[1] is None
    assert check_leg(logs + [{"pts": 0, "reb": 0, "ast": 0, "min": "00"}], "PRA", 30.5, "over")[3] == 12


def test_parse_props_takes_median_over_line():
    books = [{"markets": [{"key": "player_points", "outcomes": [
        {"name": "Over", "description": "P", "point": x}]}]} for x in (20.5, 22.5)]
    assert parse_props({"bookmakers": books}, "player_points") == {"P": 21.5}


def test_projection_and_hit_rate():
    logs = [{"pts": 15, "reb": 0, "ast": 0, "min": "30:00"}] * 10
    assert project(logs, "PTS") == (15, 30)
    assert hit_rate([10, 20, 15], 15) == 50
    assert hit_rate([15], 15) is None


def test_minutes_preserves_seconds():
    from core import minutes
    assert abs(minutes({'min':'34:30'})-34.5)<1e-9
    assert minutes({'min':'DNP'}) == 0



def test_normalize_nba_scoreboard_game_without_odds():
    from core import normalize_nba_game, parse_games
    from datetime import date
    row = {
        "gameId": "0022600001", "gameTimeUTC": "2026-12-30T01:00:00.000Z",
        "gameStatusText": "7:00 pm ET",
        "homeTeam": {"teamCity": "Charlotte", "teamName": "Hornets"},
        "awayTeam": {"teamCity": "Orlando", "teamName": "Magic"},
    }
    event = normalize_nba_game(row)
    assert event["home_team"] == "Charlotte Hornets"
    assert event["away_team"] == "Orlando Magic"
    assert event["bookmakers"] == []
    assert event["schedule_source"] == "NBA.com ScoreboardV3"
    assert len(parse_games([event], date(2026, 12, 29))) == 1
    assert parse_games([event], date(2026, 12, 30)) == []


def test_normalize_nba_scoreboard_requires_both_teams():
    from core import normalize_nba_game
    assert normalize_nba_game({"gameId": "1", "homeTeam": {"teamName": "Home"}}) is None
