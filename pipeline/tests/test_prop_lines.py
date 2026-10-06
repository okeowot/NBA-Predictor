"""Sportsbook prop lines: parsing ESPN's propBets, caching them, attaching them to replays and comparing with the model."""

import json

import numpy as np
import pandas as pd
import pytest

from ballknowledge import daily, data, espn, props, props_book


def _item(athlete, type_name, line, american):
    return {
        "athlete": {"$ref": f"http://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/2026/athletes/{athlete}?lang=en&region=us"},
        "type": {"id": "1", "name": type_name},
        "odds": {"american": {"value": american}, "total": {"value": str(line)}},
        "current": {"target": {"value": line}},
    }


def test_parse_prop_lines_reads_the_main_over_under_line_per_player_and_stat():
    items = [
        _item("11", "Total Points", 24.5, "-115"), _item("11", "Total Points", 24.5, "-105"),
        _item("11", "Total Rebounds", 6.5, "+100"), _item("11", "Total Rebounds", 6.5, "-130"),
        _item("11", "Total Points, Rebounds, and Assists", 38.5, "-110"), _item("11", "Total Points, Rebounds, and Assists", 38.5, "-110"),
        _item("12", "Total 3-Point Field Goals", 2.5, "-120"), _item("12", "Total 3-Point Field Goals", 2.5, "+100"),
        _item("11", "Points Milestones", 30.0, "+250"),  # milestones are not over/under lines
        {"type": {"name": "Total Points"}, "odds": {"american": {"value": "-110"}, "total": {"value": "100.5"}}},  # a team prop: no athlete
    ]
    got = espn.parse_prop_lines(items)
    assert got[("11", "pts")] == {"line": 24.5, "odds": ["-115", "-105"]}
    assert got[("11", "reb")]["line"] == 6.5 and got[("11", "pra")]["line"] == 38.5 and got[("12", "fg3m")]["line"] == 2.5
    assert set(got) == {("11", "pts"), ("11", "reb"), ("11", "pra"), ("12", "fg3m")}


def test_the_alternate_line_with_the_most_even_pricing_is_the_main_line():
    items = [_item("11", "Total Points", 20.5, "-250"), _item("11", "Total Points", 20.5, "+190"),
             _item("11", "Total Points", 24.5, "-110"), _item("11", "Total Points", 24.5, "-112"),
             _item("11", "Total Points", 28.5, "+200"), _item("11", "Total Points", 28.5, "-260")]
    assert espn.parse_prop_lines(items)[("11", "pts")]["line"] == 24.5


def test_prop_lines_returns_empty_when_espn_has_none(monkeypatch):
    class R:
        status_code = 404

    monkeypatch.setattr(espn.requests, "get", lambda *a, **k: R())
    assert espn.prop_lines("401") == {}


def test_prop_lines_follows_pages(monkeypatch):
    pages = {1: {"items": [_item("11", "Total Points", 24.5, "-115")], "pageCount": 2}, 2: {"items": [_item("11", "Total Points", 24.5, "-105")], "pageCount": 2}}

    class R:
        status_code = 200

        def __init__(self, page):
            self.page = page

        def raise_for_status(self):
            pass

        def json(self):
            return pages[self.page]

    monkeypatch.setattr(espn.requests, "get", lambda url, params=None, timeout=0: R(params["page"]))
    assert espn.prop_lines("401")[("11", "pts")]["odds"] == ["-115", "-105"]


def test_pull_caches_each_game_once_and_loads_them_back(tmp_path, monkeypatch):
    games = pd.DataFrame({"game_id": ["401", "402", "403"], "season": [2026, 2026, 2025]})
    monkeypatch.setattr(data, "read_processed", lambda name: games)
    monkeypatch.setattr(daily, "LINES_DIR", tmp_path)
    calls = []

    def fake(gid):
        calls.append(gid)
        return {("11", "pts"): {"line": 24.5, "odds": ["-115", "-105"]}} if gid == "401" else {}

    monkeypatch.setattr(espn, "prop_lines", fake)
    out = daily.pull_prop_lines(2026, workers=1)
    assert sorted(calls) == ["401", "402"] and out == {"games": 2, "fetched": 2, "withLines": 1, "lines": 1}
    assert daily.pull_prop_lines(2026, workers=1)["fetched"] == 0 and len(calls) == 2  # already cached, even the games with none
    assert daily.load_prop_lines("401") == {("11", "pts"): {"line": 24.5, "odds": ["-115", "-105"]}}
    assert daily.load_prop_lines("402") == {} and daily.load_prop_lines("never-pulled") == {}


