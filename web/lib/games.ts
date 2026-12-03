import type { BookSnapshot, Game, Tallies } from "./types";

/** The book's name for labels: the provider saved with the line (e.g. DraftKings), or "Sportsbook" when it was not recorded. */
export function bookName(book?: BookSnapshot | null): string {
  return book?.provider || "Sportsbook";
}

/** The model's straight-up pick and its probability. */
export function winnerPick(g: Game): { team: string; prob: number } | null {
  if (!g.prediction) return null;
  const p = g.prediction.homeWinProb;
  return p >= 0.5 ? { team: g.home, prob: p } : { team: g.away, prob: 1 - p };
}

/** Flag games where the model and the sportsbook disagree about the favorite, or by 12+ points of probability. */
export const DIFFERS_GAP = 0.12;

export function differsFromBook(g: Game): boolean {
  const m = g.prediction?.homeWinProb;
  const b = g.book?.homeWinProb;
  if (m == null || b == null) return false;
  return m >= 0.5 !== b >= 0.5 || Math.abs(m - b) >= DIFFERS_GAP;
}

export function emptyTallies(): Tallies {
  const z = () => ({ hit: 0, miss: 0, push: 0 });
  return { winner: z(), spread: z(), total: z() };
}

export const KINDS = [
  { key: "winner", label: "Winners" },
  { key: "spread", label: "Spread" },
  { key: "total", label: "Over/under" },
] as const;

export const STAT_LABELS: Record<string, string> = {
  min: "Minutes",
  pts: "Points",
  reb: "Rebounds",
  ast: "Assists",
  pra: "Pts + reb + ast",
  fg3m: "Threes made",
};

/** Injury statuses that mean the player is unlikely to play, for sorting and tone. */
export const OUT_STATUSES = ["Out", "Suspension", "Doubtful"];

/** Hit, miss and push counts over a set of games, for the record tiles of any window. */
export function tallyGames(games: Game[]): Tallies {
  const t = emptyTallies();
  for (const g of games) {
    const gr = g.result?.grades;
    if (!gr) continue;
    for (const k of ["winner", "spread", "total"] as const) if (gr[k]) t[k][gr[k]!] += 1;
  }
  return t;
}
