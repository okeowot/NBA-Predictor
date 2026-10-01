"""Network and cache tests (the phase 1 gate). Run with `pytest -m live` after `python -m ballknowledge.data refresh`."""

import pandas as pd
import pytest

from ballknowledge import espn
from ballknowledge.data import read_processed
from ballknowledge.teams import NBA_TEAMS

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def games():
    return read_processed("games")


def test_game_volume_since_2005(games):
    assert (games.season >= 2005).sum() > 28_000
    reg = games[(games.season_type == 2) & games.season.isin(range(2014, 2027)) & ~games.season.isin([2020, 2021, 2012])]
    assert reg.groupby("season").size().min() >= 1220  # a full 82-game season is 1230


def test_only_nba_teams_and_unique_ids(games):
    assert set(games.home) | set(games.away) <= NBA_TEAMS
    assert not games.id.duplicated().any() and not games.game_id.duplicated().any()
    assert (games.margin != 0).all()


def test_relocated_franchises_are_normalized(games):
    assert "NJ" not in set(games.home) and "SEA" not in set(games.home)
    assert ((games.season == 2005) & (games.home == "OKC")).any()  # Seattle's games in 2005 carry the OKC code


def test_closing_lines_have_the_right_sign(games):
    b = games.dropna(subset=["book_spread_home"])
    assert len(b) > 7_000 and b.season.min() == 2020
    assert (-b.book_spread_home).corr(b.margin) > 0.4  # home favored (negative line) means a bigger home margin
    assert ((b.book_spread_home < 0) == b.home_win).mean() > 0.62


def test_player_box_has_dnp_reasons_since_2016():
    p = read_processed("player_games")
    dnp = p[(p.season >= 2016) & p.did_not_play]
    assert len(dnp) > 10_000 and dnp.reason.notna().mean() > 0.999  # 3 of 64,520 are blank


def test_upcoming_schedule_exists():
    s = read_processed("schedule")
    assert (~s.completed & (s.tipoff > pd.Timestamp.now(tz="UTC"))).sum() > 0


def test_espn_injuries_endpoint_parses():
    players = espn.injuries()
    assert players and all(p["team"] in NBA_TEAMS and p["status"] in espn.INJURY_STATUSES for p in players)


def test_espn_scoreboard_endpoint_parses():
    espn.scoreboard("2026-10-22")  # raises ESPNError if the shape changed; an empty list is fine
