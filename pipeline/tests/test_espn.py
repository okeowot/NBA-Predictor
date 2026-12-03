import json
from datetime import datetime, timezone

import pytest

from ballknowledge.espn import ESPNError, american_to_prob, parse_injuries, parse_odds, parse_scoreboard, save_injury_snapshot


def _event(state="pre", odds=None, home="PHI", away="CLE"):
    comp = {
        "competitors": [
            {"homeAway": "home", "team": {"abbreviation": home}, "score": "0" if state == "pre" else "101"},
            {"homeAway": "away", "team": {"abbreviation": away}, "score": "0" if state == "pre" else "99"},
        ]
    }
    if odds:
        comp["odds"] = [odds]
    return {"id": "401", "date": "2026-10-22T23:00Z", "season": {"type": 2}, "status": {"type": {"state": state}}, "competitions": [comp]}


ODDS = {
    "provider": {"name": "DraftKings"},
    "spread": -4.5,
    "overUnder": 233.5,
    "homeTeamOdds": {"favorite": True},
    "moneyline": {"home": {"close": {"odds": "-175"}}, "away": {"close": {"odds": "+145"}}},
    "pointSpread": {"home": {"close": {"line": "-4.5"}}},
}


def test_american_odds_to_probability():
    assert american_to_prob("-175") == pytest.approx(0.6364, abs=1e-3)
    assert american_to_prob("+145") == pytest.approx(0.4082, abs=1e-3)
    assert american_to_prob(None) is None


def test_parse_odds_gives_home_line_total_and_no_vig_probability():
    o = parse_odds({"odds": [ODDS]})
    assert o["spreadHome"] == -4.5 and o["total"] == 233.5
    assert 0.60 < o["homeWinProb"] < 0.62  # vig removed, so below the raw 0.636


def test_parse_odds_falls_back_to_spread_and_favorite_flag():
    o = {k: v for k, v in ODDS.items() if k != "pointSpread"}
    assert parse_odds({"odds": [o]})["spreadHome"] == -4.5
    away_fav = {**o, "homeTeamOdds": {"favorite": False}}
    assert parse_odds({"odds": [away_fav]})["spreadHome"] == 4.5


def test_parse_scoreboard_scheduled_and_final():
    games = parse_scoreboard({"events": [_event("pre", ODDS), _event("post")]})
    assert games[0]["status"] == "scheduled" and games[0]["score"] is None and games[0]["book"]["total"] == 233.5
    assert games[0]["tipoff"] == "2026-10-22T23:00Z"
    assert games[1]["status"] == "final" and games[1]["score"] == {"home": 101, "away": 99}


def test_parse_scoreboard_skips_exhibitions_and_rejects_bad_shape():
    assert parse_scoreboard({"events": [_event(away="USA")]}) == []
    with pytest.raises(ESPNError):
        parse_scoreboard({"games": []})


def _injuries_doc(status="Out"):
    return {"injuries": [{"displayName": "Atlanta Hawks", "injuries": [
        {"status": status, "date": "2026-09-21T19:50Z", "shortComment": "ACL",
         "athlete": {"id": "5105571", "displayName": "Henri Veesaar", "position": {"abbreviation": "C"}, "team": {"abbreviation": "ATL"}},
         "details": {"returnDate": "2027-07-01"}}]}]}


def test_parse_injuries():
    p = parse_injuries(_injuries_doc())
    assert p == [{"team": "ATL", "playerId": "espn:5105571", "player": "Henri Veesaar", "position": "C", "status": "Out",
                  "note": "ACL", "returnDate": "2027-07-01", "updated": "2026-09-21T19:50Z"}]


def test_parse_injuries_accepts_suspension_as_not_playing():
    p = parse_injuries(_injuries_doc("Suspension"))
    assert p[0]["status"] == "Suspension"
    from ballknowledge.features import P_PLAY
    assert P_PLAY["Suspension"] == 0.0


def test_parse_injuries_rejects_unknown_status():
    with pytest.raises(ESPNError):
        parse_injuries(_injuries_doc("Suspended"))


def test_snapshot_uses_eastern_date_and_overwrites(tmp_path):
    now = datetime(2026, 10, 23, 2, 30, tzinfo=timezone.utc)  # still Oct 22 in New York
    path = save_injury_snapshot(parse_injuries(_injuries_doc()), now=now, out_dir=tmp_path)
    assert path.name == "2026-10-22.json"
    assert json.loads(path.read_text())["players"][0]["player"] == "Henri Veesaar"


def test_get_json_rides_out_a_few_empty_responses(monkeypatch):
    from ballknowledge import espn

    calls = []

    class Resp:
        def __init__(self, ok):
            self.ok = ok

        def raise_for_status(self):
            pass

        def json(self):
            if not self.ok:
                raise ValueError("Expecting value: line 1 column 1 (char 0)")  # an empty body
            return {"events": []}

    def fake_get(url, params=None, timeout=None):
        calls.append(url)
        return Resp(len(calls) > 4)  # four empty answers in a row, then a good one

    sleeps = []
    monkeypatch.setattr(espn.requests, "get", fake_get)
    monkeypatch.setattr(espn.time, "sleep", sleeps.append)
    assert espn._get_json("scoreboard") == {"events": []}
    assert len(calls) == 5 and sleeps == [1, 2, 4, 8]


def test_get_json_gives_up_after_the_last_try_without_a_pointless_wait(monkeypatch):
    from ballknowledge import espn

    class Bad:
        def raise_for_status(self):
            pass

        def json(self):
            raise ValueError("empty")

    sleeps = []
    monkeypatch.setattr(espn.requests, "get", lambda *a, **k: Bad())
    monkeypatch.setattr(espn.time, "sleep", sleeps.append)
    with pytest.raises(espn.ESPNError):
        espn._get_json("scoreboard")
    assert len(sleeps) == espn.RETRIES - 1
