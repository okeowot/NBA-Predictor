"""Checks on the real data (the phase 2 gate). Needs `python -m ballknowledge.data refresh`. Run with `pytest -m live`."""

import numpy as np
import pandas as pd
import pytest

from ballknowledge import data
from ballknowledge import features as F

pytestmark = pytest.mark.live

HISTORY_FROM = 2017  # leakage tests rebuild on seasons >= this so each rebuild is quick; 2018+ is what gets compared
SCORE_COLS = ["home_pts", "away_pts", "margin", "total", "home_win"]


@pytest.fixture(scope="module")
def raw():
    games = F.read_games_with_upcoming()
    tg, pg = data.read_processed("team_games"), data.read_processed("player_games")
    return {"games": games[games.season >= HISTORY_FROM].copy(), "tg": tg[tg.season >= HISTORY_FROM].copy(), "pg": pg[pg.season >= HISTORY_FROM].copy()}


@pytest.fixture(scope="module")
def full(raw):
    return F.build_features(raw["games"], raw["tg"], raw["pg"], first_season=HISTORY_FROM + 1)


@pytest.fixture(scope="module")
def everything():
    return F.build_all()


def test_feature_count_and_no_forbidden_columns(everything):
    names = F.feature_names(everything)
    assert 100 <= len(names) <= 140
    assert not set(names) & set(F.META + F.TARGETS + F.BOOK)
    assert not any(n.startswith("book_") for n in names)  # the market is never a model input
    for must in ("home_ew_fg3p", "away_ew_d_fg3p", "ew_fg3p_diff", "home_ew_fg3r"):
        assert must in names  # 3-point % is part of the four factors


def test_targets_are_null_only_for_unplayed_games(everything):
    unplayed = everything.home_pts.isna()
    assert everything[~unplayed][F.TARGETS].notna().all().all()
    assert everything[unplayed].tipoff.min() > pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=3)


def test_no_unexpected_nan_holes(everything):
    d = everything[everything.home_pts.notna() & (everything.season >= 2004)]
    names = F.feature_names(d)
    nan_rate = d[names].isna().mean()
    # Documented holes: prev_net is empty for a team's first season, and the player features are empty for each
    # team's first 3 games of a season. Anything else may only be a handful of expansion-team rows.
    allowed = {c for c in names if "prev_net" in c} | {c for c in names if any(k in c for k in ("full_val", "avail_val", "missing", "top1", "top3", "n_rot"))}
    unexpected = nan_rate[~nan_rate.index.isin(allowed)]
    assert unexpected.max() < 0.001, unexpected.sort_values().tail(5)
    assert nan_rate[list(allowed)].max() < 0.06


def test_signals_have_the_right_sign_and_size(everything):
    e = everything[everything.home_pts.notna() & (everything.season >= 2010)]
    assert e.elo_diff.corr(e.margin) > 0.35
    assert e.ew_net_diff.corr(e.margin) > 0.35
    assert e.avail_val_diff.corr(e.margin) > 0.3
    assert ((e.elo_prob > 0.5) == e.home_win).mean() > 0.63
    # A back-to-back costs the tired side about a point or two.
    away_tired = e[(e.away_b2b == 1) & (e.home_b2b == 0)].margin.mean()
    neither = e[(e.away_b2b == 0) & (e.home_b2b == 0)].margin.mean()
    assert away_tired - neither > 0.8
    # Context columns are in sensible ranges.
    assert e.home_rest.between(0, 7).all() and e.home_tz_shift.between(-3, 3).all()
    assert e.home_travel_miles.between(0, 3000).all()


def test_ratings_and_context_exist_for_upcoming_games(everything):
    up = everything[everything.home_pts.isna()]
    assert len(up) > 1000
    for c in ("home_ew_net", "away_ew_net", "home_elo", "away_elo", "home_rest", "season_day"):
        assert up[c].notna().all(), c


@pytest.mark.parametrize("date", ["2019-01-15", "2022-11-30", "2024-03-12", "2025-12-20"])
def test_no_leakage_rebuild_a_date_from_the_past_only(raw, full, date):
    """Rebuild one date with every score, box score and game from that date onward removed. The features for that
    date's games must be identical, which proves nothing from the game itself or later leaks in. Availability for the
    date's own games is allowed: it is the pre-game injury and inactive information, supplied separately."""
    target = raw["games"][raw["games"].date == date]
    assert len(target), "no games on that date"
    ids = set(target.game_id)

    games = raw["games"][raw["games"].date <= date].copy()
    games.loc[games.game_id.isin(ids), SCORE_COLS + ["book_spread_home", "book_total", "book_n"]] = np.nan
    tg = raw["tg"][raw["tg"].date < date]
    pg = raw["pg"][raw["pg"].date < date]
    p_play = F.availability_from_box(raw["pg"][raw["pg"].game_id.isin(ids)])

    trunc = F.build_features(games, tg, pg, p_play=p_play, first_season=HISTORY_FROM + 1)
    cols = F.feature_names(full)
    a = full[full.game_id.isin(ids)].set_index("game_id")[cols].sort_index()
    b = trunc[trunc.game_id.isin(ids)].set_index("game_id")[cols].sort_index()
    assert len(a) == len(ids)
    pd.testing.assert_frame_equal(a, b, check_dtype=False, rtol=1e-9, atol=1e-9)
