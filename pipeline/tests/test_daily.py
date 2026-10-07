import json

import pandas as pd
import pytest

from ballknowledge import daily, features

TIP = "2026-10-22T23:00Z"
NOW_BEFORE = pd.Timestamp("2026-10-22T21:00Z")
NOW_AFTER = pd.Timestamp("2026-10-23T03:00Z")
OUT = {"home_win_prob": 0.62, "pred_margin": 4.0, "pred_total": 226.0}


def _slate(status="scheduled", score=None, spread=-2.5, total=224.5):
    return {
        "gameId": "401", "id": "2026-10-22_BOS_NY", "date": "2026-10-22", "season": 2027, "tipoff": TIP, "seasonType": "regular",
        "home": "NY", "away": "BOS", "status": status, "score": score,
        "book": {"homeWinProb": 0.58, "spreadHome": spread, "total": total} if spread is not None else None,
    }


def test_eastern_date_puts_a_late_tipoff_on_the_local_day():
    assert daily.eastern_date("2026-10-23T02:30:00Z") == "2026-10-22"  # 10:30 pm Eastern
    assert daily.game_id_for("2026-10-23T02:30Z", "LAL", "GS") == "2026-10-22_LAL_GS"


def test_make_prediction_uses_the_home_line_sign_convention():
    p = daily.make_prediction("NY", "BOS", 0.62, 4.0, 226.0, {"spreadHome": -2.5, "total": 224.5}, "v1", "t")
    assert p["spread"]["pick"] == "NY" and p["spread"]["line"] == -2.5 and p["spread"]["prob"] > 0.5  # projected +4 covers -2.5
    assert p["total"]["pick"] == "over" and p["total"]["line"] == 224.5 and p["total"]["prob"] > 0.5
    assert p["projectedScore"] == {"away": 111.0, "home": 115.0}
    q = daily.make_prediction("NY", "BOS", 0.62, 4.0, 226.0, {"spreadHome": -7.5, "total": 232.0}, "v1", "t")
    assert q["spread"]["pick"] == "BOS" and q["spread"]["line"] == 7.5  # projected +4 does not cover -7.5, so take the dog
    assert q["total"]["pick"] == "under"
    assert daily.make_prediction("NY", "BOS", 0.6, 4, 226, None, "v1", "t")["spread"] is None


def test_book_snapshot_keeps_the_provider_name_when_there_is_one():
    live = {"book": {"provider": "DraftKings", "spreadHome": -2.5, "total": 224.5, "homeWinProb": 0.55}}
    assert daily.book_snapshot(live)["provider"] == "DraftKings"
    assert "provider" not in daily.book_snapshot({"book": {"spreadHome": -2.5, "total": None, "homeWinProb": None}})  # older shape, no provider
    first = daily.merge_game(None, {**_slate(), **live}, OUT, NOW_BEFORE, "v1")
    assert first["book"]["provider"] == "DraftKings"
    locked = daily.merge_game(first, {**_slate("live"), "book": {"provider": "Other", "spreadHome": 9.0, "total": 1.0, "homeWinProb": 0.1}}, OUT, NOW_AFTER, "v2")
    assert locked["book"]["provider"] == "DraftKings"  # frozen at tip-off with the line


def test_grade_hit_miss_push():
    pred = daily.make_prediction("NY", "BOS", 0.62, 4.0, 226.0, {"spreadHome": -2.5, "total": 224.5}, "v1", "t")
    assert daily.grade(pred, "NY", "BOS", 110, 100) == {"winner": "hit", "spread": "hit", "total": "miss"}  # total 210 < 224.5
    assert daily.grade(pred, "NY", "BOS", 100, 110) == {"winner": "miss", "spread": "miss", "total": "miss"}
    push = daily.make_prediction("NY", "BOS", 0.62, 4.0, 226.0, {"spreadHome": -3.0, "total": 210.0}, "v1", "t")
    assert daily.grade(push, "NY", "BOS", 107, 104)["spread"] == "push"  # NY wins by exactly 3 against a -3 line
    g = daily.grade(push, "NY", "BOS", 107, 103)  # NY wins by 4 and covers -3; total 210 equals the line
    assert g["spread"] == "hit" and g["total"] == "push"
    assert daily.grade(None, "NY", "BOS", 1, 0) is None


