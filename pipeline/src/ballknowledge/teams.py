"""Team-code normalization. We use ESPN's current abbreviations everywhere (the data and the live feed are both ESPN)."""

from __future__ import annotations

# The 30 current franchises, ESPN abbreviations.
NBA_TEAMS: frozenset[str] = frozenset(
    "ATL BOS BKN CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH".split()
)

# Older ESPN codes for franchises that relocated or renamed. Everything else in the data is already current.
LEGACY_CODES: dict[str, str] = {
    "NJ": "BKN",  # New Jersey Nets -> Brooklyn Nets (2012)
    "SEA": "OKC",  # Seattle SuperSonics -> Oklahoma City Thunder (2008)
}


def normalize_team(code: str) -> str:
    return LEGACY_CODES.get(code, code)


def is_nba_team(code: str) -> bool:
    """True for the 30 NBA franchises. The raw data also holds All-Star, exhibition and international sides."""
    return normalize_team(code) in NBA_TEAMS


EAST: frozenset[str] = frozenset("ATL BOS BKN CHA CHI CLE DET IND MIA MIL NY ORL PHI TOR WSH".split())


def conference(code: str) -> str:
    return "East" if normalize_team(code) in EAST else "West"
