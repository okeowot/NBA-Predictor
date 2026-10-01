"""Walk-forward backtest: each season is predicted by a model trained only on earlier seasons.

    python -m ballknowledge.backtest                      # backtest 2015-2026, print report
    python -m ballknowledge.backtest --without fg3        # ablation: drop features whose name matches a regex
    python -m ballknowledge.backtest --register           # backtest, train the final model, promote if not worse

Seasons are named by ending year, so 2015 is 2014-15 and 2026 is 2025-26.
"""

from __future__ import annotations

import argparse
import json
import re

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss

from . import data, features, models

FIRST_TEST, LAST_TEST = 2015, 2026
CAL_EDGES = [0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0000001]
BREAK_EVEN = 0.524  # win rate needed at -110
REGULAR, POSTSEASON = 2, (3, 5)


def load_frame(rebuild: bool = False, availability: str = "box") -> pd.DataFrame:
    path = data.PROCESSED_DIR / ("features.parquet" if availability == "box" else f"features_{availability}.parquet")
    if rebuild or not path.exists():
        features.main(["build", "--availability", availability])
    return pd.read_parquet(path)


def walk_forward(df: pd.DataFrame, cols: list[str], params=None, seasons=range(FIRST_TEST, LAST_TEST + 1)) -> pd.DataFrame:
    """Out-of-sample predictions for every completed game in `seasons`."""
    out = []
    done = df[df.home_pts.notna()]
    for s in seasons:
        train, test = done[done.season < s], done[done.season == s]
        if test.empty:
            continue
        m = models.Ensemble(cols, params or dict(models.DEFAULT_PARAMS)).fit(train)
        out.append(test.join(m.predict(test)))
    return pd.concat(out)


def book_win_prob(d: pd.DataFrame) -> pd.Series:
    """Home win probability implied by the closing spread. We only have spreads (no moneylines) for the historical
    lines, so the spread is mapped to a probability with a one-variable logistic fit on the games that have lines.
    That fit sees the same games it is scored on, which flatters the book very slightly (two parameters, 7,000+ games)."""
    ok = d.book_spread_home.notna()
    p = pd.Series(np.nan, index=d.index)
    if ok.sum() > 200:
        lr = LogisticRegression(C=1e6).fit(-d.loc[ok, ["book_spread_home"]], d.loc[ok, "home_win"].astype(int))
        p[ok] = lr.predict_proba(-d.loc[ok, ["book_spread_home"]])[:, 1]
    return p


def evaluate(pred: pd.DataFrame) -> dict:
    d = pred.copy()
    y = d.home_win.astype(int)
    p = d.home_win_prob.clip(1e-4, 1 - 1e-4)
    res = {
        "games": int(len(d)),
        "logLoss": float(log_loss(y, p)),
        "brier": float(brier_score_loss(y, p)),
        "winnerAccuracy": float(((p > 0.5) == (y == 1)).mean()),
        "marginRmse": float(np.sqrt(((d.margin - d.pred_margin) ** 2).mean())),
        "totalRmse": float(np.sqrt(((d.total - d.pred_total) ** 2).mean())),
    }

    b = d[d.book_spread_home.notna()]
    res["bookGames"] = int(len(b))
    if len(b) > 200:
        bp = book_win_prob(d)
        have = bp.notna()
        yb = y[have]
        res["bookLogLoss"] = float(log_loss(yb, bp[have].clip(1e-4, 1 - 1e-4)))
        res["modelLogLossOnBookGames"] = float(log_loss(yb, p[have]))
        res["bookWinnerAccuracy"] = float(((bp[have] > 0.5) == (yb == 1)).mean())
        res["modelAccuracyOnBookGames"] = float(((p[have] > 0.5) == (yb == 1)).mean())
        res["bookSpreadRmse"] = float(np.sqrt(((b.margin + b.book_spread_home) ** 2).mean()))
        res["modelSpreadRmseOnBookGames"] = float(np.sqrt(((b.margin - b.pred_margin) ** 2).mean()))
        cover = models.spread_cover_prob(b.pred_margin, b.book_spread_home) > 0.5
        diff = b.margin + b.book_spread_home  # > 0 means the home side covered
        dec = diff != 0
        res["atsWinRate"] = float((cover[dec] == (diff[dec] > 0)).mean())
        res["atsGames"] = int(dec.sum())
    t = d[d.book_total.notna()]
    if len(t) > 200:
        res["bookTotalRmse"] = float(np.sqrt(((t.total - t.book_total) ** 2).mean()))
        res["modelTotalRmseOnBookGames"] = float(np.sqrt(((t.total - t.pred_total) ** 2).mean()))
        over = models.total_over_prob(t.pred_total, t.book_total) > 0.5
        diff = t.total - t.book_total
        dec = diff != 0
        res["ouWinRate"] = float((over[dec] == (diff[dec] > 0)).mean())
        res["ouGames"] = int(dec.sum())
    res["breakEven"] = BREAK_EVEN

    d["bin"] = pd.cut(d.home_win_prob, CAL_EDGES, right=False)
    res["calibration"] = [
        {"bin": f"{iv.left:.1f}-{min(iv.right, 1.0):.1f}", "predicted": float(g.home_win_prob.mean()), "actual": float(g.home_win.mean()), "n": int(len(g))}
        for iv, g in d.groupby("bin", observed=True)
    ]
    return res


