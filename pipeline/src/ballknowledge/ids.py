"""Game id helpers. The id is `{YYYY-MM-DD}_{away}_{home}`, the date being the US Eastern date of tip-off."""

from __future__ import annotations


def game_id(date: str, away: str, home: str) -> str:
    return f"{date}_{away}_{home}"


def parse_game_id(gid: str) -> tuple[str, str, str]:
    date, away, home = gid.split("_")
    return date, away, home
