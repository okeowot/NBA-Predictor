from ballknowledge.teams import NBA_TEAMS, is_nba_team, normalize_team


def test_thirty_franchises():
    assert len(NBA_TEAMS) == 30


def test_legacy_codes_map_to_current_franchise():
    assert normalize_team("NJ") == "BKN"
    assert normalize_team("SEA") == "OKC"
    assert normalize_team("BOS") == "BOS"


def test_non_nba_sides_are_rejected():
    for code in ("EAST", "WEST", "USA", "LEB", "STARS", "GIA"):
        assert not is_nba_team(code)
    assert is_nba_team("NJ") and is_nba_team("SEA")
