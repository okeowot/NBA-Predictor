"""Leak-free pre-game features, one row per game.

Every feature for a game uses only information available before its tip-off: games on earlier dates, prior-season
aggregates, the schedule (rest, travel), and who is available to play (see `availability_from_box`). Sportsbook lines
are kept as `book_*` columns for evaluation but are NOT model inputs, so the model stays independent of the market.

Groups (all opt-out via `build_features(groups=...)`):
  team     rolling team ratings and the four factors (eFG%, turnover, rebounding, free throws, plus 3P%), offense
           and defense, as exponentially weighted averages that carry across seasons
  elo      margin-of-victory Elo, regressed toward the mean each new season
  context  rest, back-to-backs, schedule density, road trips, travel, time zones, altitude, season stage
  players  value of the rotation players available versus missing (the biggest NBA-specific signal)

`tests/test_features.py` proves the no-leak property by rebuilding a date with all later data removed and checking the
features are identical.

    python -m ballknowledge.features build     # writes cache/processed/features.parquet
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from . import data

GROUPS = ("team", "elo", "context", "players")

EWMA_HALFLIFE = 10  # games; carries across seasons so last year informs game 1
EWMA_SHORT = 4
ELO_START = 1500.0
ELO_K = 20.0
ELO_HFA = 100.0
ELO_CARRY = 0.75  # share of last season's rating kept at the start of a new season (the rest returns to the mean)

PLAYER_HALFLIFE = 10  # played games
PLAYER_PRIOR_MIN = 300.0  # minutes of league-average play blended into every player's rate
PLAYER_CAP_MIN = 1500.0  # past this, a player's own rate is trusted fully
CANDIDATE_WINDOW = 12  # team games back in which a player must have appeared to count as part of the rotation
ROTATION_MIN = 8.0  # expected minutes to count as a rotation candidate
MIN_GAMES_FOR_ROTATION = 3  # team games into a season before the player features are defined

META = ["game_id", "id", "season", "season_type", "date", "tipoff", "home", "away"]
TARGETS = ["home_pts", "away_pts", "margin", "total", "home_win"]
BOOK = ["book_spread_home", "book_total", "book_n"]

# Arena coordinates and time zone (0 Eastern, 1 Central, 2 Mountain, 3 Pacific) for the 30 franchises.
ARENAS: dict[str, tuple[float, float, int]] = {
    "ATL": (33.757, -84.396, 0), "BOS": (42.366, -71.062, 0), "BKN": (40.683, -73.975, 0), "CHA": (35.225, -80.839, 0),
    "CHI": (41.881, -87.674, 1), "CLE": (41.497, -81.688, 0), "DAL": (32.790, -96.810, 1), "DEN": (39.749, -105.008, 2),
    "DET": (42.341, -83.055, 0), "GS": (37.768, -122.388, 3), "HOU": (29.751, -95.362, 1), "IND": (39.764, -86.156, 0),
    "LAC": (34.043, -118.267, 3), "LAL": (34.043, -118.267, 3), "MEM": (35.138, -90.051, 1), "MIA": (25.781, -80.187, 0),
    "MIL": (43.045, -87.917, 1), "MIN": (44.980, -93.276, 1), "NO": (29.949, -90.082, 1), "NY": (40.751, -73.994, 0),
    "OKC": (35.463, -97.515, 1), "ORL": (28.539, -81.384, 0), "PHI": (39.901, -75.172, 0), "PHX": (33.446, -112.071, 2),
    "POR": (45.532, -122.667, 3), "SA": (29.427, -98.438, 1), "SAC": (38.580, -121.500, 3), "TOR": (43.643, -79.379, 0),
    "UTAH": (40.768, -111.901, 2), "WSH": (38.898, -77.021, 0),
}
ALTITUDE_TEAMS = {"DEN", "UTAH"}

# Team stats averaged per game. The defense side is what the opponent did against us.
TEAM_STATS = [
    "ortg", "drtg", "pace", "efg", "tov", "orb", "ftr", "fg3p", "fg3r", "ast_r",
    "d_efg", "d_tov", "d_orb", "d_ftr", "d_fg3p", "d_fg3r", "margin", "win",
]
SHORT_STATS = ["ortg", "drtg", "efg", "d_efg", "margin"]


def feature_names(df: pd.DataFrame) -> list[str]:
    """Model input columns of a table returned by build_features."""
    banned = set(META + TARGETS + BOOK)
    return [c for c in df.columns if c not in banned]


# ---------------------------------------------------------------------------------------------------- schedule rows


def with_upcoming(games: pd.DataFrame, schedule: pd.DataFrame) -> pd.DataFrame:
    """Completed games plus the upcoming slate (scores NaN), so schedule features exist for games not yet played."""
    done = set(games.game_id)
    up = data.upcoming(schedule)
    up = up[~up.game_id.isin(done)].copy()
    up["id"] = up.date + "_" + up.away + "_" + up.home
    cols = {c: np.nan for c in ("home_pts", "away_pts", "margin", "total", "home_win", "book_spread_home", "book_total", "book_n")}
    up = up.assign(**cols)[[c for c in games.columns if c in up.columns or c in cols]]
    return pd.concat([games, up], ignore_index=True).sort_values(["tipoff", "game_id"]).reset_index(drop=True)


def team_rows(games: pd.DataFrame) -> pd.DataFrame:
    """Long format, one row per team per game (played or scheduled), numbered in order within each team."""
    base = ["game_id", "date", "tipoff", "season", "season_type"]
    neutral = games["neutral_site"].fillna(False) if "neutral_site" in games else pd.Series(False, index=games.index)
    h = games[base + ["home", "away"]].rename(columns={"home": "team", "away": "opp"}).assign(is_home=True, neutral=neutral.values)
    a = games[base + ["away", "home"]].rename(columns={"away": "team", "home": "opp"}).assign(is_home=False, neutral=neutral.values)
    r = pd.concat([h, a], ignore_index=True).sort_values(["team", "tipoff", "game_id"]).reset_index(drop=True)
    r["idx"] = r.groupby("team").cumcount()
    return r


# ---------------------------------------------------------------------------------------------------- team stats


def box_stats(tg: pd.DataFrame) -> pd.DataFrame:
    """Per team-game rate stats from the box score: ratings per 100 possessions and the four factors, both sides."""
    cols = {
        "fgm": "field_goals_made", "fga": "field_goals_attempted", "tpm": "three_point_field_goals_made",
        "tpa": "three_point_field_goals_attempted", "ftm": "free_throws_made", "fta": "free_throws_attempted",
        "orb": "offensive_rebounds", "drb": "defensive_rebounds", "ast": "assists",
    }
    own = tg[["game_id", "team", "opp", "pts", "opp_pts"] + list(cols.values())].rename(columns={v: k for k, v in cols.items()})
    own["tov"] = tg.total_turnovers.fillna(tg.turnovers).to_numpy()
    side = list(cols) + ["tov"]
    theirs = own[["game_id", "team"] + side].rename(columns={"team": "opp", **{k: f"o_{k}" for k in side}})
    m = own.merge(theirs, on=["game_id", "opp"], how="left")

    poss_own = m.fga + 0.44 * m.fta - m.orb + m.tov
    poss_opp = m.o_fga + 0.44 * m.o_fta - m.o_orb + m.o_tov
    m["pace"] = (poss_own + poss_opp) / 2
    m["ortg"] = 100 * m.pts / m.pace
    m["drtg"] = 100 * m.opp_pts / m.pace

    def factors(p: str, q: str) -> dict[str, pd.Series]:
        """Four factors plus 3-point stats for the side prefixed p, with q the other side."""
        return {
            "efg": (m[p + "fgm"] + 0.5 * m[p + "tpm"]) / m[p + "fga"],
            "tov": m[p + "tov"] / (m[p + "fga"] + 0.44 * m[p + "fta"] + m[p + "tov"]),
            "orb": m[p + "orb"] / (m[p + "orb"] + m[q + "drb"]),
            "ftr": m[p + "fta"] / m[p + "fga"],
            "fg3p": m[p + "tpm"] / m[p + "tpa"].replace(0, np.nan),
            "fg3r": m[p + "tpa"] / m[p + "fga"],
        }

    for k, v in factors("", "o_").items():
        m[k] = v
    for k, v in factors("o_", "").items():
        m["d_" + k] = v
    m["ast_r"] = m.ast / m.fgm
    m["margin"] = m.pts - m.opp_pts
    m["win"] = (m.pts > m.opp_pts).astype(float)
    return m[["game_id", "team"] + TEAM_STATS]


def team_features(rows: pd.DataFrame, stats: pd.DataFrame) -> pd.DataFrame:
    """Exponentially weighted team stats as of each game, using only that team's earlier games."""
    r = rows[["game_id", "team", "season", "idx"]].merge(stats, on=["game_id", "team"], how="left").sort_values(["team", "idx"])
    played = r.ortg.notna()
    out = r[["game_id", "team"]].copy()
    g = r.assign(_played=played)

    def ew(col: str, halflife: float) -> pd.Series:
        # EWMA over played games only, then carried onto later (including unplayed) rows, shifted so a game never sees itself.
        s = g[col].where(g._played)
        inc = s.groupby(g.team).transform(lambda x: x.dropna().ewm(halflife=halflife).mean().reindex(x.index))
        return inc.groupby(g.team).shift(1).groupby(g.team).ffill()

    for c in TEAM_STATS:
        out[f"ew_{c}"] = ew(c, EWMA_HALFLIFE)
    for c in SHORT_STATS:
        out[f"ew4_{c}"] = ew(c, EWMA_SHORT)
    out["ew_net"] = out.ew_ortg - out.ew_drtg
    out["ew4_net"] = out.ew4_ortg - out.ew4_drtg

    # Season to date: games played, win%, and last season's full-season net rating (a prior for early games).
    played_f = g._played.astype(float)
    grp = [g.team, g.season]
    out["gp"] = played_f.groupby(grp).cumsum().groupby(grp).shift(1).fillna(0)
    wins = g.win.fillna(0).where(g._played, 0)
    out["win_pct"] = (wins.groupby(grp).cumsum().groupby(grp).shift(1).fillna(0) / out.gp.replace(0, np.nan)).fillna(0.5)
    net = (g.ortg - g.drtg).where(g._played)
    season_net = net.groupby([g.team, g.season]).mean().rename("prev_net").reset_index()
    season_net["season"] += 1
    out = out.merge(g[["game_id", "team", "season"]], on=["game_id", "team"]).merge(season_net, on=["team", "season"], how="left")
    return out.drop(columns="season")


