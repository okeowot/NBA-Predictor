"""Daily pipeline: refresh data -> predict -> freeze -> grade -> publish JSON for the web app.

    python -m ballknowledge.daily run                       # refresh data, predict open games, grade finals, publish
    python -m ballknowledge.daily backfill --from 2026-01-12 --to 2026-01-18   # flagged out-of-sample replay
    python -m ballknowledge.daily model                     # rewrite web/data/model.json from the champion

Rules that keep the public record honest:
  * A prediction can be refreshed until tip-off, then it is locked and never rewritten.
  * A game with no prediction at tip-off stays ungraded; we never predict late.
  * Backfilled predictions come from a model trained only on earlier seasons and are flagged. They never replace a
    live prediction.
  * Preseason games are not predicted or published.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import backtest, data, espn, features, models, props, props_book
from .teams import NBA_TEAMS, conference

WEB_DATA = Path(__file__).resolve().parents[3] / "web" / "data"
KINDS = ("winner", "spread", "total")
EASTERN = ZoneInfo("America/New_York")
SEASON_TYPE_CODE = {"preseason": 1, "regular": 2, "playoffs": 3, "playin": 5}
SEASON_TYPE_NAME = {v: k for k, v in SEASON_TYPE_CODE.items()}
PATCH_LOOKBACK_DAYS = 7  # finished games this far back are checked for missing box scores


# ---------------------------------------------------------------------------------------------------- helpers


def utcnow() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def iso(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def eastern_date(ts) -> str:
    """The US Eastern calendar date, which is how games are grouped and identified."""
    return pd.Timestamp(ts).tz_convert(EASTERN).strftime("%Y-%m-%d")


def _num(x, nd: int = 4):
    if x is None:
        return None
    x = float(x)
    return None if math.isnan(x) else round(x, nd)


def game_id_for(tipoff: str, away: str, home: str) -> str:
    return f"{eastern_date(tipoff)}_{away}_{home}"


# ---------------------------------------------------------------------------------------------------- picks


def make_prediction(home: str, away: str, home_win_prob: float, pred_margin: float, pred_total: float,
                    book: dict | None, version: str, frozen_at: str) -> dict:
    """Turn model output and the book's line into the frozen prediction object.

    `book["spreadHome"]` is the home team's quoted line (-4.5 means home favored); the spread pick's `line` is the line
    for the picked team."""
    ph, pa = models.project_score(pred_margin, pred_total)
    pred = {
        "modelVersion": version,
        "frozenAt": frozen_at,
        "homeWinProb": _num(home_win_prob),
        "projectedScore": {"away": _num(pa, 1), "home": _num(ph, 1)},
        "spread": None,
        "total": None,
    }
    if book and book.get("spreadHome") is not None:
        line_home = float(book["spreadHome"])
        p_home = float(models.spread_cover_prob(pred_margin, line_home))
        if p_home >= 0.5:
            pred["spread"] = {"pick": home, "line": line_home, "prob": _num(p_home)}
        else:
            pred["spread"] = {"pick": away, "line": -line_home, "prob": _num(1 - p_home)}
    if book and book.get("total") is not None:
        line = float(book["total"])
        p_over = float(models.total_over_prob(pred_total, line))
        pred["total"] = {"pick": "over" if p_over >= 0.5 else "under", "line": line, "prob": _num(max(p_over, 1 - p_over))}
    return pred


def grade(pred: dict | None, home: str, away: str, home_score: int, away_score: int) -> dict | None:
    """hit / miss / push for each pick, against the line frozen in the prediction."""
    if not pred:
        return None
    out = {"winner": None, "spread": None, "total": None}
    if home_score == away_score:  # cannot happen in the NBA, but never crash a publish over it
        out["winner"] = "push"
    else:
        picked_home = pred["homeWinProb"] >= 0.5
        out["winner"] = "hit" if picked_home == (home_score > away_score) else "miss"
    sp = pred.get("spread")
    if sp:
        mine, theirs = (home_score, away_score) if sp["pick"] == home else (away_score, home_score)
        d = mine - theirs + sp["line"]
        out["spread"] = "push" if d == 0 else "hit" if d > 0 else "miss"
    tot = pred.get("total")
    if tot:
        t = home_score + away_score
        if t == tot["line"]:
            out["total"] = "push"
        else:
            out["total"] = "hit" if (t > tot["line"]) == (tot["pick"] == "over") else "miss"
    return out


def book_snapshot(g: dict) -> dict | None:
    b = g.get("book")
    if not b or (b.get("homeWinProb") is None and b.get("spreadHome") is None and b.get("total") is None):
        return None
    snap = {"homeWinProb": _num(b.get("homeWinProb")), "spreadHome": b.get("spreadHome"), "total": b.get("total")}
    if b.get("provider"):
        snap["provider"] = b["provider"]  # which book ESPN quoted (e.g. DraftKings), kept so the site can name it
    return snap


# ---------------------------------------------------------------------------------------------------- game merge and lock


def merge_game(old: dict | None, g: dict, pred_out: dict | None, now: pd.Timestamp, version: str, backfill: bool = False,
               injuries: list[dict] | None = None) -> dict:
    """Build the stored game object from the ESPN slate entry `g`. `pred_out` is the model's output for this game."""
    tipoff = pd.Timestamp(g["tipoff"])
    open_for_prediction = g["status"] == "scheduled" and now < tipoff
    prediction = (old or {}).get("prediction")
    book = (old or {}).get("book")
    inj = (old or {}).get("injuries", [])

    if open_for_prediction:
        live = book_snapshot(g)
        if live:
            book = {**live, "asOf": iso(now)}
        if pred_out is not None:
            prediction = make_prediction(g["home"], g["away"], pred_out["home_win_prob"], pred_out["pred_margin"], pred_out["pred_total"], book, version, iso(now))
            inj = injuries or []
    elif backfill and pred_out is not None and (prediction is None or prediction.get("backfill")):
        b = book_snapshot(g)
        book = {**b, "asOf": iso(tipoff)} if b else None
        prediction = make_prediction(g["home"], g["away"], pred_out["home_win_prob"], pred_out["pred_margin"], pred_out["pred_total"], b, version, iso(tipoff - pd.Timedelta(minutes=1)))
        prediction["backfill"] = True
        inj = []
    # else: locked (tip-off has passed) or nothing to predict with: keep whatever was frozen

    result = (old or {}).get("result")
    if g["status"] == "final" and g.get("score"):
        s = g["score"]
        result = {"score": {"away": s["away"], "home": s["home"]}, "grades": grade(prediction, g["home"], g["away"], s["home"], s["away"])}
    return {
        "id": g["id"], "tipoff": g["tipoff"], "seasonType": g["seasonType"], "away": g["away"], "home": g["home"],
        "status": g["status"], "prediction": prediction, "book": book, "result": result, "injuries": inj,
    }


