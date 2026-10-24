import pandas as pd
import pytest

from ballknowledge import data
from ballknowledge.espn import ESPNError
from ballknowledge.espn_box import summary_to_box


def _stat(name, value):
    return {"name": name, "displayValue": value}


def _team(abbr, **over):
    s = {
        "fieldGoalsMade-fieldGoalsAttempted": "40-85", "threePointFieldGoalsMade-threePointFieldGoalsAttempted": "12-33",
        "freeThrowsMade-freeThrowsAttempted": "18-22", "offensiveRebounds": "9", "defensiveRebounds": "33", "assists": "24",
        "steals": "7", "blocks": "4", "turnovers": "11", "totalTurnovers": "13", "fouls": "19", "fastBreakPoints": "14",
        "pointsInPaint": "44", "turnoverPoints": "16", "largestLead": "12",
    }
    s.update(over)
    return {"team": {"abbreviation": abbr}, "statistics": [_stat(k, v) for k, v in s.items()]}


KEYS = [
    "minutes", "points", "fieldGoalsMade-fieldGoalsAttempted", "threePointFieldGoalsMade-threePointFieldGoalsAttempted",
    "freeThrowsMade-freeThrowsAttempted", "rebounds", "assists", "turnovers", "steals", "blocks", "offensiveRebounds",
    "defensiveRebounds", "fouls", "plusMinus",
]


def _players(abbr, n):
    return {
        "team": {"abbreviation": abbr},
        "statistics": [
            {
                "keys": KEYS,
                "athletes": [
                    {"athlete": {"id": f"{n}1", "displayName": "Starter", "position": {"abbreviation": "G"}}, "starter": True, "didNotPlay": False,
                     "reason": "", "stats": ["34", "22", "8-17", "3-7", "3-4", "5", "6", "2", "1", "0", "1", "4", "2", "+7"]},
                    {"athlete": {"id": f"{n}2", "displayName": "Hurt", "position": {"abbreviation": "F"}}, "starter": False, "didNotPlay": True,
                     "reason": "LEFT KNEE", "stats": []},
                ],
            }
        ],
    }


def _doc(completed=True, gid="401"):
    return {
        "header": {
            "id": gid, "season": {"year": 2027, "type": 2},
            "competitions": [
                {
                    "date": "2026-10-23T00:30Z", "status": {"type": {"completed": completed}},
                    "competitors": [
                        {"homeAway": "home", "score": "112", "team": {"abbreviation": "NY"}},
                        {"homeAway": "away", "score": "105", "team": {"abbreviation": "BOS"}},
                    ],
                }
            ],
        },
        "boxscore": {"teams": [_team("BOS"), _team("NY", assists="30")], "players": [_players("BOS", 2), _players("NY", 1)]},
    }


def test_summary_parses_team_and_player_rows():
    teams, players = summary_to_box(_doc())
    ny = next(t for t in teams if t["team_abbreviation"] == "NY")
    assert ny["team_home_away"] == "home" and ny["team_score"] == 112 and ny["opponent_team_score"] == 105
    assert ny["opponent_team_abbreviation"] == "BOS"
    assert ny["field_goals_made"] == 40 and ny["field_goals_attempted"] == 85 and ny["three_point_field_goals_attempted"] == 33
    assert ny["total_turnovers"] == 13 and ny["assists"] == 30 and ny["season"] == 2027 and ny["season_type"] == 2
    assert ny["game_date_time"] == pd.Timestamp("2026-10-23T00:30Z")
    starter = next(p for p in players if p["athlete_id"] == "11" and p["team_abbreviation"] == "NY")
    assert starter["minutes"] == 34 and starter["points"] == 22 and starter["field_goals_attempted"] == 17
    assert starter["three_point_field_goals_made"] == 3
    hurt = next(p for p in players if p["athlete_id"] == "12")
    assert hurt["did_not_play"] is True and hurt["reason"] == "LEFT KNEE" and "minutes" not in hurt


def test_unfinished_game_is_rejected():
    with pytest.raises(ESPNError):
        summary_to_box(_doc(completed=False))


@pytest.fixture
def raw_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "RAW_DIR", tmp_path)
    return tmp_path


def test_patch_adds_only_missing_games_and_prefers_the_source_files(raw_dir):
    t, p = summary_to_box(_doc(gid="401"))
    pd.DataFrame(t).to_parquet(raw_dir / "team_box_2027.parquet", index=False)
    pd.DataFrame(p).to_parquet(raw_dir / "player_box_2027.parquet", index=False)
    calls = []

    def fetch(gid):
        calls.append(gid)
        return summary_to_box(_doc(gid=gid))

    assert data.patch_games(["401", "402", "402"], fetch=fetch) == ["402"]  # 401 is already in the source files
    assert calls == ["402"]
    assert data.patch_games(["402"], fetch=fetch) == []  # already patched, no second fetch
    tg = data._read_all("team_box", data.TEAM_BOX_COLS)
    assert set(tg.game_id.astype(str)) == {"401", "402"} and len(tg) == 4
    pg = data._read_all("player_box", data.PLAYER_BOX_COLS)
    assert len(pg) == 8 and pg.reason.notna().any()
    # Once the source files catch up, the patched copy of that game is ignored instead of double counted.
    pd.DataFrame(summary_to_box(_doc(gid="402"))[0]).to_parquet(raw_dir / "team_box_2026.parquet", index=False)
    tg = data._read_all("team_box", data.TEAM_BOX_COLS)
    assert tg.game_id.astype(str).value_counts().max() == 2


def test_athlete_ids_become_plain_digit_strings():
    out = data.athlete_ids(pd.Series([3934719.0, 12.0, float("nan")]))
    assert list(out[:2]) == ["3934719", "12"]


def test_a_player_listed_with_dashes_is_recorded_as_not_playing():
    # ESPN sometimes lists a scratched player with stats ["--", "--", ...] instead of an empty list; it crashed the refresh.
    doc = _doc()
    doc["boxscore"]["players"][0]["statistics"][0]["athletes"].append(
        {"athlete": {"id": "299", "displayName": "Dashes", "position": {"abbreviation": "C"}}, "starter": False, "didNotPlay": False,
         "reason": "", "stats": ["--"] * len(KEYS)}
    )
    _, players = summary_to_box(doc)
    dashes = next(p for p in players if p["athlete_id"] == "299")
    assert dashes["did_not_play"] is True and "minutes" not in dashes
    assert any(p["athlete_display_name"] == "Starter" and p["minutes"] == 34 for p in players)  # the rest still parse
