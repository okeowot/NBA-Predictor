"""Roster-based prop candidates, rookie position averages and their grading."""

import numpy as np
import pandas as pd
import pytest

from ballknowledge import props
from ballknowledge.espn import ESPNError, parse_roster


class _Const:
    def __init__(self, v):
        self.v = v

    def predict(self, X):
        return np.full(len(X), self.v)


def _roster():
    return [
        {"team": "NY", "playerId": "espn:1", "player": "Out Guy", "position": "G", "experience": 5, "salary": 20e6},
        {"team": "NY", "playerId": "espn:2", "player": "Questionable Guy", "position": "F", "experience": 5, "salary": 10e6},
        {"team": "NY", "playerId": "espn:3", "player": "Doubtful Guy", "position": "C", "experience": 5, "salary": 8e6},
        {"team": "NY", "playerId": "espn:4", "player": "Rookie", "position": "G", "experience": 0, "salary": 4e6},
        {"team": "BOS", "playerId": "espn:5", "player": "Visitor", "position": "F", "experience": 2, "salary": 5e6},
        {"team": "LAL", "playerId": "espn:6", "player": "Not Playing Tonight", "position": "F", "experience": 2, "salary": 5e6},
    ]


def test_roster_rows_cover_both_teams_and_drop_players_the_report_makes_unlikely_to_play():
    inj = [{"playerId": "espn:1", "status": "Out"}, {"playerId": "espn:2", "status": "Questionable"}, {"playerId": "espn:3", "status": "Doubtful"}]
    slate = [{"gameId": "g9", "home": "NY", "away": "BOS", "tipoff": "2026-10-22T23:00Z", "date": "2026-10-22", "season": 2027}]
    up = props.roster_rows(_roster(), inj, slate)
    assert set(up.athlete_id) == {"2", "4", "5"}  # Out and Doubtful drop; Questionable (50%) stays; LAL is not in this game
    assert set(up.name) == {"Questionable Guy", "Rookie", "Visitor"} and set(up.game_id) == {"g9"}
    assert up.set_index("athlete_id").loc["4", "salary"] == 4e6 and (up.season == 2027).all()


def test_position_groups():
    got = [props.position_group(x) for x in ("PG", "SG", "G", "GF", "SF", "PF", "F", "C", "FC", None)]
    assert got == ["G", "G", "G", "G", "F", "F", "F", "C", "F", "F"]


def _career_pg(suffix="", shift=0):
    """Two debuting players (a guard and a center) with six games each, plus a veteran who debuted before the data window."""
    rows = []
    for aid, pos, debut, base in (("g1", "PG", 2010, 12.0), ("c1", "C", 2010, 8.0), ("old", "SF", 2002, 30.0)):
        for i in range(6):
            rows.append(
                {"athlete_id": aid + suffix, "athlete_display_name": aid, "athlete_position_abbreviation": pos, "game_id": f"{aid}{i}{suffix}",
                 "season": (debut if debut > 2002 else debut) + shift + i // 3, "tipoff": pd.Timestamp("2010-01-01T00:00Z") + pd.Timedelta(days=i),
                 "did_not_play": False, "minutes": 20.0 + i, "points": base + i, "rebounds": 3.0, "assists": 2.0}
            )
    return pd.DataFrame(rows)


def test_rookie_priors_use_only_first_games_of_players_who_debuted_in_the_data():
    pri = props.rookie_priors(_career_pg())
    assert set(pri) == {"G", "C"}  # the 2002 veteran is not a rookie
    # Guard: first 5 games (points 12..16, minutes 20..24). The sixth game is excluded.
    assert pri["G"]["pts"] == pytest.approx(14.0) and pri["G"]["min"] == pytest.approx(22.0) and pri["G"]["n"] == 5
    assert pri["C"]["pts"] == pytest.approx(10.0)
    assert props.rookie_priors(_career_pg(), before_season=2010) == {}  # only earlier seasons count


def test_evaluate_rookie_prior_returns_errors_and_tolerances():
    pg = pd.concat([_career_pg(f"_{k}", shift=8 * k) for k in range(3)])
    ev = props.evaluate_rookie_prior(pg, seasons=range(2018, 2030))
    assert ev["n"] > 0 and set(ev["mae"]) == {"min", "pts", "reb", "ast", "pra"} and all(0 <= v <= 1 for v in ev["reachRate"].values())


def _fut_vets(n, team="NY"):
    return pd.DataFrame(
        {"game_id": "g9", "team": team, "athlete_id": [str(i) for i in range(n)], "name": [f"P{i}" for i in range(n)], "position": "G",
         "ew_minutes": list(np.linspace(34, 16, n)) if n > 1 else [30.0] * n, "n_prior": 40.0, "salary": 10e6}
    )


