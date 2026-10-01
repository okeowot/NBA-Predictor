import pandas as pd
import pytest

from ballknowledge.data import DataError, build_games


def _rows(game_id, date, home, away, hp, ap, season=2026):
    base = {"game_id": game_id, "season": season, "season_type": 2, "tipoff": pd.Timestamp(f"{date}T23:00Z"), "date": date}
    return [
        {**base, "team": home, "opp": away, "is_home": True, "pts": float(hp), "opp_pts": float(ap)},
        {**base, "team": away, "opp": home, "is_home": False, "pts": float(ap), "opp_pts": float(hp)},
    ]


def test_build_games_pairs_home_and_away():
    tg = pd.DataFrame(_rows("1", "2026-01-05", "BOS", "NY", 110, 100) + _rows("2", "2026-01-06", "LAL", "GS", 99, 105))
    g = build_games(tg)
    first = g.iloc[0]
    assert first.id == "2026-01-05_NY_BOS"
    assert first.home == "BOS" and first.away == "NY" and first.home_win and first.margin == 10 and first.total == 210
    assert not g.iloc[1].home_win


def test_build_games_attaches_lines_with_home_sign():
    tg = pd.DataFrame(_rows("1", "2026-01-05", "BOS", "NY", 110, 100))
    lines = pd.DataFrame({"game_id": [1], "home_point": [-4.5], "over_under": [220.5], "n_books": [8]})
    g = build_games(tg, lines=lines)
    assert g.iloc[0].book_spread_home == -4.5 and g.iloc[0].book_total == 220.5


def test_build_games_fails_loudly_on_a_one_sided_game():
    tg = pd.DataFrame(_rows("1", "2026-01-05", "BOS", "NY", 110, 100)[:1])
    with pytest.raises(DataError):
        build_games(tg)