def test_open_game_prediction_refreshes_then_locks_at_tipoff():
    first = daily.merge_game(None, _slate(), OUT, NOW_BEFORE, "v1")
    assert first["prediction"]["modelVersion"] == "v1" and first["prediction"]["frozenAt"] == "2026-10-22T21:00:00Z"
    later = daily.merge_game(first, _slate(), {**OUT, "home_win_prob": 0.7}, NOW_BEFORE + pd.Timedelta(minutes=30), "v2")
    assert later["prediction"]["modelVersion"] == "v2" and later["prediction"]["homeWinProb"] == 0.7  # still open, so it refreshes
    locked = daily.merge_game(later, _slate("live"), {**OUT, "home_win_prob": 0.1}, NOW_AFTER, "v3")
    assert locked["prediction"] == later["prediction"]  # tip-off has passed: frozen
    final = daily.merge_game(locked, _slate("final", {"home": 112, "away": 105}), {**OUT, "home_win_prob": 0.1}, NOW_AFTER, "v3")
    assert final["prediction"] == later["prediction"]
    assert final["result"]["score"] == {"away": 105, "home": 112} and final["result"]["grades"]["winner"] == "hit"


def test_game_with_no_prediction_at_tipoff_is_never_graded_or_predicted_late():
    g = daily.merge_game(None, _slate("final", {"home": 100, "away": 90}), OUT, NOW_AFTER, "v1")
    assert g["prediction"] is None and g["result"]["grades"] is None


def test_backfill_never_overwrites_a_live_prediction():
    live = daily.merge_game(None, _slate(), OUT, NOW_BEFORE, "v1")
    final = _slate("final", {"home": 112, "away": 105})
    again = daily.merge_game(live, final, {**OUT, "home_win_prob": 0.2}, NOW_AFTER, "backfill_2027", backfill=True)
    assert again["prediction"] == live["prediction"] and "backfill" not in again["prediction"]
    fresh = daily.merge_game(None, final, OUT, NOW_AFTER, "backfill_2027", backfill=True)
    assert fresh["prediction"]["backfill"] is True and fresh["prediction"]["frozenAt"] < "2026-10-22T23:00:00Z"
    replay = daily.merge_game(fresh, final, {**OUT, "home_win_prob": 0.2}, NOW_AFTER, "backfill_2027", backfill=True)
    assert replay["prediction"]["homeWinProb"] == 0.2  # a backfill may be replaced by a newer backfill


def test_validate_games_doc_catches_bad_files():
    g = daily.merge_game(None, _slate(), OUT, NOW_BEFORE, "v1")
    good = {"season": 2027, "date": "2026-10-22", "generatedAt": "t", "games": [g]}
    daily.validate_games_doc(good)
    with pytest.raises(AssertionError):
        daily.validate_games_doc({**good, "date": "2026-10-23"})  # id date does not match the file
    with pytest.raises(AssertionError):
        daily.validate_games_doc({**good, "games": [g, g]})  # duplicate ids
    bad = json.loads(json.dumps(g))
    bad["prediction"]["homeWinProb"] = 1.5
    with pytest.raises(AssertionError):
        daily.validate_games_doc({**good, "games": [bad]})


def test_write_day_drops_vanished_open_games_but_keeps_finals(tmp_path):
    a = _slate()
    b = {**_slate(), "gameId": "402", "id": "2026-10-22_LAL_GS", "home": "GS", "away": "LAL"}
    daily.write_day("2026-10-22", 2027, [a, b], {a["id"]: OUT, b["id"]: OUT}, {}, NOW_BEFORE, tmp_path)
    doc = daily.write_day("2026-10-22", 2027, [a], {a["id"]: OUT}, {}, NOW_BEFORE, tmp_path)  # b was postponed
    assert [g["id"] for g in doc["games"]] == [a["id"]]
    # A game that already finished is kept even if ESPN stops listing it.
    daily.write_day("2026-10-22", 2027, [{**a, "status": "final", "score": {"home": 100, "away": 90}}], {}, {}, NOW_AFTER, tmp_path)
    doc = daily.write_day("2026-10-22", 2027, [], {}, {}, NOW_AFTER, tmp_path)
    assert [g["id"] for g in doc["games"]] == [a["id"]]


