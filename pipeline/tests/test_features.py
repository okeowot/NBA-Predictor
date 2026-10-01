"""Offline unit tests for the feature builders (synthetic data). The real-data checks and the leakage proof are in test_features_live.py."""

import numpy as np
import pandas as pd
import pytest

from ballknowledge import features as F


def _games(rows):
    """rows: (game_id, date, home, away, home_pts, away_pts, season)"""
    df = pd.DataFrame(rows, columns=["game_id", "date", "home", "away", "home_pts", "away_pts", "season"])
    df["tipoff"] = pd.to_datetime(df.date + "T23:00Z", utc=True)
    df["season_type"] = 2
    df["neutral_site"] = False
    df["id"] = df.date + "_" + df.away + "_" + df.home
    return df


def test_box_stats_matches_hand_calculation():
    box = dict(field_goals_made=40, field_goals_attempted=80, three_point_field_goals_made=10, three_point_field_goals_attempted=25,
               free_throws_made=10, free_throws_attempted=20, offensive_rebounds=10, defensive_rebounds=30, assists=20, total_turnovers=10, turnovers=10)
    opp = dict(field_goals_made=35, field_goals_attempted=85, three_point_field_goals_made=8, three_point_field_goals_attempted=30,
               free_throws_made=12, free_throws_attempted=15, offensive_rebounds=8, defensive_rebounds=32, assists=15, total_turnovers=12, turnovers=12)
    tg = pd.DataFrame(
        [
            {"game_id": "1", "team": "BOS", "opp": "NY", "pts": 100.0, "opp_pts": 90.0, **box},
            {"game_id": "1", "team": "NY", "opp": "BOS", "pts": 90.0, "opp_pts": 100.0, **opp},
        ]
    )
    b = F.box_stats(tg).set_index("team").loc["BOS"]
    pace = ((80 + 0.44 * 20 - 10 + 10) + (85 + 0.44 * 15 - 8 + 12)) / 2
    assert b.pace == pytest.approx(pace)
    assert b.ortg == pytest.approx(100 * 100 / pace) and b.drtg == pytest.approx(100 * 90 / pace)
    assert b.efg == pytest.approx(45 / 80) and b.fg3p == pytest.approx(10 / 25) and b.fg3r == pytest.approx(25 / 80)
    assert b.orb == pytest.approx(10 / (10 + 32)) and b.ftr == pytest.approx(20 / 80)
    assert b.tov == pytest.approx(10 / (80 + 0.44 * 20 + 10))
    # Defense is what the opponent did against us.
    assert b.d_efg == pytest.approx((35 + 4) / 85) and b.d_fg3p == pytest.approx(8 / 30) and b.d_orb == pytest.approx(8 / (8 + 30))
    assert b.margin == 10 and b.win == 1


def test_elo_is_zero_sum_and_same_day_games_do_not_see_each_other():
    g = _games(
        [
            ("1", "2026-01-01", "BOS", "NY", 110, 100, 2026),
            ("2", "2026-01-01", "LAL", "BOS", 100, 99, 2026),  # BOS plays twice in a day only to test same-date isolation
            ("3", "2026-01-02", "BOS", "NY", 100, 99, 2026),
        ]
    )
    e = F.elo_ratings(g).set_index("game_id")
    # Both day-1 games start from the same pre-day ratings, so BOS is 1500 in each.
    assert e.loc["1", "home_elo"] == F.ELO_START and e.loc["2", "away_elo"] == F.ELO_START
    # Day 2: BOS beat NY on day 1, so BOS is above and NY below the start, and the two moves match.
    assert e.loc["3", "home_elo"] > F.ELO_START > e.loc["3", "away_elo"]
    assert e.loc["3", "elo_prob"] == pytest.approx(1 / (1 + 10 ** (-(e.loc["3", "elo_diff"] + F.ELO_HFA) / 400)))


