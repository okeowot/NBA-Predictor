// Types for the JSON contract in web/data/SCHEMA.md. Change the schema doc first, then this file.

export type GameStatus = "scheduled" | "live" | "final";
export type SeasonType = "preseason" | "regular" | "playin" | "playoffs";
export type Grade = "hit" | "miss" | "push";

export interface Prediction {
  modelVersion: string;
  frozenAt: string;
  homeWinProb: number;
  projectedScore: { away: number; home: number };
  spread: { pick: string; line: number; prob: number } | null;
  total: { pick: "over" | "under"; line: number; prob: number } | null;
  backfill?: boolean;
}

export interface BookSnapshot {
  homeWinProb: number | null;
  spreadHome: number | null;
  total: number | null;
  asOf: string;
}

export interface GameResult {
  score: { away: number; home: number };
  grades: { winner: Grade | null; spread: Grade | null; total: Grade | null } | null;
}

export interface Game {
  id: string; // {YYYY-MM-DD}_{away}_{home}, date is the US Eastern game date
  tipoff: string;
  seasonType: SeasonType;
  away: string;
  home: string;
  status: GameStatus;
  prediction: Prediction | null;
  book: BookSnapshot | null;
  result: GameResult | null;
  injuries?: { team: string; player: string; status: string }[];
}

export interface GamesDoc {
  season: number;
  date: string;
  generatedAt: string;
  games: Game[];
}

export interface GradeCounts {
  hit: number;
  miss: number;
  push: number;
}

export interface RecordDoc {
  updatedAt: string;
  season: number;
  backfilledGames: number;
  overall: { winner: GradeCounts; spread: GradeCounts; total: GradeCounts };
  byMonth: Record<string, { winner: GradeCounts; spread: GradeCounts; total: GradeCounts }>;
  postseason: { winner: GradeCounts; spread: GradeCounts; total: GradeCounts };
}

export interface ModelDoc {
  champion: string;
  trainedOnGames: number;
  featureCount: number;
  backtest: {
    seasons: string;
    games: number;
    logLoss: number;
    winnerAccuracy: number;
    bookLogLoss?: number;
    bookWinnerAccuracy?: number;
    atsWinRate?: number;
    ouWinRate?: number;
    calibration: { bin: string; predicted: number; actual: number; n: number }[];
  };
  drift: { psiMax: number | null; flagged: string[] };
}