def by_season(pred: pd.DataFrame) -> list[dict]:
    rows = []
    for s, g in pred.groupby("season"):
        e = evaluate(g)
        rows.append({"season": int(s), **{k: e[k] for k in ("games", "logLoss", "winnerAccuracy", "bookWinnerAccuracy", "atsWinRate") if k in e}})
    return rows


def tune(df: pd.DataFrame, cols: list[str]) -> dict:
    """Pick the linear-model strengths using only pre-2015 folds so the 2015+ test stays untouched."""
    best, best_ll = None, 9.0
    for C in (0.003, 0.01, 0.03, 0.1):
        for alpha in (100.0, 300.0, 1000.0, 3000.0, 10000.0):
            params = {"logit_C": C, "ridge_alpha": alpha, "gbm": False}
            ll = evaluate(walk_forward(df, cols, params, seasons=range(2011, 2015)))["logLoss"]
            if ll < best_ll:
                best, best_ll = params, ll
    print(f"tuned linear params: {best}")
    return {k: v for k, v in best.items() if k != "gbm"}


GBM_CHOICES = {
    "small": dict(n_estimators=350, learning_rate=0.02, num_leaves=8, min_child_samples=60),
    "slow": dict(n_estimators=600, learning_rate=0.01, num_leaves=6, min_child_samples=100),
    "wide": dict(n_estimators=300, learning_rate=0.02, num_leaves=16, min_child_samples=100),
}


def tune_gbm(df: pd.DataFrame, cols: list[str], params: dict) -> dict:
    """Choose the tree settings on pre-2015 folds only."""
    best, best_ll = "small", 9.0
    for name, g in GBM_CHOICES.items():
        ll = evaluate(walk_forward(df, cols, {**params, "gbm_params": g}, seasons=range(2011, 2015)))["logLoss"]
        print(f"  gbm {name}: logloss {ll:.4f}")
        if ll < best_ll:
            best, best_ll = name, ll
    return {**params, "gbm_params": GBM_CHOICES[best], "gbm_choice": best}


def drift_check(done: pd.DataFrame, cols: list[str]) -> dict:
    """PSI of the newest 300 regular-season games against the same stretch of the season in the previous five seasons.
    Comparing like with like matters: late in a season (or in the playoffs) games played and team ratings are
    naturally different from the season as a whole, which would flag nearly every feature."""
    reg = done[done.season_type == REGULAR].sort_values("tipoff")
    recent = reg.tail(300)
    lo, hi = recent.season_day.min(), recent.season_day.max()
    last = int(recent.season.iloc[-1])
    ref = reg[reg.season.between(last - 5, last - 1) & reg.season_day.between(lo, hi)]
    return models.drift_report(ref, recent, cols)


def _brief(name: str, e: dict) -> str:
    return (
        f"{name:14s} logloss {e['logLoss']:.4f}  acc {e['winnerAccuracy']:.3f}  margin RMSE {e['marginRmse']:.2f}  total RMSE {e['totalRmse']:.2f}"
        f"  ATS {e.get('atsWinRate', float('nan')):.3f}  O/U {e.get('ouWinRate', float('nan')):.3f}"
    )


def select(df: pd.DataFrame, without: str | None) -> list[str]:
    cols = features.feature_names(df)
    if without:
        rx = re.compile(without)
        cols = [c for c in cols if not rx.search(c)]
    return cols


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--register", action="store_true")
    ap.add_argument("--availability", choices=["box", "report"], default="box", help="box: everyone who played counts as available (hindsight); report: only what an injury report could know")
    ap.add_argument("--rebuild", action="store_true", help="rebuild the feature table first")
    ap.add_argument("--without", help="regex; drop feature columns whose name matches (ablation)")
    ap.add_argument("--linear", action="store_true", help="linear models only (fast, for ablations)")
    ap.add_argument("--skip-tune", action="store_true")
    args = ap.parse_args()

    df = load_frame(args.rebuild, args.availability)
    cols = select(df, args.without)
    params = dict(models.DEFAULT_PARAMS) if args.skip_tune else tune(df, cols)
    if args.linear:
        params["gbm"] = False
    elif not args.skip_tune:
        params = tune_gbm(df, cols, params)
    pred = walk_forward(df, cols, params)
    reg, post = pred[pred.season_type == REGULAR], pred[pred.season_type.isin(POSTSEASON)]
    e = evaluate(reg)
    print(_brief(f"regular({len(cols)})", e))
    print(_brief("postseason", evaluate(post)))
    print(json.dumps({k: v for k, v in e.items() if k != "calibration"}, indent=1))
    for c in e["calibration"]:
        print(f"  {c['bin']}  predicted {c['predicted']:.3f}  actual {c['actual']:.3f}  n={c['n']}")

    if args.register:
        done = df[df.home_pts.notna()]
        final = models.Ensemble(cols, params).fit(done)
        meta = {
            "trainedOnGames": final.train_games,
            "featureCount": len(cols),
            "features": cols,
            "params": {k: v for k, v in params.items()},
            "backtest": {"seasons": f"{FIRST_TEST}-{LAST_TEST}", "scope": "regular season", **e, "bySeason": by_season(reg), "postseason": evaluate(post)},
            "drift": drift_check(done, cols),
        }
        version = models.save_model(final, meta)
        promoted = models.promote_if_better(version, e["logLoss"])
        models.prune(keep=3)
        print(f"registered {version}, champion={'YES' if promoted else 'no (existing model is better)'}")


if __name__ == "__main__":
    main()
