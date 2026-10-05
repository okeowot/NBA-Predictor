"""Player prop projections (minutes, points, rebounds, assists, threes made, and PRA), backtested against a naive baseline.

For each rotation player in a game we project a stat line from his recent play (exponentially weighted averages of his
own games), the game context (team and opponent ratings and pace, rest, home court, Elo gap) and how much of his
team's rotation is missing, which is what changes a player's usage. Every input is prior-only, so the same code builds
training rows and the placeholder rows for upcoming games (no train/serve skew).

PRA is never modeled on its own. It is the sum of the points, rebounds and assists projections, so it can never
disagree with them, and it is published only if all three parts are.

A stat is published only if its walk-forward MAE beats the naive "recent average" baseline. There are no market prop
lines involved: a prop is graded a hit when the actual lands within a stated tolerance of the projection (the backtest's
median absolute error, so about 50% is the calibrated hit rate).

    python -m ballknowledge.props --backtest        # walk-forward 2015-2026 per stat
    python -m ballknowledge.props --train           # backtest, fit and save models/props/
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import backtest as game_backtest
from . import data, models

PROPS_DIR = models.MODELS_DIR / "props"
EWMA_HL = 8  # played games; carries across seasons
FIRST_TEST, LAST_TEST = 2015, 2026

# stat -> source column and decimals shown. PRA is derived (see PRA_PARTS), never trained.
STATS: dict[str, dict] = {
    "min": dict(col="minutes", nd=1),
    "pts": dict(col="points", nd=1),
    "reb": dict(col="rebounds", nd=1),
    "ast": dict(col="assists", nd=1),
    "fg3m": dict(col="three_point_field_goals_made", nd=1),
}
PRA_PARTS = ("pts", "reb", "ast")
ALL_STATS = [*STATS, "pra"]
MIN_EW_MINUTES = 15.0  # rotation players only: expected minutes at or above this
MIN_PRIOR_GAMES = 5  # a rolling average needs some history
TOP_K = 5  # key players shown per team, ranked by expected minutes
MIN_PLAY_PROB = 0.5  # a player the injury report makes less likely than a coin flip to play gets no props

RAW = [
    "minutes", "points", "rebounds", "assists", "three_point_field_goals_made", "field_goals_attempted", "free_throws_attempted",
    "three_point_field_goals_attempted", "turnovers", "steals", "blocks", "starter",
]
SEASON_AVG = ["minutes", "points", "rebounds", "assists", "three_point_field_goals_made"]
PLAYER_FEATS = [f"ew_{c}" for c in RAW] + [f"sm_{c}" for c in SEASON_AVG] + ["n_prior", "days_since", "pos_guard", "pos_center"]
# Game-level columns from the game feature table, taken for the player's own team (t_) and the opponent (o_).
TEAM_STEMS = ["ew_ortg", "ew_drtg", "ew_pace", "ew_fg3r", "rest", "b2b", "missing_val", "top3_missing_val", "avail_val", "n_rot_missing"]
OPP_STEMS = ["ew_ortg", "ew_drtg", "ew_pace", "ew_d_fg3r", "ew_d_fg3p", "rest", "b2b"]
CTX_FEATS = [f"t_{s}" for s in TEAM_STEMS] + [f"o_{s}" for s in OPP_STEMS] + ["elo_gap", "is_home", "postseason", "season_day"]
FEATS = PLAYER_FEATS + CTX_FEATS


# ---------------------------------------------------------------------------------------------------- player table


def _context_frame(feats: pd.DataFrame) -> pd.DataFrame:
    need = ["game_id", "elo_diff", "postseason", "season_day"]
    for s in TEAM_STEMS + OPP_STEMS:
        need += [f"home_{s}", f"away_{s}"]
    return feats[list(dict.fromkeys(need))]


def _ewm_by_player(x: pd.Series, aid: pd.Series, halflife: float) -> pd.Series:
    """Per-player EWMA of x shifted one game, so a game never sees itself; NaN rows (future games) are skipped."""
    prior = x.groupby(aid).shift(1)
    out = prior.groupby(aid).ewm(halflife=halflife, ignore_na=True).mean()
    return out.reset_index(level=0, drop=True).reindex(x.index)


def build_player_table(pg: pd.DataFrame, feats: pd.DataFrame, upcoming: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per (player, game) with prior-only features.

    `pg` is the played history (data.read_processed("player_games")), `feats` the game feature table. `upcoming` adds
    placeholder rows (future=True, stats NaN) for players expected to play in games not yet played; it needs the
    columns game_id, athlete_id, name, team, position, tipoff, date, season."""
    played = pg[(~pg.did_not_play) & (pg.minutes > 0)].copy()
    played["name"] = played.athlete_display_name
    played["position"] = played.athlete_position_abbreviation
    played["starter"] = played.starter.fillna(False).astype(float)
    keep = ["game_id", "athlete_id", "name", "team", "position", "tipoff", "date", "season", *RAW]
    h = played[keep].assign(future=False)
    if upcoming is not None and len(upcoming):
        f = upcoming[["game_id", "athlete_id", "name", "team", "position", "tipoff", "date", "season"]].assign(future=True)
        for c in RAW:
            f[c] = np.nan
        h = pd.concat([h, f[h.columns]], ignore_index=True)

    h = h.sort_values(["athlete_id", "tipoff", "game_id"]).reset_index(drop=True)
    aid = h.athlete_id
    for c in RAW:
        h[f"ew_{c}"] = _ewm_by_player(h[c], aid, EWMA_HL)

    keys = [h.athlete_id, h.season]
    for c in SEASON_AVG:
        x = h[c].fillna(0.0)
        n = h[c].notna().astype(int)
        prior_sum = x.groupby(keys).cumsum() - x
        prior_n = n.groupby(keys).cumsum() - n
        h[f"sm_{c}"] = (prior_sum / prior_n.replace(0, np.nan))
    played_flag = h.minutes.notna().astype(int)
    h["n_prior"] = (played_flag.groupby(aid).cumsum() - played_flag).astype(float)
    last_played = h.tipoff.where(~h.future).groupby(aid).shift(1).groupby(aid).ffill()
    h["days_since"] = (h.tipoff - last_played).dt.total_seconds() / 86400
    pos = h.position.fillna("").str.upper()
    h["pos_guard"] = pos.str.startswith("G").astype(int) | pos.isin(["PG", "SG"]).astype(int)
    h["pos_center"] = (pos == "C").astype(int)

    g = feats[["game_id", "home", "away"]].merge(_context_frame(feats), on="game_id")
    h = h.merge(g, on="game_id", how="inner")
    h["is_home"] = (h.team == h.home).astype(int)
    for s in TEAM_STEMS:
        h[f"t_{s}"] = np.where(h.is_home == 1, h[f"home_{s}"], h[f"away_{s}"])
    for s in OPP_STEMS:
        h[f"o_{s}"] = np.where(h.is_home == 1, h[f"away_{s}"], h[f"home_{s}"])
    h["elo_gap"] = np.where(h.is_home == 1, h.elo_diff, -h.elo_diff)
    drop = [c for c in h.columns if c.startswith(("home_", "away_"))] + ["elo_diff", "home", "away"]
    return h.drop(columns=drop)


