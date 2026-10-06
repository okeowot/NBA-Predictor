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
        "reachRate": float((actual >= pred.round(1)).mean()),  # share of projections the player reached (a hit under the grading rule)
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


ROOKIE_GAMES = 5  # a player's first this-many career games are treated as "new player" games
ROOKIE_MIN = 15.0  # only rotation-level games count toward the position average
FILL_MIN_MINUTES = 8.0  # a veteran below the rotation cutoff can still fill an open slot if he plays at least this much
POSITION_AVG_STATS = ("min", "pts", "reb", "ast")  # PRA is their sum


def position_group(pos: str | None) -> str:
    """G, F or C. Box scores use PG, SG, GF and so on; rosters use G, F and C."""
    p = (pos or "").upper()
    if "C" in p and "F" not in p and "G" not in p:
        return "C"
    if p.startswith("G") or p in ("PG", "SG"):
        return "G"
    return "F"


def _first_games(pg: pd.DataFrame) -> pd.DataFrame:
    """Rotation-level games from players' first ROOKIE_GAMES career games, for players who debuted in the data (season 2004+)."""
    played = pg[(~pg.did_not_play) & (pg.minutes > 0)].sort_values(["athlete_id", "tipoff", "game_id"])
    nth = played.groupby("athlete_id").cumcount()
    debut = played.groupby("athlete_id").season.transform("min")
    d = played[(nth < ROOKIE_GAMES) & (debut >= 2004) & (played.minutes >= ROOKIE_MIN)].copy()
    d["group"] = d.athlete_position_abbreviation.map(position_group)
    return d


def rookie_priors(pg: pd.DataFrame, before_season: int | None = None) -> dict[str, dict[str, float]]:
    """The projection for a rookie or new player with no usable history: the average line of rookies in their first
    five games at his position (guard, forward or center), among those who played rotation minutes."""
    d = _first_games(pg)
    if before_season is not None:
        d = d[d.season < before_season]
    out = {}
    for group, g in d.groupby("group"):
        out[group] = {s: float(g[STATS[s]["col"]].mean()) for s in POSITION_AVG_STATS} | {"n": int(len(g))}
    return out


def evaluate_rookie_prior(pg: pd.DataFrame, seasons=range(FIRST_TEST, LAST_TEST + 1)) -> dict:
    """Walk-forward check of the position average: for each season, priors from earlier seasons predict that season's
    rookie games. Compared with the average of all rotation-level games at that position (the naive choice)."""
    first = _first_games(pg)
    played = pg[(~pg.did_not_play) & (pg.minutes >= ROOKIE_MIN)].copy()
    played["group"] = played.athlete_position_abbreviation.map(position_group)
    err = {s: {"prior": [], "baseline": []} for s in (*POSITION_AVG_STATS, "pra")}
    reach = {s: [] for s in err}
    for season in seasons:
        priors = rookie_priors(pg, before_season=season)
        base = played[played.season < season].groupby("group")[[STATS[s]["col"] for s in POSITION_AVG_STATS]].mean()
        test = first[first.season == season]
        for r in test.itertuples():
            if r.group not in priors or r.group not in base.index:
                continue
            for stat in POSITION_AVG_STATS:
                actual = getattr(r, STATS[stat]["col"])
                err[stat]["prior"].append(abs(actual - priors[r.group][stat]))
                err[stat]["baseline"].append(abs(actual - base.loc[r.group, STATS[stat]["col"]]))
                reach[stat].append(actual >= round(priors[r.group][stat], 1))
            cols = [STATS[x]["col"] for x in PRA_PARTS]
            err["pra"]["prior"].append(abs(sum(getattr(r, c) for c in cols) - sum(priors[r.group][x] for x in PRA_PARTS)))
            err["pra"]["baseline"].append(abs(sum(getattr(r, c) for c in cols) - sum(base.loc[r.group, c] for c in cols)))
            reach["pra"].append(sum(getattr(r, c) for c in cols) >= round(sum(priors[r.group][x] for x in PRA_PARTS), 1))
    n = len(err["pts"]["prior"])
    return {
        "n": n,
        "mae": {s: float(np.mean(err[s]["prior"])) for s in err if n},
        "baselineMae": {s: float(np.mean(err[s]["baseline"])) for s in err if n},
        "reachRate": {s: float(np.mean(reach[s])) for s in reach if n},  # share of rookie projections the player reached
    }