def validate_games_doc(doc: dict) -> None:
    """Cheap structural check of web/data/SCHEMA.md; raises AssertionError on a bad file."""
    assert {"season", "date", "generatedAt", "games"} <= set(doc)
    ids = [g["id"] for g in doc["games"]]
    assert len(ids) == len(set(ids)), "duplicate game ids"
    for g in doc["games"]:
        assert {"id", "tipoff", "seasonType", "away", "home", "status", "prediction", "book", "result"} <= set(g)
        assert g["id"].startswith(doc["date"]), "game id date does not match the file"
        assert g["status"] in ("scheduled", "live", "final")
        assert g["seasonType"] in ("regular", "playin", "playoffs")
        p = g["prediction"]
        if p:
            assert 0 <= p["homeWinProb"] <= 1
            assert {"away", "home"} <= set(p["projectedScore"])
            for k in ("spread", "total"):
                if p[k]:
                    assert 0.5 <= p[k]["prob"] <= 1 and "line" in p[k] and "pick" in p[k]
        if g["result"]:
            assert {"score", "grades"} <= set(g["result"])
            assert g["status"] == "final"


# ---------------------------------------------------------------------------------------------------- aggregates


def build_record(season: int, games_dir: Path) -> dict:
    """Season record from every graded prediction. Regular season by month; play-in and playoffs in their own block."""
    empty = lambda: {k: {"hit": 0, "miss": 0, "push": 0} for k in KINDS}
    overall, post, by_month, backfilled = empty(), empty(), {}, 0
    for f in sorted(games_dir.glob("*.json")):
        doc = json.loads(f.read_text())
        if doc["season"] != season:
            continue
        for g in doc["games"]:
            grades = (g.get("result") or {}).get("grades")
            if not grades:
                continue
            backfilled += bool((g["prediction"] or {}).get("backfill"))
            regular = g["seasonType"] == "regular"
            month = by_month.setdefault(g["id"][:7], empty()) if regular else None
            for k in KINDS:
                if grades.get(k):
                    (overall if regular else post)[k][grades[k]] += 1
                    if month is not None:
                        month[k][grades[k]] += 1
    return {"updatedAt": iso(utcnow()), "season": season, "backfilledGames": backfilled, "overall": overall, "byMonth": by_month, "postseason": post}


def build_standings(games: pd.DataFrame, season: int) -> dict:
    d = games[(games.season == season) & (games.season_type == 2) & games.home_pts.notna()]
    # Every team is listed, 0-0 until it plays, so the table always describes the season it is labeled with.
    rows: dict[str, dict] = {t: {"team": t, "conference": conference(t), "w": 0, "l": 0, "pf": 0, "pa": 0} for t in sorted(NBA_TEAMS)}
    for r in d.itertuples():
        for team, pf, pa in ((r.home, r.home_pts, r.away_pts), (r.away, r.away_pts, r.home_pts)):
            t = rows[team]
            t["pf"] += int(pf)
            t["pa"] += int(pa)
            t["w" if pf > pa else "l"] += 1
    teams = sorted(rows.values(), key=lambda t: (-t["w"] / max(t["w"] + t["l"], 1), -(t["pf"] - t["pa"])))
    return {"season": season, "updatedAt": iso(utcnow()), "teams": teams}