# ---------------------------------------------------------------------------------------------------- models


@dataclass
class PropModel:
    features: list[str]

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "PropModel":
        Xf = X[self.features].astype(float)
        self.lin = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), Ridge(alpha=300.0)).fit(Xf, y)
        self.gbm = LGBMRegressor(
            n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=80, subsample=0.8, subsample_freq=1,
            colsample_bytree=0.7, reg_lambda=10.0, random_state=0, deterministic=True, force_row_wise=True, verbose=-1, n_jobs=4,
        ).fit(Xf, y)
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        Xf = X[self.features].astype(float)
        return np.clip((self.lin.predict(Xf) + self.gbm.predict(Xf)) / 2, 0, None)


def training_rows(pt: pd.DataFrame) -> pd.DataFrame:
    d = pt[~pt.future]
    return d[(d.ew_minutes >= MIN_EW_MINUTES) & (d.n_prior >= MIN_PRIOR_GAMES)]


def _metrics(y, p) -> dict:
    e = np.asarray(y, float) - np.asarray(p, float)
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e**2).mean()))}


def _summarize(d: pd.DataFrame, actual: pd.Series, pred: pd.Series, base: pd.Series) -> dict:
    model, baseline = _metrics(actual, pred), _metrics(actual, base)
    err = (actual - pred).abs()
    return {
        "n": int(len(d)), "model": model, "baseline": baseline, "maeGain": float(1 - model["mae"] / baseline["mae"]),
        "tolerance": float(err.median()),
        "publish": bool(model["mae"] < 0.99 * baseline["mae"] and model["rmse"] <= baseline["rmse"]),
        "bySeason": [
            {"season": int(s), "n": int(len(g)), "maeModel": float((actual[g.index] - pred[g.index]).abs().mean()), "maeBaseline": float((actual[g.index] - base[g.index]).abs().mean())}
            for s, g in d.groupby("season")
        ],
    }