class _Const:
    def __init__(self, v):
        self.v = v

    def predict(self, X):
        return np.full(len(X), self.v)


def _table(n_players=7, games=8):
    """A tiny player table: n players with falling minutes, every game in season 2026. Player i plays 34 - 3i minutes."""
    rows = []
    for p in range(n_players):
        for g in range(games):
            rows.append(
                {"game_id": f"g{g}", "athlete_id": str(p), "name": f"P{p}", "team": "NY", "position": "G", "season": 2026, "future": False,
                 "ew_minutes": 34.0 - 3 * p, "n_prior": float(g), "minutes": 30.0, "points": 20.0 + g, "rebounds": 5.0, "assists": 4.0,
                 "three_point_field_goals_made": 2.0}
            )
    return pd.DataFrame(rows)


def test_replay_adds_players_the_book_has_lines_for_and_attaches_the_line():
    pt = _table()
    fitted = {"pts": _Const(20.0), "reb": _Const(6.0), "ast": _Const(4.0), "min": _Const(31.0)}
    published = ["min", "pts", "reb", "ast", "pra"]
    plain = props.replay_season_rows(pt, 2026, fitted, published)
    assert {r["playerId"] for r in plain} == {f"espn:{i}" for i in range(5)}  # the top 5 by expected minutes
    assert all("line" not in r for r in plain)

    lines = {"g6": {("6", "pts"): {"line": 22.5, "odds": ["-110", "-110"]}, ("0", "pts"): {"line": 25.5, "odds": ["-110", "-110"]}, ("0", "pra"): {"line": 30.5, "odds": []}}}
    rows = props.replay_season_rows(pt, 2026, fitted, published, lines)
    g6 = {(r["playerId"], r["stat"]): r for r in rows if r["gameId"] == "g6"}
    assert "espn:6" in {k[0] for k in g6}  # a 7th player appears because the book posts a line for him
    assert g6[("espn:6", "pts")]["line"] == 22.5 and g6[("espn:0", "pts")]["line"] == 25.5 and g6[("espn:0", "pra")]["line"] == 30.5
    assert "line" not in g6[("espn:0", "reb")]  # no reb line was posted
    assert "espn:6" not in {r["playerId"] for r in rows if r["gameId"] == "g5"}  # games without lines keep only the top 5
    assert g6[("espn:6", "pts")]["actual"] == 26.0 and g6[("espn:6", "pts")]["grade"] == "hit"  # 26 >= the 20 projection


def test_comparison_scores_the_model_against_the_line():
    def row(stat, proj, line, actual):
        return {"stat": stat, "projection": proj, "line": line, "actual": actual}

    rows = [
        row("pts", 24.0, 20.5, 25.0),  # model leans over, over wins
        row("pts", 24.0, 20.5, 18.0),  # model leans over, over loses
        row("pts", 17.0, 20.5, 15.0),  # leans under, under wins
        row("pts", 17.0, 20.5, 30.0),  # leans under, under loses
        row("pts", 21.0, 20.5, 20.5),  # a push is neither
        row("reb", 7.0, 7.5, 9.0),
        {"stat": "pts", "projection": 20.0, "actual": 20.0},  # no line: ignored
    ]
    c = props_book.compare(rows)
    assert c["pts"]["n"] == 5 and c["pts"]["sideGames"] == 4 and c["pts"]["sideAccuracy"] == pytest.approx(0.5)
    assert c["pts"]["maeBook"] == pytest.approx((4.5 + 2.5 + 5.5 + 9.5 + 0.0) / 5)
    assert c["pts"]["maeModel"] == pytest.approx((1 + 6 + 2 + 13 + 0.5) / 5)
    assert c["pts"]["bookOverRate"] == pytest.approx(2 / 4)  # over won twice in four decided games
    assert c["pts"]["modelLeansOver"] == pytest.approx(3 / 5)
    assert c["pts"]["bigGapGames"] == 4 and c["pts"]["bigGapAccuracy"] == pytest.approx(0.5)  # the 3.5-point gaps all clear the 2.05 bar
    assert c["reb"]["sideAccuracy"] == 0.0 and c["all"]["n"] == 6
    assert props_book.compare([]) == {}
