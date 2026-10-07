// Types for the JSON contract in web/data/SCHEMA.md. Change the schema doc first, then this file.

export type GameStatus = "scheduled" | "live" | "final";
export type SeasonType = "regular" | "playin" | "playoffs";
export type Grade = "hit" | "miss" | "push";
export type PropGrade = "hit" | "miss" | "void";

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
  provider?: string; // the book ESPN quoted when the line was saved (e.g. DraftKings); absent on older games and 2020+ replays
  asOf: string;
}

export interface Grades {
  winner: Grade | null;
  spread: Grade | null;
  total: Grade | null;
}

export interface GameResult {
  score: { away: number; home: number };
  grades: Grades | null;
}

export interface InjuryEntry {
  team: string;
  player: string;
  status: string;
}

export interface Game {
  id: string; // {YYYY-MM-DD}_{away}_{home}, the date is the US Eastern game date
  tipoff: string;
  seasonType: SeasonType;
  away: string;
  home: string;
  status: GameStatus;
  prediction: Prediction | null;
  book: BookSnapshot | null;
  result: GameResult | null;
  injuries?: InjuryEntry[];
}

export interface GamesDoc {
  season: number;
  date: string;
  generatedAt: string;
  games: Game[];
}

export interface Tally {
  hit: number;
  miss: number;
  push: number;
}
export interface Tallies {
  winner: Tally;
  spread: Tally;
  total: Tally;
}

export interface RecordDoc {
  updatedAt: string;
  season: number;
  backfilledGames: number;
  overall: Tallies;
  byMonth: Record<string, Tallies>;
  postseason: Tallies;
}

export interface CalibrationBin {
  bin: string;
  predicted: number;
  actual: number;
  n: number;
}

export interface ModelDoc {
  champion: string;
  trainedOnGames: number;
  featureCount: number;
  backtest: {
    seasons: string;
    scope?: string;
    games: number;
    logLoss: number;
    brier?: number;
    winnerAccuracy: number;
    bookGames?: number;
    bookWinnerAccuracy?: number;
    bookLogLoss?: number;
    modelLogLossOnBookGames?: number;
    modelAccuracyOnBookGames?: number;
    atsWinRate?: number;
    ouWinRate?: number;
    breakEven: number;
    marginRmse: number;
    totalRmse: number;
    bookSpreadRmse?: number;
    bookTotalRmse?: number;
    modelSpreadRmseOnBookGames?: number;
    modelTotalRmseOnBookGames?: number;
    calibration: CalibrationBin[];
    bySeason: { season: number; games: number; logLoss: number; winnerAccuracy: number; bookWinnerAccuracy?: number; atsWinRate?: number }[];
    postseason?: { games: number; logLoss: number; winnerAccuracy: number };
  };
  drift: { psiMax: number | null; flagged: string[] };
}

export interface MetaDoc {
  updatedAt: string;
  season: number;
  champion: string | null;
}

export interface StandingsDoc {
  season: number;
  updatedAt: string;
  teams: { team: string; conference: "East" | "West"; w: number; l: number; pf: number; pa: number }[];
}

export interface ScheduleGame {
  id: string;
  date: string;
  tipoff: string;
  away: string;
  home: string;
  seasonType: SeasonType;
  status: GameStatus;
  score: { away: number; home: number } | null;
}
export interface ScheduleDoc {
  season: number;
  updatedAt: string;
  games: ScheduleGame[];
}

export interface TeamLeader {
  player: string;
  playerId: string;
  value: number;
  gp: number;
}
export interface TeamSeason {
  gp: number;
  w: number;
  l: number;
  pts: number;
  oppPts: number;
  ortg: number;
  drtg: number;
  net: number;
  pace: number;
  efg: number;
  tov: number;
  orb: number;
  ftr: number;
  fg3p: number;
  fg3r: number;
  d_efg: number;
  d_tov: number;
  d_orb: number;
  d_ftr: number;
  d_fg3p: number;
  d_fg3r: number;
  ranks: Record<string, number>;
  leaders: { pts: TeamLeader[]; reb: TeamLeader[]; ast: TeamLeader[] };
}
export interface TeamsDoc {
  season: number;
  updatedAt: string;
  teams: Record<string, TeamSeason>;
}

export type PropStat = "min" | "pts" | "reb" | "ast" | "pra";
export interface PropRow {
  player: string;
  playerId: string;
  team: string;
  position: string | null;
  stat: PropStat;
  projection: number;
  basis?: "model" | "position average"; // position average = a rookie or new player with no usable history
  line?: number; // the sportsbook's posted over/under line (DraftKings via ESPN), when there is one
  actual: number | null;
  grade: PropGrade | null;
}
export interface PropsDoc {
  gameId: string;
  modelVersion: string;
  frozenAt: string;
  backfill?: boolean; // a replay: projected after the fact by a model trained only on earlier seasons
  props: PropRow[];
}

export interface PropsModelDoc {
  version: string;
  published: string[];
  rookie?: { n: number; mae: Record<string, number>; baselineMae: Record<string, number>; reachRate: Record<string, number> };
  stats: Record<string, { n: number; model: { mae: number; rmse: number }; baseline: { mae: number; rmse: number }; maeGain: number; reachRate: number; publish: boolean }>;
}
export interface PropsRecordDoc {
  updatedAt: string;
  season: number;
  byStat: Record<string, { hit: number; miss: number; void: number; hitRate: number | null; mae: number | null }>;
  byStatNew?: Record<string, { hit: number; miss: number; void: number; hitRate: number | null; mae: number | null }>;
}

export interface SeasonsDoc {
  current: number;
  seasons: { season: number; label: string; gameDays: number }[];
}

export interface PropsVsBookStat {
  n: number;
  maeModel: number;
  maeBook: number;
  bookOverRate: number;
  modelLeansOver: number;
  sideAccuracy: number | null;
  sideGames: number;
  bigGapAccuracy: number | null;
  bigGapGames: number;
}
export interface PropsVsBookDoc {
  season: number;
  source: string;
  games: number;
  lines: number;
  updatedAt: string;
  stats: Record<string, PropsVsBookStat> & { all?: { n: number; sideAccuracy: number | null; sideGames: number } };
}