def backtest(pt: pd.DataFrame, seasons=range(FIRST_TEST, LAST_TEST + 1)) -> dict:
    """Walk-forward per stat: train on seasons before S, predict S; compare to the naive recent-average baseline."""
    rows = training_rows(pt)
    preds = {stat: [] for stat in STATS}
    parts = []
    for s in seasons:
        tr, te = rows[rows.season < s], rows[rows.season == s]
        if te.empty or len(tr) < 2000:
            continue
        parts.append(te)
        for stat, cfg in STATS.items():
            m = PropModel(FEATS).fit(tr, tr[cfg["col"]])
            preds[stat].append(pd.Series(m.predict(te), index=te.index))
    d = pd.concat(parts)
    pred = {stat: pd.concat(v) for stat, v in preds.items()}
    out = {}
    for stat, cfg in STATS.items():
        base = d[f"ew_{cfg['col']}"]
        ok = base.notna()
        out[stat] = _summarize(d[ok], d.loc[ok, cfg["col"]], pred[stat][ok], base[ok])
    cols = {p: STATS[p]["col"] for p in PRA_PARTS}
    actual = sum(d[c] for c in cols.values())
    base = sum(d[f"ew_{c}"] for c in cols.values())
    ok = base.notna()
    out["pra"] = _summarize(d[ok], actual[ok], sum(pred[p] for p in PRA_PARTS)[ok], base[ok])
    out["pra"]["publish"] = bool(out["pra"]["publish"] and all(out[p]["publish"] for p in PRA_PARTS))
    return out