def build_schedule(season: int, schedule: pd.DataFrame, games: pd.DataFrame) -> dict:
    """Every game of the season (played and upcoming) in compact form, for team pages and the date picker."""
    s = schedule[(schedule.season == season) & schedule.season_type.isin([2, 3, 5])]
    played = games[games.season == season].set_index("game_id")
    rows = []
    for r in s.sort_values("tipoff").itertuples():
        gid = f"{eastern_date(r.tipoff)}_{r.away}_{r.home}"
        row = {"id": gid, "date": eastern_date(r.tipoff), "tipoff": iso(r.tipoff), "away": r.away, "home": r.home,
               "seasonType": SEASON_TYPE_NAME[int(r.season_type)], "status": "scheduled", "score": None}
        if r.game_id in played.index:
            p = played.loc[r.game_id]
            row["status"], row["score"] = "final", {"away": int(p.away_pts), "home": int(p.home_pts)}
        rows.append(row)
    return {"season": season, "updatedAt": iso(utcnow()), "games": rows}


# Team stats shown on team pages: (key, higher is better).
TEAM_RANKED = [
    ("ortg", True), ("drtg", False), ("efg", True), ("tov", False), ("orb", True), ("ftr", True), ("fg3p", True),
    ("d_efg", False), ("d_tov", True), ("d_orb", False), ("d_ftr", False), ("d_fg3p", False),
]