def roster_rows(roster: list[dict], injuries: list[dict], slate: list[dict]) -> pd.DataFrame:
    """Placeholder rows for every player on the current rosters of the teams in the upcoming games.

    The roster (rather than who played earlier this season) is the right source for an opener and handles trades and
    free agency. Players the injury report makes less likely than a coin flip to play are left out."""
    from .features import P_PLAY

    status = {str(i["playerId"]).split(":")[-1]: i["status"] for i in injuries}
    r = pd.DataFrame(roster)
    r["athlete_id"] = r.playerId.str.split(":").str[-1]
    r = r[r.athlete_id.map(lambda a: P_PLAY.get(status.get(a), 1.0)) >= MIN_PLAY_PROB]
    parts = []
    for g in slate:
        for team in (g["home"], g["away"]):
            mine = r[r.team == team]
            parts.append(mine.assign(game_id=g["gameId"], tipoff=pd.Timestamp(g["tipoff"]), date=g["date"], season=g["season"]))
    out = pd.concat(parts, ignore_index=True).rename(columns={"player": "name"})
    return out[["game_id", "athlete_id", "name", "team", "position", "tipoff", "date", "season", "experience", "salary"]]


def pick_candidates(fut: pd.DataFrame) -> pd.DataFrame:
    """Key players per (game, team): the TOP_K by expected minutes, rotation players with enough history."""
    d = fut[(fut.ew_minutes >= MIN_EW_MINUTES) & (fut.n_prior >= MIN_PRIOR_GAMES)].sort_values("ew_minutes", ascending=False)
    d = d.assign(rank=d.groupby(["game_id", "team"]).cumcount())
    return d[d["rank"] < TOP_K]