def test_rerunning_a_day_does_not_change_frozen_picks(tmp_path):
    a = _slate()
    daily.write_day("2026-10-22", 2027, [a], {a["id"]: OUT}, {a["id"]: "v1"}, NOW_BEFORE, tmp_path)
    final = {**a, "status": "final", "score": {"home": 112, "away": 105}}
    first = daily.write_day("2026-10-22", 2027, [final], {}, {}, NOW_AFTER, tmp_path)
    second = daily.write_day("2026-10-22", 2027, [final], {a["id"]: {**OUT, "home_win_prob": 0.01}}, {a["id"]: "v9"}, NOW_AFTER + pd.Timedelta(hours=5), tmp_path)
    assert first["games"][0]["prediction"] == second["games"][0]["prediction"]
    assert first["games"][0]["result"] == second["games"][0]["result"]


def test_record_counts_regular_season_by_month_and_postseason_separately(tmp_path):
    def game(i, month_day, kind, grades):
        return {"id": f"2027-{month_day}_A{i}_B{i}", "seasonType": kind, "prediction": {}, "result": {"grades": grades}}

    g = {"winner": "hit", "spread": "miss", "total": "push"}
    day1 = {"season": 2027, "date": "2026-11-02", "games": [game(1, "11-02", "regular", g), game(2, "11-02", "playoffs", g)]}
    day2 = {"season": 2027, "date": "2026-12-03", "games": [game(3, "12-03", "regular", {"winner": "miss", "spread": None, "total": None})]}
    old = {"season": 2026, "date": "2025-12-03", "games": [game(4, "12-03", "regular", g)]}
    for name, doc in (("2026-11-02", day1), ("2026-12-03", day2), ("2025-12-03", old)):
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
    r = daily.build_record(2027, tmp_path)
    assert r["overall"]["winner"] == {"hit": 1, "miss": 1, "push": 0}
    assert r["overall"]["spread"] == {"hit": 0, "miss": 1, "push": 0}
    assert r["postseason"]["winner"]["hit"] == 1
    assert set(r["byMonth"]) == {"2027-11", "2027-12"}


def test_standings_sort_and_conference():
    games = pd.DataFrame(
        {
            "season": [2027] * 3, "season_type": [2, 2, 3], "home": ["BOS", "LAL", "BOS"], "away": ["NY", "BOS", "LAL"],
            "home_pts": [110.0, 100.0, 90.0], "away_pts": [100.0, 105.0, 80.0],
        }
    )
    s = daily.build_standings(games, 2027)["teams"]
    assert s[0]["team"] == "BOS" and s[0]["w"] == 2 and s[0]["l"] == 0 and s[0]["conference"] == "East"
    assert {t["team"]: t["conference"] for t in s}["LAL"] == "West"
    assert sum(t["w"] + t["l"] for t in s) == 4  # the playoff game is not counted


def test_ensure_games_prefers_espn_tipoff_and_adds_missing_games():
    base = pd.DataFrame(
        {"game_id": ["401"], "id": ["x"], "season": [2027], "season_type": [2], "tipoff": [pd.Timestamp("2026-10-21T23:00Z")],
         "date": ["2026-10-21"], "home": ["NY"], "away": ["BOS"], "neutral_site": [False]}
    )
    out = daily.ensure_games(base, [_slate(), {**_slate(), "gameId": "999", "id": "2026-10-22_A_B", "home": "B", "away": "A"}])
    assert set(out.game_id) == {"401", "999"}
    assert out.set_index("game_id").loc["401", "date"] == "2026-10-22"  # ESPN's schedule wins over the stale file


def test_live_availability_marks_injured_candidates():
    cands = pd.DataFrame({"game_id_g": ["g1"] * 4, "team": ["NY"] * 4, "athlete_id": ["1", "2", "3", "4"]})
    inj = [
        {"playerId": "espn:1", "status": "Out"}, {"playerId": "espn:2", "status": "Questionable"},
        {"playerId": "espn:3", "status": "Day-To-Day"},
    ]
    p = features.availability_from_injuries(cands, inj).set_index("athlete_id").p_play
    assert p["1"] == 0.0 and p["2"] == 0.5 and p["3"] == 0.7 and p["4"] == 1.0  # no entry means expected to play


