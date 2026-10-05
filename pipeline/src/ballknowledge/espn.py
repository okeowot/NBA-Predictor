"""ESPN client: today's slate with book lines, and the current injury report.

These are unofficial public endpoints, so every call retries, validates the shape it relies on, and raises ESPNError
when something is off. A loud failure beats publishing a prediction made from a half-parsed response.

    python -m ballknowledge.espn injuries     # save today's injury snapshot to web/data/injuries/
    python -m ballknowledge.espn scoreboard 2026-10-22
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from .teams import is_nba_team, normalize_team

BASE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
WEB_DATA = Path(__file__).resolve().parents[3] / "web" / "data"
INJURY_STATUSES = {"Out", "Doubtful", "Questionable", "Day-To-Day", "Probable"}


class ESPNError(RuntimeError):
    pass


def _get_json(path: str, params: dict | None = None, retries: int = 4) -> dict:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            r = requests.get(f"{BASE}/{path}", params=params, timeout=30)
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            last = e
            time.sleep(2**attempt)
    raise ESPNError(f"ESPN {path} failed after {retries} tries: {last}")


def _require(obj: dict, *keys: str, where: str) -> None:
    missing = [k for k in keys if k not in obj]
    if missing:
        raise ESPNError(f"ESPN response changed shape: {where} is missing {missing}")


# ---------------------------------------------------------------------------------------------------- scoreboard


def american_to_prob(odds: str | None) -> float | None:
    """'-175' -> 0.636, '+145' -> 0.408 (raw implied probability, vig included)."""
    if not odds:
        return None
    try:
        n = float(str(odds).replace("+", ""))
    except ValueError:
        return None
    if n == 0:
        return None
    return -n / (-n + 100) if n < 0 else 100 / (n + 100)


def _num(x) -> float | None:
    try:
        return float(str(x).replace("o", "").replace("u", ""))
    except (TypeError, ValueError):
        return None


def parse_odds(competition: dict) -> dict | None:
    """The book line for a game: home spread (negative = home favored), total, and no-vig home win probability."""
    odds = competition.get("odds") or []
    if not odds:
        return None
    o = odds[0]
    home_line = _num(((o.get("pointSpread") or {}).get("home") or {}).get("close", {}).get("line"))
    if home_line is None and o.get("spread") is not None:
        home_fav = bool((o.get("homeTeamOdds") or {}).get("favorite"))
        home_line = -abs(float(o["spread"])) if home_fav else abs(float(o["spread"]))
    total = o.get("overUnder")
    ml = o.get("moneyline") or {}
    ph = american_to_prob(((ml.get("home") or {}).get("close") or {}).get("odds"))
    pa = american_to_prob(((ml.get("away") or {}).get("close") or {}).get("odds"))
    home_prob = ph / (ph + pa) if ph is not None and pa is not None else None
    if home_line is None and total is None and home_prob is None:
        return None
    return {
        "provider": (o.get("provider") or {}).get("name"),
        "spreadHome": home_line,
        "total": float(total) if total is not None else None,
        "homeWinProb": round(home_prob, 4) if home_prob is not None else None,
    }


def parse_scoreboard(doc: dict) -> list[dict]:
    _require(doc, "events", where="scoreboard")
    out = []
    for e in doc["events"]:
        _require(e, "id", "date", "competitions", "status", where="scoreboard event")
        comp = e["competitions"][0]
        _require(comp, "competitors", where="scoreboard competition")
        sides = {c["homeAway"]: c for c in comp["competitors"]}
        if set(sides) != {"home", "away"}:
            raise ESPNError(f"event {e['id']} does not have a home and an away competitor")
        home, away = (normalize_team(sides[k]["team"]["abbreviation"]) for k in ("home", "away"))
        if not (is_nba_team(home) and is_nba_team(away)):
            continue  # exhibition against an international side
        state = e["status"]["type"]["state"]  # pre | in | post
        score = (
            {"home": int(sides["home"]["score"]), "away": int(sides["away"]["score"])}
            if state != "pre" and sides["home"].get("score") not in (None, "")
            else None
        )
        out.append(
            {
                "gameId": str(e["id"]),
                "season": int((e.get("season") or {}).get("year") or 0),
                "tipoff": datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                "seasonType": {1: "preseason", 2: "regular", 3: "playoffs", 5: "playin"}.get((e.get("season") or {}).get("type"), "regular"),
                "home": home,
                "away": away,
                "status": {"pre": "scheduled", "in": "live", "post": "final"}[state],
                "score": score,
                "book": parse_odds(comp),
            }
        )
    return out


def scoreboard(day: str) -> list[dict]:
    """Games on a date (YYYY-MM-DD, the day ESPN groups them under), with book lines where posted."""
    return parse_scoreboard(_get_json("scoreboard", {"dates": day.replace("-", "")}))


# ---------------------------------------------------------------------------------------------------- injuries


def parse_injuries(doc: dict) -> list[dict]:
    _require(doc, "injuries", where="injuries")
    players = []
    for team in doc["injuries"]:
        _require(team, "injuries", where="injuries team")
        for i in team["injuries"]:
            _require(i, "status", "athlete", where="injury entry")
            a = i["athlete"]
            code = normalize_team(((a.get("team") or {}).get("abbreviation")) or "")
            if not is_nba_team(code):
                continue
            if i["status"] not in INJURY_STATUSES:
                raise ESPNError(f"unknown injury status {i['status']!r}; update INJURY_STATUSES after checking what it means")
            players.append(
                {
                    "team": code,
                    "playerId": f"espn:{a.get('id')}",
                    "player": a.get("displayName"),
                    "position": (a.get("position") or {}).get("abbreviation"),
                    "status": i["status"],
                    "note": i.get("shortComment"),
                    "returnDate": ((i.get("details") or {}).get("returnDate")),
                    "updated": i.get("date"),
                }
            )
    return players


def injuries() -> list[dict]:
    return parse_injuries(_get_json("injuries"))


def save_injury_snapshot(players: list[dict], now: datetime | None = None, out_dir: Path | None = None) -> Path:
    """Write web/data/injuries/{eastern date}.json. ESPN only serves the current report, so we keep our own history.
    Re-running on the same day overwrites that day's file with the latest report."""
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
    out_dir = out_dir or WEB_DATA / "injuries"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{day}.json"
    doc = {"date": day, "capturedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "players": players}
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------------------------------- rosters


def parse_roster(doc: dict) -> list[dict]:
    """One team's current roster: id, name, position (G, F or C), years of experience and this season's salary."""
    _require(doc, "athletes", "team", where="roster")
    team = normalize_team(doc["team"]["abbreviation"])
    out = []
    for a in doc["athletes"]:
        _require(a, "id", "displayName", where="roster athlete")
        salary = (a.get("contract") or {}).get("salary")
        if salary is None and a.get("contracts"):
            salary = a["contracts"][0].get("salary")
        out.append(
            {
                "team": team, "playerId": f"espn:{a['id']}", "player": a["displayName"],
                "position": (a.get("position") or {}).get("abbreviation"),
                "experience": (a.get("experience") or {}).get("years"), "salary": float(salary or 0),
            }
        )
    return out


def rosters() -> list[dict]:
    """Current rosters for all 30 teams (30 small requests). Raises ESPNError if the team list changes shape."""
    doc = _get_json("teams")
    try:
        teams = doc["sports"][0]["leagues"][0]["teams"]
    except (KeyError, IndexError) as e:
        raise ESPNError(f"ESPN team list changed shape: {e}") from e
    out: list[dict] = []
    for t in teams:
        code = normalize_team(t["team"]["abbreviation"])
        if is_nba_team(code):
            out += parse_roster(_get_json(f"teams/{t['team']['id']}/roster"))
    if len({r["team"] for r in out}) < 30:
        raise ESPNError(f"expected rosters for 30 teams, got {len({r['team'] for r in out})}")
    return out


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "injuries":
        players = injuries()
        print(f"saved {len(players)} entries to {save_injury_snapshot(players)}")
        return 0
    if cmd == "scoreboard" and len(argv) == 2:
        print(json.dumps(scoreboard(argv[1]), indent=1))
        return 0
    print("usage: python -m ballknowledge.espn injuries | scoreboard YYYY-MM-DD")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
