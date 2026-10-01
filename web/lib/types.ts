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
}

export interface GamesDoc {
  season: number;
  date: string;
  generatedAt: string;
  sample?: boolean; // true only for placeholder data that is not a real prediction
  games: Game[];
}
