"""Historical NBA data: download, cache and load.

Source: the sportsdataverse `hoopR-nba-data` repo (ESPN-derived box scores and schedules, 2002 to present, plus closing
lines from 2020). Files are plain parquet on raw.githubusercontent.com, so GitHub Actions can fetch them.

Seasons are named by their ending year (2025-26 is season 2026), matching ESPN and web/data/SCHEMA.md.

    python -m ballknowledge.data refresh      # download raw files, rebuild processed tables
"""

from __future__ import annotations

import os
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

from .teams import is_nba_team, normalize_team

RAW_BASE = "https://raw.githubusercontent.com/sportsdataverse/hoopR-nba-data/main/nba"
FIRST_SEASON = 2002
# ESPN season types: 1 preseason, 2 regular season, 3 playoffs, 5 play-in. Preseason is excluded.
KEEP_SEASON_TYPES = (2, 3, 5)
# Cached seasons older than this many seasons back are never re-downloaded (ESPN rarely corrects old games).
REFRESH_RECENT_SEASONS = 2

CACHE_DIR = Path(os.environ.get("BALLKNOWLEDGE_CACHE") or Path(__file__).resolve().parents[2] / "cache")
RAW_DIR = CACHE_DIR / "raw"
PROCESSED_DIR = CACHE_DIR / "processed"

TEAM_BOX_COLS = [
    "game_id", "season", "season_type", "game_date_time", "team_abbreviation", "team_home_away", "team_score",
    "opponent_team_abbreviation", "opponent_team_score", "assists", "blocks", "defensive_rebounds",
    "offensive_rebounds", "field_goals_made", "field_goals_attempted", "three_point_field_goals_made",
    "three_point_field_goals_attempted", "free_throws_made", "free_throws_attempted", "steals", "turnovers",
    "total_turnovers", "fouls", "fast_break_points", "points_in_paint", "turnover_points", "largest_lead",
]
PLAYER_BOX_COLS = [
    "game_id", "season", "season_type", "game_date_time", "athlete_id", "athlete_display_name", "team_abbreviation",
    "athlete_position_abbreviation", "starter", "did_not_play", "reason", "minutes", "points", "rebounds", "assists",
    "steals", "blocks", "turnovers", "fouls", "plus_minus", "field_goals_made", "field_goals_attempted",
    "three_point_field_goals_made", "three_point_field_goals_attempted", "free_throws_made", "free_throws_attempted",
    "offensive_rebounds", "defensive_rebounds",
]


class DataError(RuntimeError):
    """Raised when downloaded data does not look the way we expect. Fail loudly rather than predict on bad data."""


# ---------------------------------------------------------------------------------------------------- download