# ---------------------------------------------------------------------------------------------------- Elo


def elo_ratings(games: pd.DataFrame) -> pd.DataFrame:
    """Pre-game Elo for both teams. Games on one date all see the ratings from before that date."""
    g = games.sort_values(["tipoff", "game_id"])
    rating: dict[str, float] = {}
    season_of: dict[str, int] = {}
    pre = {}

    def current(team: str, season: int) -> float:
        if team not in rating:
            rating[team] = ELO_START
        elif season_of.get(team) != season:
            rating[team] = ELO_CARRY * rating[team] + (1 - ELO_CARRY) * ELO_START
        season_of[team] = season
        return rating[team]

    for _, day in g.groupby("date", sort=True):
        updates = []
        for row in day.itertuples():
            rh, ra = current(row.home, row.season), current(row.away, row.season)
            pre[row.game_id] = (rh, ra)
            if pd.notna(row.home_pts):
                updates.append((row.home, row.away, rh, ra, row.home_pts - row.away_pts, bool(getattr(row, "neutral_site", False))))
        for home, away, rh, ra, mov, neutral in updates:
            diff = rh - ra + (0 if neutral else ELO_HFA)
            exp_home = 1 / (1 + 10 ** (-diff / 400))
            winner_diff = diff if mov > 0 else -diff
            mult = ((abs(mov) + 3) ** 0.8) / (7.5 + 0.006 * winner_diff)
            delta = ELO_K * mult * ((1.0 if mov > 0 else 0.0) - exp_home)
            rating[home] += delta
            rating[away] -= delta
    out = pd.DataFrame([(k, v[0], v[1]) for k, v in pre.items()], columns=["game_id", "home_elo", "away_elo"])
    out["elo_diff"] = out.home_elo - out.away_elo
    out["elo_prob"] = 1 / (1 + 10 ** (-(out.elo_diff + ELO_HFA) / 400))
    return out


