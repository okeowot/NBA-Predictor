"""Compare the model's player prop projections with the sportsbook's posted lines (DraftKings, via ESPN).

A line is the book's own forecast of a stat, set so the over and under are about equally likely. So there are two fair
questions to ask of the model: is its projection closer to what happens than the line is, and when it disagrees with the
line, does the side it favors win more often than not? Sportsbooks need about 52.4% to break even at standard prices, so
a side that wins less than that is not an edge even if it beats a coin flip.

Rows are the prop rows from props.replay_season_rows (each has stat, projection, actual and, where the book has one, line).
"""

from __future__ import annotations

import numpy as np

BREAK_EVEN = 0.524
# A "big gap" is a disagreement of at least this share of the line (or this many units for small lines), so a 20 point
# line has to differ by 2 points and a 6 rebound line by 0.9.
BIG_GAP_SHARE = 0.10
MIN_BIG_GAP = {"pts": 1.5, "reb": 0.75, "ast": 0.75, "pra": 2.0}


def _stat_summary(rows: list[dict], stat: str) -> dict | None:
    d = [r for r in rows if r["stat"] == stat and r.get("line") is not None and r.get("actual") is not None]
    if not d:
        return None
    proj = np.array([r["projection"] for r in d], float)
    line = np.array([r["line"] for r in d], float)
    actual = np.array([r["actual"] for r in d], float)

    lean = proj != line
    decided = actual != line  # a push (actual equal to the line) is not a win or a loss
    both = lean & decided
    side_ok = (proj > line) == (actual > line)

    gap = np.abs(proj - line)
    big = both & (gap >= np.maximum(BIG_GAP_SHARE * line, MIN_BIG_GAP.get(stat, 1.0)))

    def rate(mask: np.ndarray) -> float | None:
        return float(side_ok[mask].mean()) if mask.any() else None

    return {
        "n": int(len(d)),
        "maeModel": float(np.abs(actual - proj).mean()),
        "maeBook": float(np.abs(actual - line).mean()),
        "bookOverRate": float((actual[decided] > line[decided]).mean()),  # near 50% by construction
        "modelLeansOver": float((proj[lean] > line[lean]).mean()),
        "sideAccuracy": rate(both),
        "sideGames": int(both.sum()),
        "bigGapAccuracy": rate(big),
        "bigGapGames": int(big.sum()),
    }


def compare(rows: list[dict], stats: tuple[str, ...] = ("pts", "reb", "ast", "pra")) -> dict:
    """Per-stat comparison plus an all-stats total, from replay rows that carry a book line."""
    out = {s: summary for s in stats if (summary := _stat_summary(rows, s))}
    pooled = [r for r in rows if r["stat"] in stats and r.get("line") is not None and r.get("actual") is not None]
    if pooled:
        proj = np.array([r["projection"] for r in pooled], float)
        line = np.array([r["line"] for r in pooled], float)
        actual = np.array([r["actual"] for r in pooled], float)
        both = (proj != line) & (actual != line)
        ok = (proj > line) == (actual > line)
        out["all"] = {"n": int(len(pooled)), "sideAccuracy": float(ok[both].mean()) if both.any() else None, "sideGames": int(both.sum())}
    return out