def _team_games():
    rows = []
    for gid, (home, away, hp, ap) in enumerate([("NY", "BOS", 110, 100), ("BOS", "NY", 99, 105), ("NY", "LAL", 120, 90)]):
        for team, opp, pts, opp_pts, is_home in ((home, away, hp, ap, True), (away, home, ap, hp, False)):
            rows.append({"game_id": str(gid), "season": 2027, "season_type": 2, "team": team, "opp": opp, "is_home": is_home, "pts": float(pts),
                         "opp_pts": float(opp_pts), "win": pts > opp_pts, "field_goals_made": 40.0, "field_goals_attempted": 85.0,
                         "three_point_field_goals_made": 12.0, "three_point_field_goals_attempted": 33.0, "free_throws_made": 18.0,
                         "free_throws_attempted": 22.0, "offensive_rebounds": 9.0, "defensive_rebounds": 33.0, "assists": 24.0,
                         "total_turnovers": 13.0, "turnovers": 11.0})
    return pd.DataFrame(rows)


def test_build_schedule_marks_played_games_final_and_keeps_upcoming():
    sched = pd.DataFrame(
        {"game_id": ["1", "2", "3"], "season": [2027] * 3, "season_type": [2, 2, 1],
         "tipoff": [pd.Timestamp("2026-10-22T23:00Z"), pd.Timestamp("2026-10-23T23:00Z"), pd.Timestamp("2026-10-01T23:00Z")],
         "home": ["NY", "GS", "LAL"], "away": ["BOS", "LAL", "DEN"]}
    )
    games = pd.DataFrame({"game_id": ["1"], "season": [2027], "home_pts": [110.0], "away_pts": [100.0]})
    out = daily.build_schedule(2027, sched, games)["games"]
    assert [g["id"] for g in out] == ["2026-10-22_BOS_NY", "2026-10-23_LAL_GS"]  # preseason game excluded
    assert out[0]["status"] == "final" and out[0]["score"] == {"away": 100, "home": 110}
    assert out[1]["status"] == "scheduled" and out[1]["score"] is None


def test_build_teams_has_ratings_ranks_and_leaders():
    tg = _team_games()
    pg = pd.DataFrame(
        [
            {"season": 2027, "season_type": 2, "team": "NY", "athlete_id": "1", "athlete_display_name": "A", "game_id": str(g), "did_not_play": False,
             "minutes": 30.0, "points": 20.0 + g, "rebounds": 5.0, "assists": 6.0}
            for g in range(3)
        ]
    )
    t = daily.build_teams(2027, tg, pg)
    ny = t["teams"]["NY"]
    assert (ny["w"], ny["l"], ny["gp"]) == (3, 0, 3)
    assert ny["ranks"]["net"] == 1 and set(t["teams"]) == {"NY", "BOS", "LAL"}
    assert ny["leaders"]["pts"][0]["player"] == "A" and ny["leaders"]["pts"][0]["playerId"] == "espn:1"
    assert ny["ortg"] > 0 and ny["fg3p"] == round(12 / 33, 4)


def test_standings_list_every_team_even_before_the_season_has_games():
    empty = pd.DataFrame({"season": [2026], "season_type": [2], "home": ["BOS"], "away": ["NY"], "home_pts": [100.0], "away_pts": [90.0]})
    s = daily.build_standings(empty, 2027)  # no 2027 games yet: last season's results must not leak in
    assert s["season"] == 2027 and len(s["teams"]) == 30
    assert all(t["w"] == 0 and t["l"] == 0 and t["pf"] == 0 for t in s["teams"])
    assert {t["conference"] for t in s["teams"]} == {"East", "West"}


def test_season_labels_and_index(tmp_path):
    assert daily.season_label(2026) == "2025-26" and daily.season_label(2027) == "2026-27"
    (tmp_path / "games").mkdir()
    for date, season in (("2026-04-01", 2026), ("2026-04-02", 2026), ("2026-10-22", 2027)):
        (tmp_path / "games" / f"{date}.json").write_text(json.dumps({"season": season, "date": date, "games": []}))
    assert daily.published_seasons(tmp_path / "games") == {2026: 2, 2027: 1}