def _download(url: str, dest: Path, retries: int = 4) -> bool:
    """Fetch url to dest. Returns False on a 404 (the file does not exist yet); raises on any other failure."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 404:
                return False
            r.raise_for_status()
            tmp = dest.with_suffix(dest.suffix + ".part")
            tmp.write_bytes(r.content)
            tmp.replace(dest)
            return True
        except requests.RequestException as e:
            last = e
            time.sleep(2**attempt)
    raise DataError(f"could not download {url}: {last}")


def _raw_path(kind: str, season: int | None = None) -> Path:
    return RAW_DIR / (f"{kind}_{season}.parquet" if season else f"{kind}.parquet")


def refresh(first: int = FIRST_SEASON, last: int | None = None, force: bool = False) -> dict[str, int]:
    """Download raw files. Past seasons are fetched once; the most recent seasons, the schedule and lines every time."""
    last = last or date.today().year + 1
    fetched = {"team_box": 0, "player_box": 0}
    for season in range(first, last + 1):
        for kind in ("team_box", "player_box"):
            dest = _raw_path(kind, season)
            recent = season >= last - REFRESH_RECENT_SEASONS
            if dest.exists() and not (force or recent):
                continue
            if _download(f"{RAW_BASE}/{kind}/parquet/{kind}_{season}.parquet", dest):
                fetched[kind] += 1
    for name, remote in (("schedule", "schedules/nba_schedule_master.parquet"), ("lines", "betting_lines/closing_lines_odds_api.parquet")):
        if not _download(f"{RAW_BASE}/{remote}", _raw_path(name)):
            raise DataError(f"{remote} is missing from the source repo")
    return fetched


# ---------------------------------------------------------------------------------------------------- loading


def _patch_path(kind: str) -> Path:
    return RAW_DIR / f"patch_{kind}.parquet"


def _read_all(kind: str, cols: list[str]) -> pd.DataFrame:
    files = sorted(RAW_DIR.glob(f"{kind}_*.parquet"))
    if not files:
        raise DataError(f"no {kind} files in {RAW_DIR}; run `python -m ballknowledge.data refresh`")
    frames = []
    for f in files:
        frames.append(_normalize_columns(pd.read_parquet(f), cols, f.name))
    patch = _patch_path(kind)
    if patch.exists():
        # Patched games (fetched from ESPN) count only until the source files carry them.
        have = set().union(*[set(x.game_id.astype(str)) for x in frames])
        extra = pd.read_parquet(patch)
        extra = extra[~extra.game_id.astype(str).isin(have)]
        if len(extra):
            frames.append(_normalize_columns(extra, cols, patch.name))
    return pd.concat(frames, ignore_index=True)


# hoopR stores these four team box columns as text ("13"); ESPN box scores (the patch) give integers. Left alone, the two
# make a mixed-type column that parquet refuses to write, so every source is made numeric before they are combined.
TEXT_NUMERIC_COLS = ("fast_break_points", "points_in_paint", "turnover_points", "largest_lead")


def _normalize_columns(df: pd.DataFrame, cols: list[str], name: str) -> pd.DataFrame:
    for c in cols:
        if c not in df.columns:
            if c == "reason":  # ESPN only started publishing DNP reasons around 2015
                df[c] = pd.NA
            else:
                raise DataError(f"{name} is missing column {c!r}")
    out = df[cols].copy()
    for c in TEXT_NUMERIC_COLS:
        if c in out.columns:
            out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def known_game_ids() -> set[str]:
    """Games that already have a team box score (from the source files or an earlier patch)."""
    ids: set[str] = set()
    for f in RAW_DIR.glob("team_box_*.parquet"):
        ids |= set(pd.read_parquet(f, columns=["game_id"]).game_id.astype(str))
    patch = _patch_path("team_box")
    if patch.exists():
        ids |= set(pd.read_parquet(patch, columns=["game_id"]).game_id.astype(str))
    return ids


def patch_games(game_ids: list[str], fetch=None) -> list[str]:
    """Fetch ESPN box scores for finished games the source files do not have yet and keep them in a local patch.

    The source repo refreshes once a day, so without this a game that ended last night would be missing from every
    rolling rating. Returns the ids that were added."""
    if fetch is None:
        from .espn_box import box_score as fetch

    known = known_game_ids()
    missing = [g for g in dict.fromkeys(game_ids) if g not in known]
    team_rows: list[dict] = []
    player_rows: list[dict] = []
    for gid in missing:
        t, p = fetch(gid)
        team_rows += t
        player_rows += p
    if missing:
        for kind, rows, key in (("team_box", team_rows, ["game_id", "team_abbreviation"]), ("player_box", player_rows, ["game_id", "athlete_id"])):
            new = pd.DataFrame(rows)
            path = _patch_path(kind)
            if path.exists():
                new = pd.concat([pd.read_parquet(path), new], ignore_index=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            new.drop_duplicates(key, keep="last").to_parquet(path, index=False)
    return missing


def _eastern_date(utc: pd.Series) -> pd.Series:
    """The US Eastern calendar date of tip-off, which is how games are grouped and identified."""
    return pd.to_datetime(utc, utc=True).dt.tz_convert("America/New_York").dt.strftime("%Y-%m-%d")


def load_team_games() -> pd.DataFrame:
    """One row per team per completed game: box score totals plus opponent, side and result. NBA teams only."""
    df = _read_all("team_box", TEAM_BOX_COLS)
    df = df[df.season_type.isin(KEEP_SEASON_TYPES)]
    df = df[df.team_abbreviation.map(is_nba_team) & df.opponent_team_abbreviation.map(is_nba_team)].copy()
    df["team"] = df.team_abbreviation.map(normalize_team)
    df["opp"] = df.opponent_team_abbreviation.map(normalize_team)
    df["tipoff"] = pd.to_datetime(df.game_date_time, utc=True)
    df["date"] = _eastern_date(df.game_date_time)
    df["game_id"] = df.game_id.astype(str)
    df = df.dropna(subset=["team_score", "opponent_team_score"])
    df = df.drop_duplicates(subset=["game_id", "team"])
    df["is_home"] = df.team_home_away.eq("home")
    df["pts"], df["opp_pts"] = df.team_score.astype(float), df.opponent_team_score.astype(float)
    df["win"] = df.pts > df.opp_pts
    keep = [c for c in df.columns if c not in ("team_abbreviation", "opponent_team_abbreviation", "game_date_time", "team_home_away", "team_score", "opponent_team_score")]
    return df[keep].sort_values(["tipoff", "game_id", "team"]).reset_index(drop=True)


def build_games(team_games: pd.DataFrame, schedule: pd.DataFrame | None = None, lines: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per completed game (home and away side by side), with closing lines where we have them."""
    counts = team_games.groupby("game_id").size()
    bad = counts[counts != 2]
    if len(bad):
        raise DataError(f"{len(bad)} games do not have exactly two team rows, e.g. {list(bad.index[:3])}")
    home = team_games[team_games.is_home].set_index("game_id")
    away = team_games[~team_games.is_home].set_index("game_id")
    if set(home.index) != set(away.index):
        raise DataError("games found without a home side or without an away side")
    g = pd.DataFrame(
        {
            "season": home.season, "season_type": home.season_type, "tipoff": home.tipoff, "date": home.date,
            "home": home.team, "away": away.team.reindex(home.index), "home_pts": home.pts, "away_pts": away.pts.reindex(home.index),
        }
    )
    if (g.home == g.away).any():
        raise DataError("a game has the same team on both sides")
    g["home_win"] = g.home_pts > g.away_pts
    g["margin"] = g.home_pts - g.away_pts
    g["total"] = g.home_pts + g.away_pts
    g = g.reset_index()
    g["id"] = g.date + "_" + g.away + "_" + g.home
    if schedule is not None:
        neutral = schedule[["game_id", "neutral_site"]].assign(game_id=lambda d: d.game_id.astype(str)).drop_duplicates("game_id")
        g = g.merge(neutral, on="game_id", how="left")
        g["neutral_site"] = g.neutral_site.fillna(False).astype(bool)
    if lines is not None:
        # home_point is the conventional home line: negative means the home team is favored.
        ln = lines.assign(game_id=lines.game_id.astype(str))[["game_id", "home_point", "over_under", "n_books"]].drop_duplicates("game_id")
        ln = ln.rename(columns={"home_point": "book_spread_home", "over_under": "book_total", "n_books": "book_n"})
        g = g.merge(ln, on="game_id", how="left")
    return g.sort_values(["tipoff", "game_id"]).reset_index(drop=True)