def build_teams(season: int, team_games: pd.DataFrame, player_games: pd.DataFrame) -> dict:
    """Season-to-date team ratings, four factors (offense and defense), ranks among the 30 teams, and the top three
    players per team in points, rebounds and assists per game. Regular season only."""
    tg = team_games[(team_games.season == season) & (team_games.season_type == 2)]
    stats = features.box_stats(tg)
    keys = ["ortg", "drtg", "pace", "efg", "tov", "orb", "ftr", "fg3p", "fg3r", "d_efg", "d_tov", "d_orb", "d_ftr", "d_fg3p", "d_fg3r"]
    means = stats.groupby("team")[keys].mean()
    ppg = tg.groupby("team").agg(gp=("game_id", "count"), pts=("pts", "mean"), opp_pts=("opp_pts", "mean"), w=("win", "sum"))
    out = {}
    pg = player_games[(player_games.season == season) & (player_games.season_type == 2) & (~player_games.did_not_play) & (player_games.minutes > 0)]
    per = pg.groupby(["team", "athlete_id", "athlete_display_name"]).agg(gp=("game_id", "count"), pts=("points", "mean"), reb=("rebounds", "mean"), ast=("assists", "mean")).reset_index()
    for team, m in means.iterrows():
        g = ppg.loc[team]
        row = {"gp": int(g.gp), "w": int(g.w), "l": int(g.gp - g.w), "pts": round(float(g.pts), 1), "oppPts": round(float(g.opp_pts), 1)}
        row.update({k: round(float(m[k]), 4 if k not in ("ortg", "drtg", "pace") else 1) for k in keys})
        row["net"] = round(float(m.ortg - m.drtg), 1)
        row["ranks"] = {}
        for k, higher in TEAM_RANKED + [("net", True)]:
            col = (means.ortg - means.drtg) if k == "net" else means[k]
            row["ranks"][k] = int(col.rank(ascending=not higher, method="min")[team])
        mine = per[(per.team == team) & (per.gp >= max(1, int(g.gp) // 4))]
        row["leaders"] = {
            stat: [{"player": r.athlete_display_name, "playerId": f"espn:{r.athlete_id}", "value": round(float(getattr(r, stat)), 1), "gp": int(r.gp)} for r in mine.nlargest(3, stat).itertuples()]
            for stat in ("pts", "reb", "ast")
        }
        out[team] = row
    return {"season": season, "updatedAt": iso(utcnow()), "teams": out}


def build_model_json() -> dict | None:
    champ = models.champion()
    if not champ:
        return None
    meta = json.loads((models.MODELS_DIR / champ["version"] / "meta.json").read_text())
    bt = meta["backtest"]
    keep = ["seasons", "scope", "games", "logLoss", "brier", "winnerAccuracy", "bookGames", "bookWinnerAccuracy", "bookLogLoss",
            "modelLogLossOnBookGames", "modelAccuracyOnBookGames", "atsWinRate", "ouWinRate", "breakEven", "marginRmse", "totalRmse",
            "bookSpreadRmse", "bookTotalRmse", "modelSpreadRmseOnBookGames", "modelTotalRmseOnBookGames", "calibration", "bySeason", "postseason"]
    out_bt = {k: bt[k] for k in keep if k in bt}
    if "postseason" in out_bt:
        out_bt["postseason"] = {k: out_bt["postseason"][k] for k in ("games", "logLoss", "winnerAccuracy") if k in out_bt["postseason"]}
    return {"champion": meta["version"], "trainedOnGames": meta["trainedOnGames"], "featureCount": meta["featureCount"], "backtest": out_bt, "drift": meta["drift"]}


# ---------------------------------------------------------------------------------------------------- I/O


def write_json(path: Path, obj, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    text = json.dumps(obj, separators=(",", ":"), allow_nan=False) if compact else json.dumps(obj, indent=1, allow_nan=False)
    tmp.write_text(text + "\n", encoding="utf-8")
    tmp.replace(path)


def read_games_doc(path: Path) -> dict:
    return {g["id"]: g for g in json.loads(path.read_text(encoding="utf-8"))["games"]} if path.exists() else {}


def to_slate(games: list[dict]) -> list[dict]:
    """ESPN scoreboard games, without preseason, each with its id and Eastern date."""
    out = []
    for g in games:
        if g["seasonType"] == "preseason":
            continue
        out.append({**g, "id": game_id_for(g["tipoff"], g["away"], g["home"]), "date": eastern_date(g["tipoff"])})
    return out


def write_day(date: str, season: int, slate: list[dict], preds: dict[str, dict], versions: dict[str, str], now: pd.Timestamp,
              out_dir: Path, injuries_by_game: dict[str, list[dict]] | None = None, backfill: bool = False) -> dict | None:
    """Merge one date's slate into web/data/games/{date}.json. Games that vanished from ESPN and never finished
    (postponed or moved to another day) are dropped; finished games are always kept."""
    path = out_dir / "games" / f"{date}.json"
    old = read_games_doc(path)
    merged = [
        merge_game(old.get(g["id"]), g, preds.get(g["id"]), now, versions.get(g["id"], ""), backfill, (injuries_by_game or {}).get(g["id"]))
        for g in slate
    ]
    seen = {g["id"] for g in slate}
    merged += [g for gid, g in old.items() if gid not in seen and g["status"] == "final"]
    if not merged:
        return None
    merged.sort(key=lambda x: (x["tipoff"], x["id"]))
    doc = {"season": season, "date": date, "generatedAt": iso(now), "games": merged}
    validate_games_doc(doc)
    write_json(path, doc)
    return doc


# ---------------------------------------------------------------------------------------------------- live prediction


def ensure_games(games: pd.DataFrame, slate: list[dict]) -> pd.DataFrame:
    """Make sure every slate game is in the games table, using ESPN's tip-off and teams (the schedule file can lag)."""
    if not slate:
        return games
    ids = {g["gameId"] for g in slate}
    games = games[~games.game_id.isin(ids)]
    rows = pd.DataFrame(
        {
            "game_id": [g["gameId"] for g in slate],
            "id": [g["id"] for g in slate],
            "season": [g["season"] for g in slate],
            "season_type": [SEASON_TYPE_CODE[g["seasonType"]] for g in slate],
            "tipoff": [pd.Timestamp(g["tipoff"]) for g in slate],
            "date": [g["date"] for g in slate],
            "home": [g["home"] for g in slate],
            "away": [g["away"] for g in slate],
            "neutral_site": False,
        }
    )
    return pd.concat([games, rows], ignore_index=True).sort_values(["tipoff", "game_id"]).reset_index(drop=True)


def predict_open_games(open_games: list[dict], injuries: list[dict], model: models.Ensemble) -> tuple[dict[str, dict], dict[str, list[dict]], dict]:
    """Model output for games that have not tipped off, with availability taken from the current injury report.

    Returns ({game id: prediction dict}, {game id: injured rotation players}, context for the props step)."""
    if not open_games:
        return {}, {}, {}
    games = ensure_games(features.read_games_with_upcoming(), open_games)
    ids = {g["gameId"] for g in open_games}
    captured: dict[str, pd.DataFrame] = {}

    def live_p_play(cands: pd.DataFrame) -> pd.DataFrame:
        captured["cands"] = cands
        return features.availability_from_injuries(cands, injuries)

    feats = features.build_features(games, data.read_processed("team_games"), data.read_processed("player_games"), p_play=live_p_play, only_games=ids)
    feats = feats[feats.game_id.isin(ids)].set_index("game_id")
    out = model.predict(feats)
    preds = {gid: out.loc[gid].to_dict() for gid in out.index}

    status = {str(i["playerId"]).split(":")[-1]: i for i in injuries}
    flagged: dict[str, list[dict]] = {}
    cands = captured.get("cands")
    if cands is not None:
        c = cands[cands.game_id_g.isin(ids)].sort_values("val", ascending=False)
        for r in c.itertuples():
            i = status.get(r.athlete_id)
            if i and i["status"] != "Probable":
                flagged.setdefault(r.game_id_g, []).append({"team": r.team, "player": i["player"], "status": i["status"]})
    return preds, flagged, {"feats": feats.reset_index(), "cands": cands, "games": games}


# ---------------------------------------------------------------------------------------------------- props


def write_props(slate_all: dict[str, dict], open_ids: set[str], ctx: dict, injuries: list[dict], now: pd.Timestamp, out_dir: Path, roster: list[dict] | None = None) -> int:
    """Project props for games that have not tipped off (refreshed until tip-off, then locked). Returns games written.
    Players come from the current ESPN rosters, so season openers, trades and free agency are covered; rookies and other
    new players get the position average. Does nothing if no props model has been trained."""
    if not open_ids or not ctx or not (props.PROPS_DIR / "model.joblib").exists():
        return 0
    fitted, meta = props.load_props_model()
    published = meta["published"]
    pg = data.read_processed("player_games")
    roster = roster if roster is not None else espn.rosters()
    open_slate = [g for g in slate_all.values() if g["gameId"] in open_ids]
    up = props.roster_rows(roster, injuries, open_slate)
    pt = props.build_player_table(pg, ctx["feats"], upcoming=up)
    fut = pt[pt.future].merge(up[["game_id", "athlete_id", "salary"]], on=["game_id", "athlete_id"], how="left")
    rows = props.project_players(fut, fitted, published, priors=props.rookie_priors(pg))
    by_game: dict[str, list[dict]] = {}
    for r in rows:
        by_game.setdefault(r["gameId"], []).append(r)
    for espn_id, mine in by_game.items():
        try:
            lines = espn.prop_lines(espn_id)  # empty until (and unless) ESPN posts sportsbook lines for the game
        except espn.ESPNError:
            continue
        for r in mine:
            book = lines.get((r["playerId"].split(":")[-1], r["stat"])) if r["stat"] in props.LINE_STATS else None
            if book:
                r["line"] = book["line"]
    written = 0
    for espn_id, mine in by_game.items():
        doc = props.build_props_doc(slate_all[espn_id]["id"], mine, meta["version"], iso(now))
        write_json(out_dir / "props" / f"{doc['gameId']}.json", doc)
        written += 1
    return written


def grade_props(finals: list[dict], out_dir: Path) -> int:
    """Fill in actuals and hit/miss for props of finished games once their box score is in. Returns games graded."""
    pg = data.read_processed("player_games")
    graded = 0
    for g in finals:
        path = out_dir / "props" / f"{g['id']}.json"
        played = pg[pg.game_id == g["gameId"]]
        if not path.exists() or played.empty:  # never predicted (no late props), or the box score is not in yet
            continue
        doc = json.loads(path.read_text(encoding="utf-8"))
        if all(p["grade"] for p in doc["props"]):
            continue
        by_player = played[(~played.did_not_play) & (played.minutes > 0)].set_index("athlete_id")
        for p in doc["props"]:
            aid = p["playerId"].split(":")[-1]
            actual = props.actual_for(p["stat"], by_player.loc[aid] if aid in by_player.index else None)
            p["actual"], p["grade"] = props.grade_prop(p, actual)
        write_json(path, doc)
        graded += 1
    return graded


def build_props_record(season: int, games_dir: Path, props_dir: Path) -> dict:
    ids = set()
    for f in games_dir.glob("*.json"):
        doc = json.loads(f.read_text(encoding="utf-8"))
        if doc["season"] == season:
            ids |= {g["id"] for g in doc["games"]}
    stats: dict[str, dict] = {}
    new_stats: dict[str, dict] = {}  # rookies and new players projected as the position average, counted separately
    for gid in sorted(ids):
        path = props_dir / f"{gid}.json"
        if not path.exists():
            continue
        for p in json.loads(path.read_text(encoding="utf-8"))["props"]:
            if not p["grade"]:
                continue
            bucket = new_stats if p.get("basis") == "position average" else stats
            s = bucket.setdefault(p["stat"], {"hit": 0, "miss": 0, "void": 0, "absErr": 0.0})
            s[p["grade"]] += 1
            if p["grade"] != "void":
                s["absErr"] += abs(p["actual"] - p["projection"])
    def summarize(bucket: dict[str, dict]) -> dict:
        out = {}
        for stat, s in bucket.items():
            n = s["hit"] + s["miss"]
            out[stat] = {"hit": s["hit"], "miss": s["miss"], "void": s["void"], "hitRate": round(s["hit"] / n, 4) if n else None, "mae": round(s["absErr"] / n, 3) if n else None}
        return out

    return {"updatedAt": iso(utcnow()), "season": season, "byStat": summarize(stats), "byStatNew": summarize(new_stats)}


def write_props_model_json(out_dir: Path) -> None:
    if not (props.PROPS_DIR / "meta.json").exists():
        return
    pm = json.loads((props.PROPS_DIR / "meta.json").read_text(encoding="utf-8"))
    keep = ("n", "model", "baseline", "maeGain", "reachRate", "publish")
    doc = {"version": pm["version"], "published": pm["published"], "stats": {k: {kk: v[kk] for kk in keep} for k, v in pm["stats"].items()}}
    if pm.get("rookie"):
        r = pm["rookie"]
        doc["rookie"] = {"n": r["n"], "mae": r["mae"], "baselineMae": r["baselineMae"], "reachRate": r.get("reachRate", {})}
    write_json(out_dir / "props_model.json", doc)


# ---------------------------------------------------------------------------------------------------- run


def season_label(season: int) -> str:
    """2026 -> "2025-26" (seasons are named by the year they end)."""
    return f"{season - 1}-{str(season)[2:]}"


def published_seasons(games_dir: Path) -> dict[int, int]:
    """{season: number of published game files} from the games folder."""
    out: dict[int, int] = {}
    for f in games_dir.glob("*.json"):
        season = json.loads(f.read_text(encoding="utf-8"))["season"]
        out[season] = out.get(season, 0) + 1
    return out


def write_season_files(season: int, out_dir: Path, games: pd.DataFrame, schedule: pd.DataFrame | None, team_games: pd.DataFrame | None, player_games: pd.DataFrame | None, current: bool) -> None:
    """Everything the site shows for one season, under seasons/{season}/: record, standings, schedule and team ratings."""
    d = out_dir / "seasons" / str(season)
    write_json(d / "record.json", build_record(season, out_dir / "games"))
    write_json(d / "standings.json", build_standings(games, season))
    if schedule is not None and (schedule.season == season).any():
        write_json(d / "schedule.json", build_schedule(season, schedule, games))
    if team_games is not None and player_games is not None and ((games.season == season) & (games.season_type == 2)).any():
        write_json(d / "teams.json", build_teams(season, team_games, player_games))
    if (out_dir / "props").exists():
        write_json(d / "props_record.json", build_props_record(season, out_dir / "games", out_dir / "props"))


def refresh_aggregates(season: int, out_dir: Path, games: pd.DataFrame | None = None, full: bool = False) -> None:
    """Publish the per-season files (the current season, every season that has published games, and the latest season
    with regular-season games so team ratings exist before the new season starts), the season index and the model files.

    `season` is the current season: the one the record and standings describe even before it has games."""
    have = published_seasons(out_dir / "games")
    if games is not None and full:
        schedule = data.read_processed("schedule")
        team_games, player_games = data.read_processed("team_games"), data.read_processed("player_games")
        last = int(games[games.season_type == 2].season.max())
        for s in sorted({season, last, *have}):
            write_season_files(s, out_dir, games, schedule, team_games, player_games, s == season)
    elif games is not None:
        write_season_files(season, out_dir, games, None, None, None, True)
    seasons = sorted({season, *have}, reverse=True)
    write_json(out_dir / "seasons.json", {"current": season, "seasons": [{"season": s, "label": season_label(s), "gameDays": have.get(s, 0)} for s in seasons]})
    write_props_model_json(out_dir)
    mj = build_model_json()
    if mj:
        write_json(out_dir / "model.json", mj)
    write_json(out_dir / "meta.json", {"updatedAt": iso(utcnow()), "season": season, "champion": (models.champion() or {}).get("version")})


def run(now: pd.Timestamp | None = None, out_dir: Path = WEB_DATA, refresh: bool = True, model: models.Ensemble | None = None) -> dict:
    now = now or utcnow()
    today = pd.Timestamp(eastern_date(now))
    window = [(today + pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in (-1, 0, 1)]
    if refresh:
        data.refresh()

    # Games finished in the last week that the daily source files do not carry yet come from ESPN directly.
    lookback = [(today - pd.Timedelta(days=d)).strftime("%Y-%m-%d") for d in range(PATCH_LOOKBACK_DAYS + 1)]
    slates = {d: to_slate(espn.scoreboard(d)) for d in dict.fromkeys(lookback + window)}
    finals = [g["gameId"] for s in slates.values() for g in s if g["status"] == "final"]
    patched = data.patch_games(finals)
    data.build_processed()

    injuries = espn.injuries()
    espn.save_injury_snapshot(injuries, now=now.to_pydatetime(), out_dir=out_dir / "injuries")

    # Everything in the window, grouped by the game's own Eastern date (ESPN's day can differ for late tip-offs).
    by_date: dict[str, list[dict]] = {}
    for s in (slates[d] for d in window):
        for g in s:
            by_date.setdefault(g["date"], []).append(g)
    slate_all = {g["gameId"]: g for s in by_date.values() for g in s}
    open_games = [g for g in slate_all.values() if g["status"] == "scheduled" and now < pd.Timestamp(g["tipoff"])]

    champ = models.champion()
    preds, flagged, ctx = {}, {}, {}
    if open_games:
        model = model or models.load_model()
        preds, flagged, ctx = predict_open_games(open_games, injuries, model)
    versions = {gid: (champ or {}).get("version", "") for gid in preds}
    inj_by_id = {slate_all[gid]["id"]: v for gid, v in flagged.items()}
    pred_by_id = {slate_all[gid]["id"]: p for gid, p in preds.items()}
    ver_by_id = {slate_all[gid]["id"]: v for gid, v in versions.items()}

    written = 0
    season = max((g["season"] for g in slate_all.values()), default=0)
    for date, slate in sorted(by_date.items()):
        doc = write_day(date, slate[0]["season"], slate, pred_by_id, ver_by_id, now, out_dir, inj_by_id)
        written += bool(doc)

    props_written = write_props(slate_all, {g["gameId"] for g in open_games}, ctx, injuries, now, out_dir)
    finals_all = [g for s in slates.values() for g in s if g["status"] == "final"]
    props_graded = grade_props(finals_all, out_dir)

    games = data.read_processed("games")
    # The record and standings describe the current season even before it has games (everyone 0-0), never last season.
    # Once the schedule for the next season exists, that is the current one; team ratings still use the last season played.
    current = max(season, int(data.read_processed("schedule").season.max()), int(games.season.max()))
    refresh_aggregates(current, out_dir, games, full=True)
    return {"dates": written, "predicted": len(preds), "patched": patched, "open": len(open_games), "season": season,
            "propsWritten": props_written, "propsGraded": props_graded}


def backfill(start: str, end: str, out_dir: Path = WEB_DATA, model_for=None, now: pd.Timestamp | None = None) -> dict:
    """Flagged, out-of-sample replay of finished games from the processed history. For each season the model is
    trained only on earlier seasons, and availability is what an injury report could have known."""
    now = now or utcnow()
    df = backtest.load_frame(False, "report")
    done = df[df.home_pts.notna()]
    window = done[(done.date >= start) & (done.date <= end) & done.season_type.isin([2, 3, 5])]
    if window.empty:
        raise RuntimeError(f"no finished games between {start} and {end}")
    champ = models.champion()
    meta = json.loads((models.MODELS_DIR / champ["version"] / "meta.json").read_text())
    cache: dict[int, models.Ensemble] = {}
    counts = {"days": 0, "games": 0}
    for season, sdf in window.groupby("season"):
        if model_for is not None:
            cache[season] = model_for(season)
        else:
            cache[season] = models.Ensemble(meta["features"], {k: v for k, v in meta["params"].items()}).fit(done[done.season < season])
        out = cache[season].predict(sdf)
        for date, day in sdf.groupby("date"):
            slate, preds, versions = [], {}, {}
            for r in day.itertuples():
                gid = r.id
                book = None
                if pd.notna(r.book_spread_home) or pd.notna(r.book_total):
                    book = {"homeWinProb": None, "spreadHome": None if pd.isna(r.book_spread_home) else float(r.book_spread_home),
                            "total": None if pd.isna(r.book_total) else float(r.book_total)}
                slate.append({
                    "gameId": r.game_id, "id": gid, "date": date, "season": int(season), "tipoff": iso(pd.Timestamp(r.tipoff)),
                    "seasonType": SEASON_TYPE_NAME[int(r.season_type)], "home": r.home, "away": r.away, "status": "final",
                    "score": {"home": int(r.home_pts), "away": int(r.away_pts)}, "book": book,
                })
                preds[gid] = out.loc[r.Index].to_dict()
                versions[gid] = f"backfill_{int(season)}"
            write_day(date, int(season), slate, preds, versions, now, out_dir, backfill=True)
            counts["days"] += 1
            counts["games"] += len(slate)
    games = data.read_processed("games")
    current = max(int(data.read_processed("schedule").season.max()), int(games.season.max()))
    refresh_aggregates(current, out_dir, games, full=True)
    return counts


LINES_DIR = data.CACHE_DIR / "props_lines"


def pull_prop_lines(season: int, workers: int = 4, force: bool = False) -> dict:
    """Download DraftKings player prop lines from ESPN for every game of a season into the local cache (one small file per
    game; games ESPN has no lines for get an empty file so they are not asked again). ESPN has them for playoff games and
    almost none for the regular season, so most requests are a single quick 404."""
    from concurrent.futures import ThreadPoolExecutor

    games = data.read_processed("games")
    ids = [str(g) for g in games[games.season == season].game_id]
    LINES_DIR.mkdir(parents=True, exist_ok=True)
    todo = [g for g in ids if force or not (LINES_DIR / f"{g}.json").exists()]

    def one(gid: str) -> int:
        lines = espn.prop_lines(gid)
        rows = [{"athleteId": a, "stat": st, **v} for (a, st), v in lines.items()]
        (LINES_DIR / f"{gid}.json").write_text(json.dumps({"gameId": gid, "lines": rows}, separators=(",", ":")), encoding="utf-8")
        return len(rows)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        counts = list(ex.map(one, todo))
    have = [json.loads((LINES_DIR / f"{g}.json").read_text(encoding="utf-8"))["lines"] for g in ids if (LINES_DIR / f"{g}.json").exists()]
    return {"games": len(ids), "fetched": len(todo), "withLines": sum(1 for h in have if h), "lines": sum(len(h) for h in have)}


def load_prop_lines(game_id: str) -> dict[tuple[str, str], dict]:
    """The cached lines for a game: {(athlete id, stat): {"line": ..., "odds": [...]}}; empty if none."""
    path = LINES_DIR / f"{game_id}.json"
    if not path.exists():
        return {}
    return {(r["athleteId"], r["stat"]): {"line": r["line"], "odds": r["odds"]} for r in json.loads(path.read_text(encoding="utf-8"))["lines"]}


def backfill_props(season: int, out_dir: Path = WEB_DATA) -> dict:
    """Replay a past season's props: projected with models trained only on earlier seasons and graded from the box scores.
    Flagged as a replay. Never replaces a live props file. Files are written compact because there are about 1,300 of them."""
    published = props.load_props_model()[1]["published"]
    pg = data.read_processed("player_games")
    feats = backtest.load_frame(False, "report")
    pt = props.build_player_table(pg, feats)
    stats = [s for s in props.STATS if s in published or s in props.PRA_PARTS]
    fitted = props.train_before(pt, season, stats)
    games = data.read_processed("games").set_index("game_id")
    lines = {gid: load_prop_lines(gid) for gid in games[games.season == season].index}
    lines = {gid: per for gid, per in lines.items() if per}  # only games the book posted lines for
    rows = props.replay_season_rows(pt, season, fitted, published, lines)
    by_game: dict[str, list[dict]] = {}
    for r in rows:
        by_game.setdefault(r["gameId"], []).append(r)
    written = skipped = 0
    for espn_id, mine in by_game.items():
        g = games.loc[espn_id]
        path = out_dir / "props" / f"{g.id}.json"
        if path.exists() and not json.loads(path.read_text(encoding="utf-8")).get("backfill"):
            skipped += 1  # a live props file is never replaced
            continue
        doc = props.build_props_doc(g.id, mine, f"backfill_{season}", iso(pd.Timestamp(g.tipoff) - pd.Timedelta(minutes=1)), backfill=True)
        write_json(path, doc, compact=True)
        written += 1
    with_lines = [r for r in rows if r.get("line") is not None]
    if with_lines:
        write_json(
            out_dir / "seasons" / str(season) / "props_vs_book.json",
            {"season": season, "source": "DraftKings via ESPN", "games": len(lines), "lines": len(with_lines), "updatedAt": iso(utcnow()), "stats": props_book.compare(with_lines)},
        )
    current = max(int(data.read_processed("schedule").season.max()), int(data.read_processed("games").season.max()))
    refresh_aggregates(current, out_dir, data.read_processed("games"), full=True)
    return {"games": written, "skippedLive": skipped, "rows": len(rows), "gamesWithLines": len(lines), "rowsWithLines": len(with_lines)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="refresh, predict open games, grade finals, publish")
    r.add_argument("--no-refresh", action="store_true", help="reuse the cached raw data (faster, may be a day stale)")
    sub.add_parser("model", help="rewrite web/data/model.json from the champion's metadata")
    b = sub.add_parser("backfill", help="flagged out-of-sample replay of finished games")
    b.add_argument("--from", dest="start", required=True)
    b.add_argument("--to", dest="end", required=True)
    pb = sub.add_parser("props-backfill", help="replay a past season's player props (out-of-sample, flagged)")
    pb.add_argument("--season", type=int, required=True)
    pl = sub.add_parser("pull-lines", help="download a season's sportsbook player prop lines from ESPN into the local cache")
    pl.add_argument("--season", type=int, required=True)
    a = ap.parse_args()

    if a.cmd == "run":
        print(run(refresh=not a.no_refresh))
    elif a.cmd == "model":
        mj = build_model_json()
        if mj is None:
            raise SystemExit("no champion model registered")
        write_json(WEB_DATA / "model.json", mj)
        write_props_model_json(WEB_DATA)
        print(f"wrote model.json for {mj['champion']}")
    elif a.cmd == "pull-lines":
        print(pull_prop_lines(a.season))
    elif a.cmd == "props-backfill":
        print(backfill_props(a.season))
    else:
        print(backfill(a.start, a.end))


if __name__ == "__main__":
    main()
