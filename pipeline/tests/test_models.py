import numpy as np
import pandas as pd
import pytest

from ballknowledge import backtest, models


def _synthetic(n=600, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.normal(size=(n, 4))
    margin = 4 * x[:, 0] + 2 * x[:, 1] + rng.normal(scale=10, size=n)
    total = 220 + 5 * x[:, 2] + rng.normal(scale=15, size=n)
    df = pd.DataFrame(x, columns=["a", "b", "c", "d"])
    df["home_pts"] = (total + margin) / 2
    df["margin"], df["total"] = margin, total
    df["home_win"] = margin > 0
    df["season"] = np.repeat(np.arange(2010, 2010 + n // 100), 100)
    df["season_type"] = 2
    return df


def test_ensemble_fits_and_predicts_sensible_values():
    df = _synthetic()
    m = models.Ensemble(["a", "b", "c", "d"], {"logit_C": 0.1, "ridge_alpha": 10.0}).fit(df.iloc[:500])
    p = m.predict(df.iloc[500:])
    assert p.home_win_prob.between(0, 1).all() and len(p) == 100
    assert np.corrcoef(p.pred_margin, df.margin.iloc[500:])[0, 1] > 0.4
    assert abs(p.pred_total.mean() - 220) < 8


def test_ensemble_works_without_gbm_and_with_nan_inputs():
    df = _synthetic()
    df.loc[df.index[:50], "a"] = np.nan  # linear models impute, so missing inputs must not crash
    m = models.Ensemble(["a", "b", "c", "d"], {"logit_C": 0.1, "ridge_alpha": 10.0, "gbm": False}).fit(df)
    assert m.predict(df).notna().all().all()


def test_spread_convention_negative_line_means_home_favored():
    # Home projected to win by 6. Against a -3 line (home favored by 3) the home team covers; against -9 it does not.
    assert models.spread_cover_prob(6, -3) > 0.5
    assert models.spread_cover_prob(6, -9) < 0.5
    assert models.spread_cover_prob(6, -6) == pytest.approx(0.5)
    # Home is a 4-point underdog (+4) and projected to lose by only 2, so they are projected to cover.
    assert models.spread_cover_prob(-2, 4) > 0.5
    assert models.spread_cover_prob(-6, 4) < 0.5


def test_total_over_probability_and_score_projection():
    assert models.total_over_prob(230, 220) > 0.5 > models.total_over_prob(210, 220)
    home, away = models.project_score(4, 224)
    assert (home, away) == (114, 110)


def test_psi_detects_a_shift():
    rng = np.random.default_rng(1)
    a = pd.Series(rng.normal(size=2000))
    assert models.psi(a, pd.Series(rng.normal(size=500))) < 0.1
    assert models.psi(a, pd.Series(rng.normal(loc=1.5, size=500))) > 0.25


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "MODELS_DIR", tmp_path)
    return tmp_path


def test_promotion_ignores_noise_but_blocks_a_real_regression(registry):
    assert models.promote_if_better("v1", 0.6000)  # first model always becomes champion
    assert models.promote_if_better("v2", 0.6010)  # within tolerance of the best
    assert models.champion()["version"] == "v2" and models.champion()["bestLogLoss"] == pytest.approx(0.6000)
    assert not models.promote_if_better("v3", 0.6030)  # worse than best by more than the tolerance
    assert models.champion()["version"] == "v2"


def test_prune_keeps_newest_and_never_the_champion(registry):
    df = _synthetic(200)
    m = models.Ensemble(["a", "b", "c", "d"], {"logit_C": 0.1, "ridge_alpha": 10.0, "gbm": False}).fit(df)
    for v in ("20260101_000000", "20260102_000000", "20260103_000000", "20260104_000000"):
        models.save_model(m, {"x": 1}, version=v)
    models.promote_if_better("20260101_000000", 0.6)
    removed = models.prune(keep=2)
    assert removed == ["20260102_000000"]
    assert (registry / "20260101_000000").exists() and (registry / "20260104_000000").exists()
    assert models.load_model().features == ["a", "b", "c", "d"]


def test_book_win_prob_is_monotonic_in_the_spread():
    rng = np.random.default_rng(2)
    spread = rng.normal(0, 6, 1000).round(1)
    win = rng.random(1000) < 1 / (1 + np.exp(0.15 * spread))
    d = pd.DataFrame({"book_spread_home": spread, "home_win": win})
    p = backtest.book_win_prob(d)
    order = np.argsort(d.book_spread_home.to_numpy())
    assert (np.diff(p.to_numpy()[order]) <= 1e-12).all()  # more negative (home favored) means a higher win probability


def test_evaluate_reports_the_expected_keys():
    df = _synthetic(900)
    df["book_spread_home"] = -(df.margin * 0.3 + np.random.default_rng(3).normal(0, 6, len(df)))
    df["book_total"] = df.total + np.random.default_rng(4).normal(0, 12, len(df))
    df["home_win_prob"] = 1 / (1 + np.exp(-df.margin / 12))
    df["pred_margin"], df["pred_total"] = df.margin * 0.5, df.total * 0.0 + 220
    e = backtest.evaluate(df)
    for k in ("logLoss", "brier", "winnerAccuracy", "bookLogLoss", "atsWinRate", "ouWinRate", "calibration", "breakEven"):
        assert k in e
    assert e["winnerAccuracy"] > 0.5 and all(c["n"] > 0 for c in e["calibration"])
