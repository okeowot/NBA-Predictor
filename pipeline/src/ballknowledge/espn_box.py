"""ESPN game summaries as box scores, in the same columns as the hoopR box-score files.

The hoopR source repo refreshes once a day (about 8am Eastern), so a game that ended last night may be missing from it
when we predict the next one. These helpers fetch finished games from ESPN so rolling ratings are never a day behind.
"""

from __future__ import annotations

import pandas as pd

from .espn import ESPNError, _get_json, _require
from .teams import normalize_team


def _pair(v: str) -> tuple[int, int]:
    made, att = str(v).split("-")
    return int(made), int(att)


def _has_minutes(stats: dict) -> bool:
    try:
        float(stats["minutes"])
        return True
    except (KeyError, TypeError, ValueError):
        return False


def _utc(iso: str) -> pd.Timestamp:
    return pd.Timestamp(iso.replace("Z", "+00:00")).tz_convert("UTC")


def summary_to_box(doc: dict) -> tuple[list[dict], list[dict]]:
    """Team rows and player rows for one finished game, from ESPN's `summary` response."""
    _require(doc, "boxscore", "header", where="summary")
    hdr = doc["header"]
    comp = hdr["competitions"][0]
    if not comp["status"]["type"]["completed"]:
        raise ESPNError(f"game {hdr['id']} is not finished, so there is no final box score")
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    abbr = {k: normalize_team(c["team"]["abbreviation"]) for k, c in sides.items()}
    base = {"game_id": str(hdr["id"]), "season": int(hdr["season"]["year"]), "season_type": int(hdr["season"]["type"]), "game_date_time": _utc(comp["date"])}

    teams, players = [], []
    for t in doc["boxscore"]["teams"]:
        code = normalize_team(t["team"]["abbreviation"])
        side = "home" if code == abbr["home"] else "away"
        other = "away" if side == "home" else "home"
        v = {s["name"]: s["displayValue"] for s in t["statistics"]}
        fgm, fga = _pair(v["fieldGoalsMade-fieldGoalsAttempted"])
        tpm, tpa = _pair(v["threePointFieldGoalsMade-threePointFieldGoalsAttempted"])
        ftm, fta = _pair(v["freeThrowsMade-freeThrowsAttempted"])
        teams.append(
            {
                **base, "team_abbreviation": code, "team_home_away": side, "team_score": int(sides[side]["score"]),
                "opponent_team_abbreviation": abbr[other], "opponent_team_score": int(sides[other]["score"]),
                "assists": int(v["assists"]), "blocks": int(v["blocks"]), "defensive_rebounds": int(v["defensiveRebounds"]),
                "offensive_rebounds": int(v["offensiveRebounds"]), "field_goals_made": fgm, "field_goals_attempted": fga,
                "three_point_field_goals_made": tpm, "three_point_field_goals_attempted": tpa,
                "free_throws_made": ftm, "free_throws_attempted": fta, "steals": int(v["steals"]), "turnovers": int(v["turnovers"]),
                "total_turnovers": int(v["totalTurnovers"]), "fouls": int(v["fouls"]), "fast_break_points": int(v["fastBreakPoints"]),
                "points_in_paint": int(v["pointsInPaint"]), "turnover_points": int(v["turnoverPoints"]), "largest_lead": int(v["largestLead"]),
            }
        )
    if len(teams) != 2:
        raise ESPNError(f"game {hdr['id']} box score has {len(teams)} teams")

    for team in doc["boxscore"]["players"]:
        code = normalize_team(team["team"]["abbreviation"])
        for group in team["statistics"]:
            keys = group["keys"]
            for a in group["athletes"]:
                row = {
                    **base, "athlete_id": str(a["athlete"]["id"]), "athlete_display_name": a["athlete"].get("displayName"),
                    "team_abbreviation": code, "athlete_position_abbreviation": (a["athlete"].get("position") or {}).get("abbreviation"),
                    "starter": bool(a.get("starter")), "did_not_play": bool(a.get("didNotPlay")), "reason": a.get("reason"),
                }
                stats = dict(zip(keys, a.get("stats") or []))
                if stats and not _has_minutes(stats):
                    # Listed with every stat shown as "--" (a scratch or a player who never checked in): he did not play.
                    stats = {}
                    row["did_not_play"] = True
                if stats:
                    fgm, fga = _pair(stats["fieldGoalsMade-fieldGoalsAttempted"])
                    tpm, tpa = _pair(stats["threePointFieldGoalsMade-threePointFieldGoalsAttempted"])
                    ftm, fta = _pair(stats["freeThrowsMade-freeThrowsAttempted"])
                    row.update(
                        {
                            "minutes": float(stats["minutes"]), "points": int(stats["points"]), "rebounds": int(stats["rebounds"]),
                            "assists": int(stats["assists"]), "steals": int(stats["steals"]), "blocks": int(stats["blocks"]),
                            "turnovers": int(stats["turnovers"]), "fouls": int(stats["fouls"]), "plus_minus": stats["plusMinus"],
                            "field_goals_made": fgm, "field_goals_attempted": fga, "three_point_field_goals_made": tpm,
                            "three_point_field_goals_attempted": tpa, "free_throws_made": ftm, "free_throws_attempted": fta,
                            "offensive_rebounds": int(stats["offensiveRebounds"]), "defensive_rebounds": int(stats["defensiveRebounds"]),
                        }
                    )
                players.append(row)
    return teams, players


def box_score(game_id: str) -> tuple[list[dict], list[dict]]:
    return summary_to_box(_get_json("summary", {"event": game_id}))
