import json

import numpy as np
import pandas as pd
import pytest

from ballknowledge import daily, data, props


def _feats(game_ids, home="NY", away="BOS"):
    f = pd.DataFrame({"game_id": game_ids, "home": home, "away": away, "elo_diff": 40.0, "postseason": 0, "season_day": 10})
    for stem in set(props.TEAM_STEMS + props.OPP_STEMS):
        f[f"home_{stem}"] = 1.0
        f[f"away_{stem}"] = 2.0
    return f


def _pg(points, team="NY", aid="1", extra_players=()):
    """One player's played history, one row per game on consecutive days."""
    rows = []
    for i, pts in enumerate(points):
        rows.append(
            {"game_id": f"g{i}", "athlete_id": aid, "athlete_display_name": "Star", "athlete_position_abbreviation": "G", "team": team,
             "tipoff": pd.Timestamp("2026-01-01T00:00Z") + pd.Timedelta(days=2 * i), "date": f"2026-01-{1 + 2 * i:02d}", "season": 2026,
             "did_not_play": False, "starter": True, "minutes": 30.0, "points": float(pts), "rebounds": 5.0, "assists": 4.0,
             "three_point_field_goals_made": 2.0, "field_goals_attempted": 15.0, "free_throws_attempted": 4.0,
             "three_point_field_goals_attempted": 6.0, "turnovers": 2.0, "steals": 1.0, "blocks": 0.0}
        )
    return pd.DataFrame(rows)


def _ewm(values, halflife=props.EWMA_HL):
    return pd.Series(values, dtype=float).ewm(halflife=halflife, ignore_na=True).mean().iloc[-1]


def test_features_use_only_earlier_games():
    pg = _pg([10, 20, 30, 40])
    pt = props.build_player_table(pg, _feats(pg.game_id)).set_index("game_id")
    assert np.isnan(pt.loc["g0", "ew_points"])  # no history yet
    assert pt.loc["g1", "ew_points"] == 10
    assert pt.loc["g3", "ew_points"] == pytest.approx(_ewm([10, 20, 30]))
    assert pt.loc["g3", "sm_points"] == pytest.approx(20.0)  # season average so far: (10 + 20 + 30) / 3
    assert list(pt.n_prior) == [0, 1, 2, 3]
    assert pt.loc["g2", "days_since"] == 2


def test_a_games_own_stats_never_reach_its_features():
    pg = _pg([10, 20, 30, 40])
    changed = pg.copy()
    changed.loc[changed.game_id == "g3", ["points", "minutes", "rebounds"]] = [99.0, 48.0, 20.0]
    a = props.build_player_table(pg, _feats(pg.game_id)).set_index("game_id").loc["g3", props.FEATS]
    b = props.build_player_table(changed, _feats(pg.game_id)).set_index("game_id").loc["g3", props.FEATS]
    pd.testing.assert_series_equal(a.astype(float), b.astype(float))


def test_upcoming_rows_match_what_training_would_have_seen():
    """A placeholder row for a game not yet played gets exactly the features the same game gets once it is played."""
    pg = _pg([10, 20, 30, 40, 25])
    full = props.build_player_table(pg, _feats(pg.game_id)).set_index("game_id")
    last = pg.iloc[-1]
    up = pd.DataFrame(
        [{"game_id": last.game_id, "athlete_id": "1", "name": "Star", "team": "NY", "position": "G", "tipoff": last.tipoff, "date": last.date, "season": 2026}]
    )
    served = props.build_player_table(pg.iloc[:-1], _feats(pg.game_id), upcoming=up).set_index("game_id")
    assert bool(served.loc["g4", "future"]) and served.loc["g4", "minutes"] != served.loc["g4", "minutes"]  # stats are NaN until played
    pd.testing.assert_series_equal(full.loc["g4", props.FEATS].astype(float), served.loc["g4", props.FEATS].astype(float))