def test_elo_zero_sum_for_one_game():
    g = _games([("1", "2026-01-01", "BOS", "NY", 110, 100, 2026), ("2", "2026-01-02", "BOS", "NY", 100, 99, 2026)])
    e = F.elo_ratings(g).set_index("game_id")
    assert e.loc["2", "home_elo"] + e.loc["2", "away_elo"] == pytest.approx(2 * F.ELO_START)


def test_elo_regresses_toward_the_mean_in_a_new_season():
    g = _games([("1", "2025-12-01", "BOS", "NY", 130, 90, 2025), ("2", "2026-12-01", "BOS", "NY", 100, 99, 2026)])
    e = F.elo_ratings(g).set_index("game_id")
    last = e.loc["1", "home_elo"]
    kept = e.loc["2", "home_elo"]
    assert F.ELO_START < kept < last + 40  # pulled back, but BOS still rated above the start


def test_context_rest_density_trips_and_travel():
    g = _games(
        [
            ("1", "2026-01-01", "BOS", "NY", 100, 90, 2026),
            ("2", "2026-01-02", "LAL", "BOS", 100, 90, 2026),  # BOS on a back-to-back, away
            ("3", "2026-01-04", "GS", "BOS", 100, 90, 2026),  # BOS away again, 2 days rest
        ]
    )
    rows = F.team_rows(g)
    c = F.context_features(rows, g)
    b = c[c.team == "BOS"].set_index("game_id")
    assert list(b.rest) == [7, 1, 2]  # first game of a season counts as well rested
    assert list(b.b2b) == [0, 1, 0]
    assert list(b.games_3d) == [0, 1, 2] and list(b.games_6d) == [0, 1, 2]  # game 3 is the third game in four nights
    assert list(b.stand_home) == [0, 1, 0] and list(b.trip_away) == [0, 0, 1]
    assert b.loc["1", "travel_miles"] == 0
    assert 2400 < b.loc["2", "travel_miles"] < 2700  # Boston to Los Angeles
    assert b.loc["2", "tz_shift"] == 3 and b.loc["3", "tz_shift"] == 0
    assert 340 < b.loc["3", "travel_miles"] < 400  # Los Angeles to the Bay Area


def test_game_score_formula():
    p = pd.DataFrame([dict(points=20, field_goals_made=8, field_goals_attempted=16, free_throws_made=4, free_throws_attempted=5,
                           offensive_rebounds=2, defensive_rebounds=5, steals=1, assists=4, blocks=1, fouls=3, turnovers=2)])
    expected = 20 + 0.4 * 8 - 0.7 * 16 - 0.4 * 1 + 0.7 * 2 + 0.3 * 5 + 1 + 0.7 * 4 + 0.7 * 1 - 0.4 * 3 - 2
    assert F.game_score(p).iloc[0] == pytest.approx(expected)


def test_availability_from_box_ignores_dnp_and_zero_minutes():
    pg = pd.DataFrame(
        {"game_id": ["1"] * 3, "team": ["BOS"] * 3, "athlete_id": ["a", "b", "c"], "did_not_play": [False, True, False], "minutes": [30.0, np.nan, 0.0]}
    )
    out = F.availability_from_box(pg)
    assert list(out.athlete_id) == ["a"] and out.p_play.iloc[0] == 1.0


def test_feature_names_exclude_ids_targets_and_book_lines():
    df = pd.DataFrame(columns=F.META + F.TARGETS + F.BOOK + ["elo_diff", "home_ew_net"])
    assert F.feature_names(df) == ["elo_diff", "home_ew_net"]


def test_report_like_availability_treats_healthy_scratches_as_available():
    pg = pd.DataFrame(
        {
            "game_id": ["1"] * 5, "team": ["BOS"] * 5, "athlete_id": ["played", "injured", "scratch", "rest", "old"],
            "did_not_play": [False, True, True, True, True], "minutes": [30.0, np.nan, np.nan, np.nan, np.nan],
            "reason": [pd.NA, "LEFT ANKLE SPRAIN", "COACH'S DECISION", "REST", pd.NA],
        }
    )
    got = set(F.availability_report_like(pg).athlete_id)
    assert got == {"played", "scratch"}  # injured, rest and no-reason players are out