def pick_fillers(fut: pd.DataFrame, picked: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """When a team has fewer than TOP_K proven rotation players (an offseason of turnover, injuries), fill the open slots.

    First with veterans below the rotation cutoff who still play (projected by the model), then with rookies and new
    players, most expensive contract first as a stand-in for role (projected as the position average)."""
    have = picked.groupby(["game_id", "team"]).size()
    vets, new = [], []
    for (gid, team), g in fut.groupby(["game_id", "team"]):
        open_slots = TOP_K - int(have.get((gid, team), 0))
        if open_slots <= 0:
            continue
        taken = set(picked[(picked.game_id == gid) & (picked.team == team)].athlete_id)
        rest = g[~g.athlete_id.isin(taken)]
        v = rest[(rest.n_prior >= MIN_PRIOR_GAMES) & (rest.ew_minutes >= FILL_MIN_MINUTES)].sort_values("ew_minutes", ascending=False).head(open_slots)
        vets.append(v)
        open_slots -= len(v)
        if open_slots > 0:
            n = rest[rest.n_prior < MIN_PRIOR_GAMES].sort_values("salary", ascending=False).head(open_slots)
            new.append(n)
    empty = fut.iloc[0:0]
    return (pd.concat(vets) if vets else empty), (pd.concat(new) if new else empty)


def project_players(fut: pd.DataFrame, fitted: dict[str, PropModel], published: list[str] | None = None, priors: dict | None = None, extra: pd.DataFrame | None = None) -> list[dict]:
    """Prop rows (without freeze metadata) for the key players in `fut`. PRA is the sum of the three projections.

    Proven rotation players come first, projected by the model. If `priors` is given (and `fut` has a `salary` column),
    open slots are filled as described in pick_fillers, and rookies get the position average (basis "position average").
    `extra` adds players beyond the top few (used to cover everyone the sportsbook posts a line for)."""
    published = published if published is not None else list(fitted)
    picked = pick_candidates(fut)
    if extra is not None and len(extra):
        picked = pd.concat([picked, extra[~extra.index.isin(picked.index)]])
    modeled = picked
    new = fut.iloc[0:0]
    if priors is not None and "salary" in fut:
        vets, new = pick_fillers(fut, picked)
        modeled = pd.concat([picked, vets])
    rows = []
    if not modeled.empty:
        proj = {stat: pd.Series(fitted[stat].predict(modeled), index=modeled.index) for stat in fitted}
        for r in modeled.itertuples():
            for stat in STATS:
                if stat in published and stat in proj:
                    rows.append(_row(r, stat, float(proj[stat][r.Index]), STATS[stat]["nd"]))
            if "pra" in published and all(p in proj for p in PRA_PARTS):
                rows.append(_row(r, "pra", float(sum(proj[p][r.Index] for p in PRA_PARTS)), 1))
    for r in new.itertuples():
        prior = (priors or {}).get(position_group(r.position))
        if not prior:
            continue
        for stat in POSITION_AVG_STATS:
            if stat in published:
                rows.append(_row(r, stat, prior[stat], 1, "position average"))
        if "pra" in published and all(p in published for p in PRA_PARTS):
            rows.append(_row(r, "pra", sum(prior[p] for p in PRA_PARTS), 1, "position average"))
    return rows


def _row(r, stat: str, value: float, nd: int, basis: str = "model") -> dict:
    return {"gameId": r.game_id, "player": r.name, "playerId": f"espn:{r.athlete_id}", "team": r.team, "position": r.position,
            "stat": stat, "projection": round(value, nd), "basis": basis, "actual": None, "grade": None}


def actual_for(stat: str, played_row: pd.Series | None) -> float | None:
    """The player's actual stat from the box score, or None if he did not play."""
    if played_row is None:
        return None
    if stat == "pra":
        return float(sum(played_row[STATS[p]["col"]] for p in PRA_PARTS))
    return float(played_row[STATS[stat]["col"]])


def grade_prop(prop: dict, actual: float | None) -> tuple[float | None, str | None]:
    """A prop is a hit when the actual is equal to or higher than the projection (the player reaches it); a miss when he
    falls short; void when he did not play."""
    if actual is None:
        return None, "void"
    return actual, "hit" if actual >= prop["projection"] else "miss"


def build_props_doc(game_id: str, rows: list[dict], version: str, frozen_at: str, backfill: bool = False) -> dict:
    order = {s: i for i, s in enumerate(ALL_STATS)}
    rows = sorted(rows, key=lambda r: (r["team"], r["player"], order[r["stat"]]))
    doc = {
        "gameId": game_id, "modelVersion": version, "frozenAt": frozen_at,
        "props": [{k: v for k, v in r.items() if k != "gameId"} for r in rows],
    }
    if backfill:
        doc["backfill"] = True  # a replay: projected after the fact by a model trained only on earlier seasons
    return doc


# ---------------------------------------------------------------------------------------------------- replay


def train_before(pt: pd.DataFrame, season: int, stats: list[str]) -> dict[str, PropModel]:
    """Prop models trained only on seasons before `season`, so a replay of that season is out-of-sample."""
    rows = training_rows(pt)
    rows = rows[rows.season < season]
    return {stat: PropModel(FEATS).fit(rows, rows[STATS[stat]["col"]]) for stat in stats}


LINE_STATS = ("pts", "reb", "ast", "pra")  # the stats sportsbooks post over/under lines for (minutes have none)


def replay_season_rows(pt: pd.DataFrame, season: int, fitted: dict[str, PropModel], published: list[str], lines: dict | None = None) -> list[dict]:
    """Props for a past season as they would have been projected before each game, with the actuals and grades filled in.

    Features are the prior-only ones from the player table. The players are each team's top rotation players by expected
    minutes among those who played, so a replay never contains a void (live props do, when a projected player sits).

    `lines` ({game id: {(athlete id, stat): {"line": ...}}}) are sportsbook lines. Where a game has them, every rotation
    player with a line is projected too (not only the top few), and each prop row carries the book's `line`."""
    d = pt[(~pt.future) & (pt.season == season)]
    extra = None
    if lines:
        domain = d[(d.ew_minutes >= MIN_EW_MINUTES) & (d.n_prior >= MIN_PRIOR_GAMES)]
        keys = {(gid, aid) for gid, per in lines.items() for (aid, _stat) in per}
        extra = domain[[(g, a) in keys for g, a in zip(domain.game_id, domain.athlete_id)]]
    rows = project_players(d, fitted, published, extra=extra)
    actual = d.set_index(["game_id", "athlete_id"])
    for r in rows:
        aid = r["playerId"].split(":")[-1]
        a = actual.loc[(r["gameId"], aid)]
        value = float(sum(a[STATS[p]["col"]] for p in PRA_PARTS)) if r["stat"] == "pra" else float(a[STATS[r["stat"]]["col"]])
        r["actual"], r["grade"] = grade_prop(r, value)
        book = (lines or {}).get(r["gameId"], {}).get((aid, r["stat"])) if r["stat"] in LINE_STATS else None
        if book:
            r["line"] = book["line"]
    return rows


# ---------------------------------------------------------------------------------------------------- CLI


def _load_table() -> pd.DataFrame:
    feats = game_backtest.load_frame(False, "report")
    return build_player_table(data.read_processed("player_games"), feats)


def save_rookie_eval() -> None:
    """Walk-forward evaluation of the position-average projection for rookies, stored with the props meta."""
    pg = data.read_processed("player_games")
    ev = evaluate_rookie_prior(pg)
    ev["priors"] = rookie_priors(pg)
    meta_path = PROPS_DIR / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["rookie"] = ev
    meta_path.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("rookie position average:", {k: round(v, 2) for k, v in ev["mae"].items()}, "vs naive", {k: round(v, 2) for k, v in ev["baselineMae"].items()}, f"n={ev['n']}")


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
    ap.add_argument("--rookie", action="store_true", help="evaluate the rookie position average and store it in the saved meta")
    a = ap.parse_args()
    if a.rookie:
        save_rookie_eval()
        return
    pt = _load_table()
    print(f"player table: {len(pt):,} rows, {pt.athlete_id.nunique():,} players")
    bt = backtest(pt)
    _print_bt(bt)
    if a.train:
        save_models(pt, bt)
        save_rookie_eval()
        print(f"saved {PROPS_DIR}")


if __name__ == "__main__":
    # Run the imported module, not __main__, so pickled PropModel objects reference `ballknowledge.props`.
    from ballknowledge.props import main as _main

    _main()
