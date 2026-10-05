"""The phase 4 gate: a dry run over a past week reproduces the grades, and a rerun leaves frozen picks alone.
Needs the cached data and the committed champion. Run with `pytest -m live`."""

import json

import pandas as pd
import pytest

from ballknowledge import daily, data, models

pytestmark = pytest.mark.live

START, END = "2026-01-12", "2026-01-18"


@pytest.fixture(scope="module")
def replay(tmp_path_factory):
    out = tmp_path_factory.mktemp("web_data")
    counts = daily.backfill(START, END, out_dir=out, model_for=lambda season: models.load_model())
    return out, counts


def _docs(out):
    return {f.stem: json.loads(f.read_text()) for f in sorted((out / "games").glob("*.json"))}


def test_backfill_writes_a_valid_file_for_every_game_day(replay):
    out, counts = replay
    docs = _docs(out)
    games = data.read_processed("games")
    expected = games[(games.date >= START) & (games.date <= END) & games.season_type.isin([2, 3, 5])]
    assert set(docs) == set(expected.date) and counts["games"] == len(expected)
    for d, doc in docs.items():
        daily.validate_games_doc(doc)
        assert all(g["prediction"]["backfill"] and g["status"] == "final" for g in doc["games"])


def test_grades_match_an_independent_calculation_from_the_history(replay):
    out, _ = replay
    games = data.read_processed("games").set_index("id")
    checked = 0
    for doc in _docs(out).values():
        for g in doc["games"]:
            row, pred, res = games.loc[g["id"]], g["prediction"], g["result"]
            assert res["score"] == {"away": int(row.away_pts), "home": int(row.home_pts)}
            assert res["grades"]["winner"] == ("hit" if (pred["homeWinProb"] >= 0.5) == bool(row.home_win) else "miss")
            sp = pred["spread"]
            if sp:
                margin_for_pick = row.margin if sp["pick"] == row.home else -row.margin
                d = margin_for_pick + sp["line"]
                assert res["grades"]["spread"] == ("push" if d == 0 else "hit" if d > 0 else "miss")
                assert sp["line"] == (row.book_spread_home if sp["pick"] == row.home else -row.book_spread_home)
            tot = pred["total"]
            if tot:
                over = row.total > tot["line"]
                want = "push" if row.total == tot["line"] else "hit" if over == (tot["pick"] == "over") else "miss"
                assert res["grades"]["total"] == want
            checked += 1
    assert checked > 30


def test_record_json_counts_the_same_grades(replay):
    out, _ = replay
    record = json.loads((out / "seasons" / "2026" / "record.json").read_text())
    winners = {"hit": 0, "miss": 0, "push": 0}
    for doc in _docs(out).values():
        for g in doc["games"]:
            if g["seasonType"] == "regular":
                winners[g["result"]["grades"]["winner"]] += 1
    assert record["overall"]["winner"] == winners and record["backfilledGames"] == sum(len(d["games"]) for d in _docs(out).values())
    assert (out / "model.json").exists() and (out / "meta.json").exists() and (out / "seasons" / "2026" / "standings.json").exists()
    idx = json.loads((out / "seasons.json").read_text())
    assert idx["current"] == 2027 and {x["season"] for x in idx["seasons"]} == {2026, 2027}  # the replayed season is listed beside the current one


def test_rerun_does_not_change_picks_and_never_overwrites_a_live_prediction(replay):
    out, _ = replay
    before = _docs(out)

    # Pretend one game had a real live prediction frozen before tip-off.
    date = sorted(before)[0]
    path = out / "games" / f"{date}.json"
    doc = json.loads(path.read_text())
    live = {**doc["games"][0]["prediction"], "modelVersion": "20260112_120000", "homeWinProb": 0.5}
    live.pop("backfill")
    doc["games"][0]["prediction"] = live
    path.write_text(json.dumps(doc))

    daily.backfill(START, END, out_dir=out, model_for=lambda season: models.load_model())
    after = _docs(out)
    assert after[date]["games"][0]["prediction"] == live  # the live pick survived the replay
    for d in before:
        for a, b in zip(before[d]["games"], after[d]["games"]):
            if (d, a["id"]) != (date, doc["games"][0]["id"]):
                assert a["prediction"] == b["prediction"] and a["result"]["score"] == b["result"]["score"]


def test_replayed_picks_are_sensible_against_the_actual_results(replay):
    out, _ = replay
    grades = [g["result"]["grades"]["winner"] for doc in _docs(out).values() for g in doc["games"]]
    rate = grades.count("hit") / len(grades)
    assert 0.5 < rate < 0.85, rate  # one week is noisy; this only catches a broken pipeline
