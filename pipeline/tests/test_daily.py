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