def _fut(n_vets, n_new, team="NY"):
    new = pd.DataFrame(
        {"game_id": "g9", "team": team, "athlete_id": [f"n{i}" for i in range(n_new)], "name": [f"Rookie{i}" for i in range(n_new)],
         "position": ["G", "C", "F", "G", "C"][:n_new], "ew_minutes": np.nan, "n_prior": 0.0, "salary": [5e6 - i * 1e6 for i in range(n_new)]}
    )
    return pd.concat([_fut_vets(n_vets, team), new], ignore_index=True)


PRIORS = {
    "G": {"min": 20.0, "pts": 8.0, "reb": 2.0, "ast": 2.5, "n": 100},
    "C": {"min": 18.0, "pts": 6.0, "reb": 4.0, "ast": 1.0, "n": 50},
    "F": {"min": 19.0, "pts": 7.0, "reb": 3.0, "ast": 1.5, "n": 80},
}
FITTED = {"pts": _Const(20.0), "reb": _Const(6.0), "ast": _Const(5.0), "min": _Const(31.0), "fg3m": _Const(2.0)}
PUBLISHED = ["min", "pts", "reb", "ast", "pra"]


def test_a_full_rotation_gets_no_rookies():
    rows = props.project_players(_fut(6, 2), FITTED, PUBLISHED, priors=PRIORS)
    assert {r["basis"] for r in rows} == {"model"} and len({r["playerId"] for r in rows}) == props.TOP_K


def test_open_slots_are_filled_by_lesser_veterans_then_rookies_by_salary():
    fut = pd.concat([_fut(3, 3), _fut_vets(1).assign(athlete_id="bench", name="Bench Vet", ew_minutes=10.0)], ignore_index=True)
    rows = props.project_players(fut, FITTED, PUBLISHED, priors=PRIORS)
    by = {}
    for r in rows:
        by.setdefault(r["player"], r)
    assert len(by) == props.TOP_K  # 3 proven players, 1 veteran under the cutoff, 1 rookie
    assert by["Bench Vet"]["basis"] == "model"  # first fill: a veteran who still plays, projected by the model
    assert by["Rookie0"]["basis"] == "position average" and "Rookie1" not in by  # then the highest-paid rookie only
    r0 = {r["stat"]: r["projection"] for r in rows if r["player"] == "Rookie0"}
    assert r0 == {"min": 20.0, "pts": 8.0, "reb": 2.0, "ast": 2.5, "pra": 12.5}  # position average for a guard; PRA is the sum


def test_rookies_are_not_added_without_priors_and_unpublished_stats_stay_out():
    assert {r["basis"] for r in props.project_players(_fut(2, 3), FITTED, PUBLISHED)} == {"model"}  # no priors: model players only
    rows = props.project_players(_fut(2, 3), FITTED, ["pts"], priors=PRIORS)
    assert {r["stat"] for r in rows} == {"pts"}


def test_rookie_rows_are_marked_in_the_doc_and_graded_by_the_same_rule():
    rows = props.project_players(_fut(3, 2), FITTED, PUBLISHED, priors=PRIORS)
    doc = props.build_props_doc("x", rows, "v1", "t")
    assert {p["basis"] for p in doc["props"]} == {"model", "position average"}
    assert "tolerance" not in doc and "toleranceNew" not in doc  # one rule for everyone: hit when the actual reaches the projection
    rookie = next(p for p in doc["props"] if p["basis"] == "position average" and p["stat"] == "pts")
    assert props.grade_prop(rookie, rookie["projection"]) [1] == "hit" and props.grade_prop(rookie, rookie["projection"] - 0.1)[1] == "miss"


def test_parse_roster_reads_position_experience_and_salary():
    doc = {
        "team": {"abbreviation": "BOS"},
        "athletes": [
            {"id": "1", "displayName": "Vet", "position": {"abbreviation": "F"}, "experience": {"years": 9}, "contract": {"salary": 30000000}},
            {"id": "2", "displayName": "Rookie", "position": {"abbreviation": "G"}, "experience": {"years": 0}, "contracts": [{"salary": 4000000}]},
            {"id": "3", "displayName": "No Contract"},
        ],
    }
    r = parse_roster(doc)
    assert r[0] == {"team": "BOS", "playerId": "espn:1", "player": "Vet", "position": "F", "experience": 9, "salary": 30000000.0}
    assert r[1]["salary"] == 4000000.0 and r[1]["experience"] == 0 and r[2]["salary"] == 0.0 and r[2]["position"] is None
    with pytest.raises(ESPNError):
        parse_roster({"athletes": []})