# ---------------------------------------------------------------------------------------------------- context


def _haversine_miles(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * 3958.8 * np.arcsin(np.sqrt(a))


def context_features(rows: pd.DataFrame, games: pd.DataFrame) -> pd.DataFrame:
    """Rest, schedule density, road trips and travel for each team in each game, from the schedule alone."""
    r = rows.sort_values(["team", "idx"]).copy()
    r["_day"] = (pd.to_datetime(r.date) - pd.Timestamp("1970-01-01")).dt.days.to_numpy()
    grp = r.groupby("team")
    prev_day = grp._day.shift(1)
    new_season = r.season != grp.season.shift(1)
    r["rest"] = (r._day - prev_day).clip(upper=7).where(~new_season & prev_day.notna(), 7)
    r["b2b"] = (r.rest == 1).astype(int)

    # Games in the last 3 and 6 days (so 3-in-4 and 4-in-6 are games_3d >= 2 and games_6d >= 3).
    g3 = np.zeros(len(r))
    g6 = np.zeros(len(r))
    for _, ix in r.groupby("team").indices.items():
        d = r._day.to_numpy()[ix]
        g3[ix] = np.arange(len(d)) - np.searchsorted(d, d - 3, side="left")
        g6[ix] = np.arange(len(d)) - np.searchsorted(d, d - 6, side="left")
    r["games_3d"], r["games_6d"] = g3, g6

    away_prev = (~r.is_home).astype(int)
    home_prev = r.is_home.astype(int)
    # Consecutive away (or home) games immediately before this one, within the season.
    r["trip_away"] = _consecutive_before(r, away_prev, new_season)
    r["stand_home"] = _consecutive_before(r, home_prev, new_season)

    # Travel: from the previous game's arena (or home, at the start of a season) to this game's arena.
    arena = r.assign(site=np.where(r.is_home, r.team, r.opp))
    prev_site = arena.groupby("team").site.shift(1).where(~new_season, arena.team)
    prev_site = prev_site.fillna(arena.team)
    lat = {k: v[0] for k, v in ARENAS.items()}
    lon = {k: v[1] for k, v in ARENAS.items()}
    zone = {k: v[2] for k, v in ARENAS.items()}
    r["travel_miles"] = _haversine_miles(prev_site.map(lat), prev_site.map(lon), arena.site.map(lat), arena.site.map(lon)).to_numpy()
    r["tz_shift"] = (arena.site.map(zone) - prev_site.map(zone)).to_numpy()  # positive = traveled west
    r["travel_miles"] = r.travel_miles.round(0)
    # Miles over this game and the three before it.
    r["travel_4g"] = (r.travel_miles + r.groupby("team").travel_miles.transform(lambda x: x.shift(1).rolling(3, min_periods=1).sum())).fillna(0)
    return r[["game_id", "team", "rest", "b2b", "games_3d", "games_6d", "trip_away", "stand_home", "travel_miles", "tz_shift", "travel_4g"]]


def _consecutive_before(r: pd.DataFrame, flag: pd.Series, new_season: pd.Series) -> pd.Series:
    """For each row, how many games in a row immediately before it had `flag` set (reset each new season)."""
    out = np.zeros(len(r))
    f = flag.to_numpy()
    ns = new_season.to_numpy()
    team = r.team.to_numpy()
    run = 0
    for i in range(len(r)):
        if i == 0 or team[i] != team[i - 1] or ns[i]:
            run = 0
        elif f[i - 1] == 1:
            run += 1
        else:
            run = 0
        out[i] = run
    return pd.Series(out, index=r.index)


def season_stage(games: pd.DataFrame) -> pd.DataFrame:
    """Days into the season and whether this is the postseason (rest and rotations change in both)."""
    g = games[["game_id", "season", "season_type", "date"]].copy()
    day = pd.to_datetime(g.date)
    first = day.groupby(g.season).transform("min")
    g["season_day"] = (day - first).dt.days
    g["postseason"] = g.season_type.isin([3, 5]).astype(int)
    return g[["game_id", "season_day", "postseason"]]


# ---------------------------------------------------------------------------------------------------- players


def game_score(p: pd.DataFrame) -> pd.Series:
    """Hollinger's Game Score: a box-score estimate of a player's contribution in a game."""
    return (
        p.points + 0.4 * p.field_goals_made - 0.7 * p.field_goals_attempted - 0.4 * (p.free_throws_attempted - p.free_throws_made)
        + 0.7 * p.offensive_rebounds + 0.3 * p.defensive_rebounds + p.steals + 0.7 * p.assists + 0.7 * p.blocks
        - 0.4 * p.fouls - p.turnovers
    )


def player_states(pg: pd.DataFrame) -> pd.DataFrame:
    """Each player's state after each game he played: expected minutes and value above an average player.

    Value is (shrunk Game Score per minute minus the league rate) times expected minutes, in points per game."""
    p = pg[(~pg.did_not_play) & (pg.minutes > 0)].copy()
    p["gmsc"] = game_score(p)
    p = p.sort_values(["athlete_id", "tipoff", "game_id"])

    # League Game Score per minute from strictly earlier dates only.
    by_date = p.groupby("date")[["gmsc", "minutes"]].sum().sort_index()
    cum = by_date.cumsum().shift(1)
    league = (cum.gmsc / cum.minutes).fillna(0.2).rename("league_rate")  # 0.2 only seeds the very first date
    p = p.merge(league, left_on="date", right_index=True, how="left")

    a = p.groupby("athlete_id")
    ew = a[["gmsc", "minutes"]].ewm(halflife=PLAYER_HALFLIFE).mean().reset_index(level=0, drop=True)
    p["ew_min"] = ew.minutes
    p["rate_raw"] = ew.gmsc / ew.minutes
    cum_min = a.minutes.cumsum().clip(upper=PLAYER_CAP_MIN)
    p["rate"] = (p.rate_raw * cum_min + p.league_rate * PLAYER_PRIOR_MIN) / (cum_min + PLAYER_PRIOR_MIN)
    p["val"] = (p.rate - p.league_rate) * p.ew_min

    # If a player's next game is for a different team, stop counting him for the old team from that date on.
    nxt = a[["team", "date"]].shift(-1)
    p["limit_date"] = nxt.date.where(nxt.team != p.team, "9999-12-31").fillna("9999-12-31")
    return p[["game_id", "team", "athlete_id", "date", "ew_min", "val", "limit_date"]]


def availability_from_box(pg: pd.DataFrame) -> pd.DataFrame:
    """Training-time availability: 1 for every player who played in the game (absent players default to 0)."""
    played = pg[(~pg.did_not_play) & (pg.minutes > 0)]
    return played[["game_id", "team", "athlete_id"]].assign(p_play=1.0)


def rotation_candidates(rows: pd.DataFrame, states: pd.DataFrame, only_games: set[str] | None = None) -> pd.DataFrame:
    """Rotation players for every team-game: those who appeared for the team earlier this season within the last
    CANDIDATE_WINDOW team games. For an upcoming game, these are the players that need an availability.
    `only_games` restricts the work to those games (live prediction needs a handful, not 30,000)."""
    idx = rows[["game_id", "team", "idx", "date", "season"]].rename(columns={"game_id": "g_game", "idx": "g_idx", "date": "g_date", "season": "g_season"})
    st = states.merge(rows[["game_id", "team", "idx", "season"]].rename(columns={"idx": "j_idx", "season": "j_season"}), on=["game_id", "team"])
    st = st[st.ew_min >= ROTATION_MIN]
    if only_games is not None:
        idx = idx[idx.g_game.isin(only_games)]
        first = idx.groupby("team").g_idx.min().rename("first_g")
        st = st.merge(first, left_on="team", right_index=True)
        st = st[st.j_idx >= st.first_g - CANDIDATE_WINDOW].drop(columns="first_g")
    c = pd.concat([st.assign(g_idx=st.j_idx + k) for k in range(1, CANDIDATE_WINDOW + 1)], ignore_index=True)
    c = c.merge(idx, on=["team", "g_idx"])
    # Same season only: last season's players who left (or retired) would otherwise look like they are missing.
    c = c[(c.g_date > c.date) & (c.g_date < c.limit_date) & (c.g_season == c.j_season)]
    return c.sort_values("j_idx", ascending=False).drop_duplicates(["team", "g_idx", "athlete_id"]).rename(columns={"g_game": "game_id_g"})


def availability_report_like(pg: pd.DataFrame) -> pd.DataFrame:
    """Availability as an injury report could have told us before tip-off, for training that matches live use.

    Players who played count as available. So do players who sat for "coach's decision": a report does not list a
    healthy scratch, so before the game we would have expected them to play. Anyone who sat for an injury, illness,
    rest, suspension or personal reason is out, as are players with no reason on file (before about 2015)."""
    played = pg[(~pg.did_not_play) & (pg.minutes > 0)]
    healthy_scratch = pg[pg.did_not_play & pg.reason.fillna("").str.upper().str.contains("COACH")]
    out = pd.concat([played, healthy_scratch])[["game_id", "team", "athlete_id"]].drop_duplicates()
    return out.assign(p_play=1.0)


# How likely a player is to play given ESPN's injury status. These are judgment values, not fitted: ESPN keeps no
# injury history, so they cannot be backtested. The frozen injury list stored with each game lets us calibrate them
# against what actually happened after a few weeks of games.
P_PLAY = {"Out": 0.0, "Suspension": 0.0, "Doubtful": 0.1, "Questionable": 0.5, "Day-To-Day": 0.7, "Probable": 0.9}


def availability_from_injuries(candidates: pd.DataFrame, injuries: list[dict], probs: dict[str, float] = P_PLAY) -> pd.DataFrame:
    """Live availability: every rotation candidate is expected to play unless the injury report says otherwise.

    `candidates` comes from rotation_candidates; `injuries` is espn.injuries(). Returns the p_play table that
    build_features expects, with one row per candidate."""
    status = {str(i["playerId"]).split(":")[-1]: i["status"] for i in injuries}
    p = candidates.athlete_id.map(lambda a: probs.get(status.get(a), 1.0))
    return pd.DataFrame({"game_id": candidates.game_id_g.to_numpy(), "team": candidates.team.to_numpy(), "athlete_id": candidates.athlete_id.to_numpy(), "p_play": p.to_numpy()})


def player_features(rows: pd.DataFrame, states: pd.DataFrame, p_play, only_games: set[str] | None = None) -> pd.DataFrame:
    """Rotation strength available versus missing for each team in each game.

    Candidates are players who appeared for the team in its last CANDIDATE_WINDOW games (so long-term injuries drop
    out and the team's own ratings absorb them). `p_play` says how likely each candidate is to play in the game; a
    candidate with no row counts as not playing, so for upcoming games list every candidate explicitly."""
    c = rotation_candidates(rows, states, only_games)
    if callable(p_play):  # live prediction: availability comes from the injury report, which needs the candidates first
        p_play = p_play(c)
    c = c.rename(columns={"game_id_g": "g_game"})
    c = c.merge(p_play.rename(columns={"game_id": "g_game"}), on=["g_game", "team", "athlete_id"], how="left")
    c["p_play"] = c.p_play.fillna(0.0)
    c["avail_val"] = c.val * c.p_play
    c["avail_min"] = c.ew_min * c.p_play
    c["miss"] = 1 - c.p_play

    c["rank"] = c.groupby(["g_game", "team"]).val.rank(method="first", ascending=False)
    top = c["rank"] <= 3
    c["top1_val"] = c.val.where(c["rank"] == 1)
    c["top1_missing"] = c.miss.where(c["rank"] == 1)
    c["top3_missing_val"] = (c.val * c.miss).where(top, 0.0)
    c["top3_avail_val"] = (c.val * c.p_play).where(top, 0.0)
    c["n_rot_missing"] = c.miss.where(c.ew_min >= 15, 0.0)
    c["missing_min"] = c.ew_min * c.miss
    c["missing_val"] = c.val * c.miss
    out = c.groupby(["g_game", "team"], as_index=False).agg(
        full_val=("val", "sum"), avail_val=("avail_val", "sum"), missing_val=("missing_val", "sum"),
        missing_min=("missing_min", "sum"), n_rot_missing=("n_rot_missing", "sum"),
        top1_val=("top1_val", "max"), top1_missing=("top1_missing", "max"),
        top3_missing_val=("top3_missing_val", "sum"), top3_avail_val=("top3_avail_val", "sum"),
    )
    out = out.rename(columns={"g_game": "game_id"})
    # The first games of a season have too few earlier games to define a rotation; leave those features empty.
    gp = rows[["game_id", "team", "idx", "season"]].assign(n_before=lambda d: d.groupby(["team", "season"]).cumcount())
    out = out.merge(gp[["game_id", "team", "n_before"]], on=["game_id", "team"], how="right")
    cols = [col for col in out.columns if col not in ("game_id", "team", "n_before")]
    out.loc[out.n_before < MIN_GAMES_FOR_ROTATION, cols] = np.nan
    return out.drop(columns="n_before")


# ---------------------------------------------------------------------------------------------------- assemble


def build_features(
    games: pd.DataFrame,
    team_games: pd.DataFrame,
    player_games: pd.DataFrame,
    p_play: pd.DataFrame | None = None,
    groups: tuple[str, ...] = GROUPS,
    first_season: int = 2003,
    only_games: set[str] | None = None,
) -> pd.DataFrame:
    """One row per game with every feature computed from information available before tip-off.

    `games` may include upcoming games (scores NaN; see with_upcoming). `team_games` and `player_games` are the played
    history. `p_play` is availability for the games being featurized; by default it is taken from the box scores in
    `player_games`, which is right for training. For upcoming games supply it from the injury report instead."""
    games = games.sort_values(["tipoff", "game_id"]).reset_index(drop=True)
    rows = team_rows(games)
    f = games[META + TARGETS + [c for c in BOOK if c in games.columns]].copy()
    f = f.merge(season_stage(games), on="game_id") if "context" in groups else f

    def attach(per_team: pd.DataFrame, cols: list[str] | None = None) -> None:
        nonlocal f
        cols = cols or [c for c in per_team.columns if c not in ("game_id", "team")]
        h = per_team.rename(columns={c: f"home_{c}" for c in cols}).rename(columns={"team": "home"})
        a = per_team.rename(columns={c: f"away_{c}" for c in cols}).rename(columns={"team": "away"})
        f = f.merge(h, on=["game_id", "home"], how="left").merge(a, on=["game_id", "away"], how="left")

    if "team" in groups:
        tf = team_features(rows, box_stats(team_games))
        attach(tf)
        diffs = {f"ew_{c}_diff": f[f"home_ew_{c}"] - f[f"away_ew_{c}"] for c in
                 ("net", "ortg", "drtg", "efg", "d_efg", "tov", "d_tov", "orb", "d_orb", "ftr", "d_ftr", "fg3p", "d_fg3p", "fg3r", "d_fg3r", "pace", "margin")}
        diffs["ew4_net_diff"] = f.home_ew4_net - f.away_ew4_net
        diffs["prev_net_diff"] = f.home_prev_net - f.away_prev_net
        diffs["win_pct_diff"] = f.home_win_pct - f.away_win_pct
        f = pd.concat([f, pd.DataFrame(diffs)], axis=1)
    if "elo" in groups:
        f = f.merge(elo_ratings(games.assign(neutral_site=games.get("neutral_site", False))), on="game_id", how="left")
    if "context" in groups:
        attach(context_features(rows, games))
        f["rest_diff"] = f.home_rest - f.away_rest
        f["travel_diff"] = f.home_travel_miles - f.away_travel_miles
        f["home_altitude"] = f.home.isin(ALTITUDE_TEAMS).astype(int)
        f["neutral"] = games.set_index("game_id").get("neutral_site", pd.Series(False, index=games.game_id)).reindex(f.game_id).fillna(False).astype(int).to_numpy()
    if "players" in groups:
        if p_play is None:
            p_play = availability_from_box(player_games)
        pf = player_features(rows, player_states(player_games), p_play, only_games)
        attach(pf)
        diffs = {f"{c}_diff": f[f"home_{c}"] - f[f"away_{c}"] for c in ("full_val", "avail_val", "missing_val", "top3_avail_val", "top3_missing_val", "missing_min")}
        f = pd.concat([f, pd.DataFrame(diffs)], axis=1)
    return f[f.season >= first_season].reset_index(drop=True)


def build_all(groups: tuple[str, ...] = GROUPS, availability: str = "box") -> pd.DataFrame:
    """availability: "box" counts everyone who played (perfect hindsight); "report" mimics what an injury report knows."""
    games = read_games_with_upcoming()
    pg = data.read_processed("player_games")
    p_play = availability_report_like(pg) if availability == "report" else None
    return build_features(games, data.read_processed("team_games"), pg, p_play=p_play, groups=groups)


def read_games_with_upcoming() -> pd.DataFrame:
    return with_upcoming(data.read_processed("games"), data.read_processed("schedule"))


def main(argv: list[str]) -> int:
    if argv[:1] != ["build"]:
        print("usage: python -m ballknowledge.features build [--availability report]")
        return 2
    availability = argv[argv.index("--availability") + 1] if "--availability" in argv else "box"
    df = build_all(availability=availability)
    path = data.PROCESSED_DIR / ("features.parquet" if availability == "box" else f"features_{availability}.parquet")
    df.to_parquet(path, index=False)
    print(f"wrote {path}: {len(df)} games, {len(feature_names(df))} features")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
