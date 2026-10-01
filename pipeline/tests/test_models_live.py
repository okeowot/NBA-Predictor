"""Checks on the registered champion (the phase 3 gate). Needs the committed models/ folder and the cached feature table."""

import numpy as np
import pytest

from ballknowledge import backtest, models

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def champion_meta():
    champ = models.champion()
    assert champ, "no champion registered"
    import json

    return json.loads((models.MODELS_DIR / champ["version"] / "meta.json").read_text())


def test_champion_backtest_meets_the_honest_targets(champion_meta):
    b = champion_meta["backtest"]
    assert b["seasons"] == "2015-2026" and b["games"] > 14_000
    assert 0.60 <= b["logLoss"] <= 0.62  # plan target: about 0.59-0.62; much better would mean leakage
    assert 0.65 <= b["winnerAccuracy"] <= 0.69
    assert b["atsWinRate"] < 0.524  # no betting edge is claimed or expected
    # Compare on the same games (the book only has lines since 2020): the market is still a little better.
    gap = b["modelLogLossOnBookGames"] - b["bookLogLoss"]
    assert 0 < gap < 0.02, gap


def test_calibration_is_close_to_the_diagonal(champion_meta):
    for c in champion_meta["backtest"]["calibration"]:
        if c["n"] >= 300:
            assert abs(c["predicted"] - c["actual"]) < 0.035, c


def test_champion_never_uses_book_columns_and_keeps_three_point_features(champion_meta):
    feats = champion_meta["features"]
    assert not any(f.startswith("book_") for f in feats)
    assert any("fg3p" in f for f in feats) and any("fg3r" in f for f in feats)


def test_champion_loads_and_predicts_finished_and_upcoming_games():
    df = backtest.load_frame(False, "report")
    m = models.load_model()
    played = df[df.home_pts.notna()].tail(500)
    p = m.predict(played)
    assert p.home_win_prob.between(0.01, 0.99).all()
    assert ((p.home_win_prob > 0.5) == played.home_win).mean() > 0.6
    assert p.pred_total.between(180, 270).all()
    up = df[df.home_pts.isna()].head(50)  # features can be empty for games far ahead; the model must still answer
    pu = m.predict(up)
    assert pu.notna().all().all() and pu.home_win_prob.between(0, 1).all()
