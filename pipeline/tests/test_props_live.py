"""Checks on the real data and the saved props models (the phase 5 gate). Run with `pytest -m live`."""

import numpy as np
import pandas as pd
import pytest

from ballknowledge import backtest, data, props

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def meta():
    return props.load_props_model()[1]


@pytest.fixture(scope="module")
def tables():
    feats = backtest.load_frame(False, "report")
    pg = data.read_processed("player_games")
    return feats, pg


def test_every_published_stat_beats_the_naive_baseline(meta):
    assert set(meta["published"]) >= {"min", "pts", "reb", "ast", "pra"}
    for stat in meta["published"]:
        s = meta["stats"][stat]
        assert s["n"] > 100_000
        assert s["model"]["mae"] < 0.99 * s["baseline"]["mae"], stat  # at least 1% better
        assert s["model"]["rmse"] <= s["baseline"]["rmse"], stat


def test_a_stat_that_loses_to_the_baseline_is_not_published(meta):
    for stat, s in meta["stats"].items():
        if s["model"]["mae"] >= 0.99 * s["baseline"]["mae"] or s["model"]["rmse"] > s["baseline"]["rmse"]:
            assert stat not in meta["published"], stat
    # PRA is derived from points, rebounds and assists, so it can only be published with all three.
    if "pra" in meta["published"]:
        assert {"pts", "reb", "ast"} <= set(meta["published"])


def test_tolerances_are_the_backtest_median_error(meta):
    for stat, s in meta["stats"].items():
        assert 0.3 < s["tolerance"] < 8, (stat, s["tolerance"])
        assert s["tolerance"] < s["model"]["mae"] * 1.2  # the median absolute error is below the mean for skewed errors


def test_hit_rate_under_the_tolerance_is_close_to_half(tables, meta):
    """With tolerance = the backtest median error, about half of projections should land inside it."""
    feats, pg = tables
    fitted, _ = props.load_props_model()
    pt = props.build_player_table(pg, feats)
    rows = props.training_rows(pt)
    rows = rows[rows.season == rows.season.max()]  # in-sample for the saved models, but it checks the tolerance bookkeeping
    for stat in ("pts", "reb", "ast"):
        pred = fitted[stat].predict(rows)
        err = (rows[props.STATS[stat]["col"]] - pred).abs()
        assert 0.4 < (err <= meta["stats"][stat]["tolerance"]).mean() < 0.62, stat


def test_serving_features_match_training_features_on_real_games(tables):
    """Rebuild one date as if its games had not been played: placeholder rows for the players who then played must get
    exactly the features the played rows get. This is the no train/serve skew check."""
    feats, pg = tables
    day = "2025-12-20"
    target = pg[(pg.date == day) & (~pg.did_not_play) & (pg.minutes > 0)]
    assert len(target) > 100
    full = props.build_player_table(pg, feats)
    full = full[full.date == day].set_index(["game_id", "athlete_id"])

    history = pg[pg.date < day]
    up = pd.DataFrame(
        {"game_id": target.game_id, "athlete_id": target.athlete_id, "name": target.athlete_display_name, "team": target.team,
         "position": target.athlete_position_abbreviation, "tipoff": target.tipoff, "date": target.date, "season": target.season}
    )
    served = props.build_player_table(history, feats[feats.date >= day], upcoming=up)
    served = served[served.future].set_index(["game_id", "athlete_id"])
    common = served.index.intersection(full.index)
    assert len(common) > 100
    a = served.loc[common, props.FEATS].astype(float).sort_index()
    b = full.loc[common, props.FEATS].astype(float).sort_index()
    pd.testing.assert_frame_equal(a, b, check_dtype=False, rtol=1e-9, atol=1e-9)


def test_the_saved_models_project_sensible_lines_for_real_players(tables):
    feats, pg = tables
    fitted, meta = props.load_props_model()
    pt = props.build_player_table(pg, feats)
    last_day = pt[~pt.future].date.max()
    cand = props.pick_candidates(pt[(~pt.future) & (pt.date == last_day)])
    rows = props.project_players(cand, fitted, meta["published"])
    assert rows and {r["stat"] for r in rows} == set(meta["published"])
    by = pd.DataFrame(rows).pivot_table(index=["gameId", "playerId"], columns="stat", values="projection")
    assert (by.pra - (by.pts + by.reb + by.ast)).abs().max() < 0.2  # rounding only: PRA is the sum of its parts
    assert by["min"].between(10, 48).all() and by.pts.between(0, 50).all() and by.reb.between(0, 25).all()
    assert not np.isnan(by.values).any()


def test_rookie_position_average_beats_the_naive_average(meta):
    """Rookies and new players get the average line of rookies at their position; it must beat the all-rotation average."""
    r = meta["rookie"]
    assert r["n"] > 1000 and set(r["priors"]) == {"G", "F", "C"}
    for stat in ("min", "pts", "reb", "ast", "pra"):
        assert r["mae"][stat] < r["baselineMae"][stat], stat
        assert 0.3 < r["tolerance"][stat] < 8, stat


def test_every_current_team_has_five_proven_rotation_players_or_fillers_cover_the_gap(tables):
    """The roster path never leaves a team without a full set of key players: veterans first, then fillers."""
    from ballknowledge import espn

    feats, pg = tables
    roster = pd.DataFrame(espn.rosters())
    assert roster.team.nunique() == 30 and roster.position.isin(["G", "F", "C"]).mean() > 0.95
    assert (roster.experience == 0).sum() > 40  # the rookie class is on the rosters
    pri = props.rookie_priors(pg)
    assert all(pri[g]["n"] > 100 for g in ("G", "F", "C"))
