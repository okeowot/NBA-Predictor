"""Ensemble models, spread/total pick math, drift check and a versioned model registry.

Three learners are averaged for each target: a regularized linear model (logistic or ridge) and a gradient-boosted
tree (LightGBM). Win probability, projected margin and projected total are separate models. Spread and total picks
compare the projections to the book line with a normal error model.

Spread convention: `book_spread_home` is the home team's line, so -4.5 means the home team is favored by 4.5. The home
team covers when margin + line > 0.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from dataclasses import dataclass, field
from math import erf, sqrt
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

MODELS_DIR = Path(__file__).resolve().parents[2] / "models"

# Std-dev of NBA result-vs-projection error, used to turn a projection into a cover probability.
# Measured from the walk-forward backtest (see NBA_PLAN.md phase 3).
SIGMA_MARGIN = 13.1  # backtest RMSE of the projected margin, 2015-2026 regular season
SIGMA_TOTAL = 18.6  # backtest RMSE of the projected total

DEFAULT_PARAMS = {"logit_C": 0.03, "ridge_alpha": 1000.0}

_GBM = dict(
    n_estimators=350, learning_rate=0.02, num_leaves=8, min_child_samples=60,
    subsample=0.8, subsample_freq=1, colsample_bytree=0.6, reg_lambda=8.0,
    random_state=0, deterministic=True, force_row_wise=True, verbose=-1, n_jobs=4,
)


def _norm_cdf(z):
    return 0.5 * (1.0 + np.vectorize(erf)(np.asarray(z, dtype=float) / sqrt(2.0)))


def _linear(model):
    return make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), model)


@dataclass
class Ensemble:
    features: list[str]
    params: dict = field(default_factory=lambda: dict(DEFAULT_PARAMS))

    def fit(self, df: pd.DataFrame) -> "Ensemble":
        d = df[df.home_pts.notna()]
        X = d[self.features]
        y = d.home_win.astype(int)  # the NBA has no ties
        gbm = {**_GBM, **self.params.get("gbm_params", {})}
        self.win_lin = _linear(LogisticRegression(C=self.params["logit_C"], max_iter=2000)).fit(X, y)
        self.use_gbm = self.params.get("gbm", True)  # tuning runs linear-only for speed
        if self.use_gbm:
            self.win_gbm = LGBMClassifier(**gbm).fit(X, y)
            self.margin_gbm = LGBMRegressor(**gbm).fit(X, d.margin)
            self.total_gbm = LGBMRegressor(**gbm).fit(X, d.total)
        self.margin_lin = _linear(Ridge(alpha=self.params["ridge_alpha"])).fit(X, d.margin)
        self.total_lin = _linear(Ridge(alpha=self.params["ridge_alpha"])).fit(X, d.total)
        self.train_games = int(len(d))
        self.train_stats = d[self.features].describe(percentiles=[]).T[["mean", "std"]].to_dict("index")
        return self

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        X = df[self.features].astype(float)  # all-empty columns (early season, no player history yet) arrive as object dtype
        p, m, t = self.win_lin.predict_proba(X)[:, 1], self.margin_lin.predict(X), self.total_lin.predict(X)
        if self.use_gbm:
            p, m, t = (p + self.win_gbm.predict_proba(X)[:, 1]) / 2, (m + self.margin_gbm.predict(X)) / 2, (t + self.total_gbm.predict(X)) / 2
        return pd.DataFrame({"home_win_prob": p, "pred_margin": m, "pred_total": t}, index=df.index)


def spread_cover_prob(pred_margin, book_spread_home):
    """Probability the home team covers the book line (book_spread_home: negative = home favored)."""
    return _norm_cdf((np.asarray(pred_margin) + np.asarray(book_spread_home)) / SIGMA_MARGIN)


def total_over_prob(pred_total, book_total):
    """Probability the game goes over the book total."""
    return _norm_cdf((np.asarray(pred_total) - np.asarray(book_total)) / SIGMA_TOTAL)


def project_score(pred_margin, pred_total):
    home = (np.asarray(pred_total) + np.asarray(pred_margin)) / 2
    away = (np.asarray(pred_total) - np.asarray(pred_margin)) / 2
    return home, away


# ---------------------------------------------------------------------------------------------------- drift


def psi(train: pd.Series, current: pd.Series, bins: int = 10) -> float:
    """Population Stability Index of `current` against the `train` distribution."""
    train, current = train.dropna(), current.dropna()
    if len(train) < 50 or len(current) < 20:
        return float("nan")
    edges = np.unique(np.quantile(train, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(train, edges)[0] / len(train)
    b = np.histogram(current, edges)[0] / len(current)
    a, b = np.clip(a, 1e-4, None), np.clip(b, 1e-4, None)
    return float(np.sum((b - a) * np.log(b / a)))


def drift_report(train: pd.DataFrame, current: pd.DataFrame, features: list[str], threshold: float = 0.25) -> dict:
    vals = {f: psi(train[f], current[f]) for f in features}
    finite = {k: v for k, v in vals.items() if not np.isnan(v)}
    return {
        "psiMax": max(finite.values()) if finite else None,
        "flagged": sorted(k for k, v in finite.items() if v > threshold),
    }


# ---------------------------------------------------------------------------------------------------- registry


def new_version() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M%S")


def champion() -> dict | None:
    p = MODELS_DIR / "champion.json"
    return json.loads(p.read_text()) if p.exists() else None


def save_model(model: Ensemble, meta: dict, version: str | None = None) -> str:
    version = version or new_version()
    d = MODELS_DIR / version
    d.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, d / "model.joblib")
    (d / "meta.json").write_text(json.dumps({**meta, "version": version}, indent=2))
    return version


def load_model(version: str | None = None) -> Ensemble:
    version = version or (champion() or {}).get("version")
    if not version:
        raise FileNotFoundError("no champion model registered; run `python -m ballknowledge.backtest --register`")
    return joblib.load(MODELS_DIR / version / "model.joblib")


PROMOTION_TOLERANCE = 0.0015  # log loss; comfortably above platform/rounding noise, below a real regression


def promote_if_better(version: str, log_loss: float, tolerance: float = PROMOTION_TOLERANCE) -> bool:
    """Guard against regressions, not noise.

    The backtest window is fixed, so a model retrained on newer games scores almost exactly the same as the champion;
    float differences between machines alone move it by a few ten-thousandths. Requiring a strictly lower number
    would freeze the live model forever. Instead a new model is promoted unless its backtest log loss is worse than
    the *best ever recorded* by more than `tolerance`. Comparing to the best (not the last champion) stops small
    allowed dips from accumulating."""
    cur = champion()
    best = min(cur.get("bestLogLoss", cur["logLoss"]), cur["logLoss"]) if cur else log_loss
    if cur and log_loss > best + tolerance:
        return False
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    (MODELS_DIR / "champion.json").write_text(json.dumps({"version": version, "logLoss": log_loss, "bestLogLoss": min(best, log_loss)}, indent=2))
    return True


def prune(keep: int = 3) -> list[str]:
    """Delete all but the newest `keep` model versions (never the champion). Returns removed names."""
    if not MODELS_DIR.exists():
        return []
    champ = (champion() or {}).get("version")
    # `props` also holds a model.joblib but is not a game-model version.
    versions = sorted(d.name for d in MODELS_DIR.iterdir() if d.is_dir() and d.name != "props" and (d / "model.joblib").exists())
    stale = [v for v in versions[:-keep] if v != champ]
    for v in stale:
        shutil.rmtree(MODELS_DIR / v)
    return stale