def test_context_is_taken_for_the_players_own_side():
    pg = pd.concat([_pg([10, 20, 30], team="NY"), _pg([5, 5, 5], team="BOS", aid="2")])
    pt = props.build_player_table(pg, _feats(sorted(set(pg.game_id)))).set_index(["athlete_id", "game_id"])
    assert pt.loc[("1", "g2"), "is_home"] == 1 and pt.loc[("1", "g2"), "t_ew_ortg"] == 1.0 and pt.loc[("1", "g2"), "o_ew_ortg"] == 2.0
    assert pt.loc[("2", "g2"), "is_home"] == 0 and pt.loc[("2", "g2"), "t_ew_ortg"] == 2.0 and pt.loc[("2", "g2"), "elo_gap"] == -40.0


def _fut(n_players, team="NY", game="g9"):
    return pd.DataFrame(
        {"game_id": game, "team": team, "athlete_id": [str(i) for i in range(n_players)], "name": [f"P{i}" for i in range(n_players)],
         "position": "G", "ew_minutes": np.linspace(36, 14, n_players), "n_prior": 30.0}
    )


def test_pick_candidates_takes_the_top_rotation_players_by_minutes():
    c = props.pick_candidates(_fut(9))
    assert len(c) == props.TOP_K and list(c.athlete_id) == ["0", "1", "2", "3", "4"]
    # Players under the minutes cutoff or without history are never candidates.
    low = _fut(2).assign(ew_minutes=[30.0, 10.0], n_prior=[30.0, 30.0])
    assert list(props.pick_candidates(low).athlete_id) == ["0"]
    assert props.pick_candidates(_fut(3).assign(n_prior=2.0)).empty


class _Const:
    def __init__(self, v):
        self.v = v

    def predict(self, X):
        return np.full(len(X), self.v)


def test_pra_is_the_sum_of_its_parts_and_only_published_stats_appear():
    cand = _fut(1).assign(ew_minutes=30.0)
    fitted = {"pts": _Const(20.0), "reb": _Const(6.0), "ast": _Const(5.0), "min": _Const(31.0), "fg3m": _Const(2.0)}
    rows = props.project_players(cand, fitted, ["pts", "reb", "ast", "pra"])
    by = {r["stat"]: r["projection"] for r in rows}
    assert by == {"pts": 20.0, "reb": 6.0, "ast": 5.0, "pra": 31.0}
    assert all(r["playerId"] == "espn:0" and r["gameId"] == "g9" for r in rows)
    # PRA needs all three parts: without assists it cannot be built.
    partial = props.project_players(cand, {"pts": _Const(20.0), "reb": _Const(6.0)}, ["pts", "reb", "pra"])
    assert {r["stat"] for r in partial} == {"pts", "reb"}


def test_grade_prop_within_tolerance_is_a_hit_and_a_missing_player_is_void():
    prop = {"projection": 20.0}
    assert props.grade_prop(prop, 24.0, 5.0) == (24.0, "hit")
    assert props.grade_prop(prop, 26.0, 5.0) == (26.0, "miss")
    assert props.grade_prop(prop, 25.0, 5.0) == (25.0, "hit")  # exactly at the tolerance counts
    assert props.grade_prop(prop, None, 5.0) == (None, "void")
    row = pd.Series({"minutes": 30.0, "points": 20.0, "rebounds": 6.0, "assists": 5.0, "three_point_field_goals_made": 2.0})
    assert props.actual_for("pra", row) == 31.0 and props.actual_for("fg3m", row) == 2.0 and props.actual_for("pts", None) is None


