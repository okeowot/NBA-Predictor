from ballknowledge.ids import game_id, parse_game_id


def test_game_id_round_trip():
    gid = game_id("2026-10-22", "BOS", "NYK")
    assert gid == "2026-10-22_BOS_NYK"
    assert parse_game_id(gid) == ("2026-10-22", "BOS", "NYK")