def save_models(pt: pd.DataFrame, bt: dict) -> None:
    PROPS_DIR.mkdir(parents=True, exist_ok=True)
    rows = training_rows(pt)
    fitted = {stat: PropModel(FEATS).fit(rows, rows[cfg["col"]]) for stat, cfg in STATS.items() if bt[stat]["publish"] or stat in PRA_PARTS}
    tmp = PROPS_DIR / "model.joblib.tmp"
    joblib.dump(fitted, tmp)  # write then rename so a failed save never leaves a corrupt model
    tmp.replace(PROPS_DIR / "model.joblib")
    published = sorted(s for s in ALL_STATS if bt[s]["publish"])
    meta = {"version": pd.Timestamp.now(tz="UTC").strftime("%Y%m%d_%H%M%S"), "features": FEATS, "published": published, "stats": bt}
    (PROPS_DIR / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def load_props_model() -> tuple[dict[str, PropModel], dict]:
    return joblib.load(PROPS_DIR / "model.joblib"), json.loads((PROPS_DIR / "meta.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------------- candidates and projection


def upcoming_rows(cands: pd.DataFrame, injuries: list[dict], pg: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Placeholder rows for the players expected to play in upcoming games.

    `cands` is features.rotation_candidates for those games. Anyone the injury report makes less likely than a coin
    flip to play is left out."""
    from .features import P_PLAY

    status = {str(i["playerId"]).split(":")[-1]: i["status"] for i in injuries}
    c = cands.assign(p=cands.athlete_id.map(lambda a: P_PLAY.get(status.get(a), 1.0)))
    c = c[c.p >= MIN_PLAY_PROB]
    latest = pg.sort_values("tipoff").groupby("athlete_id").tail(1).set_index("athlete_id")
    g = games.set_index("game_id")[["tipoff", "date", "season"]]
    out = pd.DataFrame(
        {
            "game_id": c.game_id_g.to_numpy(), "athlete_id": c.athlete_id.to_numpy(), "team": c.team.to_numpy(),
            "name": c.athlete_id.map(latest.athlete_display_name).to_numpy(), "position": c.athlete_id.map(latest.athlete_position_abbreviation).to_numpy(),
            "tipoff": g.loc[c.game_id_g, "tipoff"].to_numpy(), "date": g.loc[c.game_id_g, "date"].to_numpy(), "season": g.loc[c.game_id_g, "season"].to_numpy(),
        }
    )
    return out.dropna(subset=["name"])


def pick_candidates(fut: pd.DataFrame) -> pd.DataFrame:
    """Key players per (game, team): the TOP_K by expected minutes, rotation players with enough history."""
    d = fut[(fut.ew_minutes >= MIN_EW_MINUTES) & (fut.n_prior >= MIN_PRIOR_GAMES)].sort_values("ew_minutes", ascending=False)
    d = d.assign(rank=d.groupby(["game_id", "team"]).cumcount())
    return d[d["rank"] < TOP_K]


def project_players(fut: pd.DataFrame, fitted: dict[str, PropModel], published: list[str] | None = None) -> list[dict]:
    """Prop rows (without freeze metadata) for the key players in `fut`. PRA is the sum of the three projections."""
    cand = pick_candidates(fut)
    if cand.empty:
        return []
    published = published if published is not None else list(fitted)
    proj = {stat: pd.Series(fitted[stat].predict(cand), index=cand.index) for stat in fitted}
    rows = []
    for r in cand.itertuples():
        for stat in STATS:
            if stat in published and stat in proj:
                rows.append(_row(r, stat, float(proj[stat][r.Index]), STATS[stat]["nd"]))
        if "pra" in published and all(p in proj for p in PRA_PARTS):
            rows.append(_row(r, "pra", float(sum(proj[p][r.Index] for p in PRA_PARTS)), 1))
    return rows


def _row(r, stat: str, value: float, nd: int) -> dict:
    return {"gameId": r.game_id, "player": r.name, "playerId": f"espn:{r.athlete_id}", "team": r.team, "position": r.position,
            "stat": stat, "projection": round(value, nd), "actual": None, "grade": None}


def actual_for(stat: str, played_row: pd.Series | None) -> float | None:
    """The player's actual stat from the box score, or None if he did not play."""
    if played_row is None:
        return None
    if stat == "pra":
        return float(sum(played_row[STATS[p]["col"]] for p in PRA_PARTS))
    return float(played_row[STATS[stat]["col"]])


def grade_prop(prop: dict, actual: float | None, tolerance: float) -> tuple[float | None, str | None]:
    """hit = actual within `tolerance` of the projection; void = the player did not play."""
    if actual is None:
        return None, "void"
    return actual, "hit" if abs(actual - prop["projection"]) <= tolerance else "miss"


def build_props_doc(game_id: str, rows: list[dict], version: str, frozen_at: str, tolerance: dict) -> dict:
    order = {s: i for i, s in enumerate(ALL_STATS)}
    rows = sorted(rows, key=lambda r: (r["team"], r["player"], order[r["stat"]]))
    return {
        "gameId": game_id, "modelVersion": version, "frozenAt": frozen_at,
        "tolerance": {k: round(v, 2) for k, v in tolerance.items()},
        "props": [{k: v for k, v in r.items() if k != "gameId"} for r in rows],
    }


# ---------------------------------------------------------------------------------------------------- CLI


def _load_table() -> pd.DataFrame:
    feats = game_backtest.load_frame(False, "report")
    return build_player_table(data.read_processed("player_games"), feats)


def _print_bt(bt: dict) -> None:
    for stat, r in bt.items():
        print(
            f"{stat:5s} n={r['n']:>7,d}  MAE model {r['model']['mae']:.3f} vs baseline {r['baseline']['mae']:.3f} ({r['maeGain'] * 100:+.1f}%)  "
            f"RMSE {r['model']['rmse']:.3f} vs {r['baseline']['rmse']:.3f}  tol {r['tolerance']:.2f}  publish={r['publish']}"
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--train", action="store_true")
    a = ap.parse_args()
    pt = _load_table()
    print(f"player table: {len(pt):,} rows, {pt.athlete_id.nunique():,} players")
    bt = backtest(pt)
    _print_bt(bt)
    if a.train:
        save_models(pt, bt)
        print(f"saved {PROPS_DIR}")


if __name__ == "__main__":
    # Run the imported module, not __main__, so pickled PropModel objects reference `ballknowledge.props`.
    from ballknowledge.props import main as _main

    _main()