def athlete_ids(col: pd.Series) -> pd.Series:
    """ESPN athlete ids as plain digit strings. The source files store them as floats ("3934719.0"), which would never
    match the ids in ESPN's injury report ("3934719")."""
    return pd.to_numeric(col, errors="coerce").astype("Int64").astype(str)


def load_player_games() -> pd.DataFrame:
    """One row per player per game, including players listed as did-not-play (with ESPN's reason where it exists)."""
    df = _read_all("player_box", PLAYER_BOX_COLS)
    df = df[df.season_type.isin(KEEP_SEASON_TYPES) & df.team_abbreviation.map(is_nba_team)].copy()
    df["team"] = df.team_abbreviation.map(normalize_team)
    df["game_id"] = df.game_id.astype(str)
    df["athlete_id"] = athlete_ids(df.athlete_id)
    df["tipoff"] = pd.to_datetime(df.game_date_time, utc=True)
    df["date"] = _eastern_date(df.game_date_time)
    df["minutes"] = pd.to_numeric(df.minutes, errors="coerce")
    df["did_not_play"] = df.did_not_play.fillna(False).astype(bool)
    df = df.drop(columns=["team_abbreviation", "game_date_time"]).drop_duplicates(subset=["game_id", "athlete_id"])
    return df.sort_values(["tipoff", "game_id", "team"]).reset_index(drop=True)


def load_schedule() -> pd.DataFrame:
    """The full schedule (played and upcoming) from the schedule master file."""
    s = pd.read_parquet(_raw_path("schedule"))
    s = s[s.season_type.isin(KEEP_SEASON_TYPES)].copy()
    s = s[s.home_abbreviation.map(is_nba_team) & s.away_abbreviation.map(is_nba_team)]
    out = pd.DataFrame(
        {
            "game_id": s.game_id.astype(str), "season": s.season, "season_type": s.season_type,
            "tipoff": pd.to_datetime(s.game_date_time, utc=True), "home": s.home_abbreviation.map(normalize_team),
            "away": s.away_abbreviation.map(normalize_team), "completed": s.status_type_completed.fillna(False).astype(bool),
            "neutral_site": s.neutral_site.fillna(False).astype(bool),
        }
    )
    out["date"] = _eastern_date(out.tipoff)
    return out.drop_duplicates("game_id").sort_values("tipoff").reset_index(drop=True)


def upcoming(schedule: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Scheduled games that have not tipped off. The schedule file also lists old postponed games that never completed."""
    now = now or pd.Timestamp.now(tz="UTC")
    return schedule[~schedule.completed & (schedule.tipoff > now)].reset_index(drop=True)


def build_processed() -> dict[str, int]:
    """Rebuild the processed tables the features step reads. Raises DataError if the raw data fails validation."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    team_games = load_team_games()
    schedule_raw = pd.read_parquet(_raw_path("schedule"))
    lines = pd.read_parquet(_raw_path("lines"))
    games = build_games(team_games, schedule_raw, lines)
    players = load_player_games()
    schedule = load_schedule()
    for name, df in (("team_games", team_games), ("games", games), ("player_games", players), ("schedule", schedule)):
        df.to_parquet(PROCESSED_DIR / f"{name}.parquet", index=False)
    return {"games": len(games), "team_games": len(team_games), "player_games": len(players), "upcoming": len(upcoming(schedule))}


def read_processed(name: str) -> pd.DataFrame:
    path = PROCESSED_DIR / f"{name}.parquet"
    if not path.exists():
        raise DataError(f"{path} not found; run `python -m ballknowledge.data refresh`")
    return pd.read_parquet(path)


def main(argv: list[str]) -> int:
    if argv[:1] != ["refresh"]:
        print("usage: python -m ballknowledge.data refresh [--force]")
        return 2
    fetched = refresh(force="--force" in argv)
    print(f"downloaded {fetched}")
    print(f"built {build_processed()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