def test_upcoming_rows_leave_out_players_the_report_makes_unlikely_to_play():
    cands = pd.DataFrame({"game_id_g": ["g9"] * 4, "team": ["NY"] * 4, "athlete_id": ["1", "2", "3", "4"]})
    inj = [{"playerId": "espn:1", "status": "Out"}, {"playerId": "espn:2", "status": "Questionable"}, {"playerId": "espn:3", "status": "Doubtful"}]
    pg = pd.concat([_pg([10], aid=a).assign(athlete_display_name=f"P{a}") for a in "1234"])
    games = pd.DataFrame({"game_id": ["g9"], "tipoff": [pd.Timestamp("2026-02-01T00:00Z")], "date": ["2026-01-31"], "season": [2026]})
    up = props.upcoming_rows(cands, inj, pg, games)
    assert set(up.athlete_id) == {"2", "4"}  # Out and Doubtful drop; Questionable (50%) stays; no entry means expected to play
    assert set(up.name) == {"P2", "P4"}


def test_props_doc_is_sorted_and_carries_tolerances():
    rows = [
        {"gameId": "x", "player": "B", "team": "NY", "stat": "pra", "projection": 30.0},
        {"gameId": "x", "player": "B", "team": "NY", "stat": "pts", "projection": 20.0},
        {"gameId": "x", "player": "A", "team": "BOS", "stat": "pts", "projection": 10.0},
    ]
    doc = props.build_props_doc("x", rows, "v1", "t", {"pts": 5.8312, "pra": 7.0})
    assert [(p["team"], p["stat"]) for p in doc["props"]] == [("BOS", "pts"), ("NY", "pts"), ("NY", "pra")]
    assert doc["tolerance"] == {"pts": 5.83, "pra": 7.0} and "gameId" not in doc["props"][0]


def test_daily_grades_props_from_the_box_score_and_builds_the_record(tmp_path, monkeypatch):
    pg = pd.DataFrame(
        [
            {"game_id": "401", "athlete_id": "1", "did_not_play": False, "minutes": 30.0, "points": 22.0, "rebounds": 6.0, "assists": 5.0, "three_point_field_goals_made": 3.0},
            {"game_id": "401", "athlete_id": "2", "did_not_play": True, "minutes": np.nan, "points": np.nan, "rebounds": np.nan, "assists": np.nan, "three_point_field_goals_made": np.nan},
        ]
    )
    monkeypatch.setattr(data, "read_processed", lambda name: pg)
    gid = "2026-10-22_BOS_NY"
    doc = {
        "gameId": gid, "modelVersion": "v", "frozenAt": "t", "tolerance": {"pts": 5.0, "pra": 7.0},
        "props": [
            {"player": "A", "playerId": "espn:1", "team": "NY", "position": "G", "stat": "pts", "projection": 20.0, "actual": None, "grade": None},
            {"player": "A", "playerId": "espn:1", "team": "NY", "position": "G", "stat": "pra", "projection": 41.0, "actual": None, "grade": None},
            {"player": "B", "playerId": "espn:2", "team": "NY", "position": "F", "stat": "pts", "projection": 12.0, "actual": None, "grade": None},
        ],
    }
    (tmp_path / "props").mkdir()
    (tmp_path / "games").mkdir()
    (tmp_path / "props" / f"{gid}.json").write_text(json.dumps(doc))
    (tmp_path / "games" / "2026-10-22.json").write_text(json.dumps({"season": 2027, "date": "2026-10-22", "games": [{"id": gid}]}))
    final = {"id": gid, "gameId": "401"}
    assert daily.grade_props([final], tmp_path) == 1
    got = json.loads((tmp_path / "props" / f"{gid}.json").read_text())["props"]
    assert [(p["stat"], p["actual"], p["grade"]) for p in got] == [("pts", 22.0, "hit"), ("pra", 33.0, "miss"), ("pts", None, "void")]
    assert daily.grade_props([final], tmp_path) == 0  # already graded, nothing to redo
    rec = daily.build_props_record(2027, tmp_path / "games", tmp_path / "props")["byStat"]
    assert rec["pts"] == {"hit": 1, "miss": 0, "void": 1, "hitRate": 1.0, "mae": 2.0}
    assert rec["pra"]["miss"] == 1 and rec["pra"]["mae"] == 8.0
