import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import type { Game, GamesDoc, MetaDoc, ModelDoc, PropsDoc, PropsModelDoc, PropsRecordDoc, PropsVsBookDoc, RecordDoc, ScheduleDoc, SeasonsDoc, StandingsDoc, TeamsDoc } from "./types";
import { todayET } from "./format";

// The web app only reads JSON that the pipeline wrote under web/data; it never runs Python.
// BALLKNOWLEDGE_DATA_DIR points at another folder (used to preview with other data without touching the real files).
const DATA_DIR = process.env.BALLKNOWLEDGE_DATA_DIR || path.join(process.cwd(), "data");

function readJson<T>(...parts: string[]): T | null {
  try {
    const file = path.join(/*turbopackIgnore: true*/ DATA_DIR, ...parts);
    return existsSync(file) ? (JSON.parse(readFileSync(file, "utf8")) as T) : null;
  } catch {
    return null;
  }
}

export const getMeta = () => readJson<MetaDoc>("meta.json");
export const getModel = () => readJson<ModelDoc>("model.json");
export const getPropsModel = () => readJson<PropsModelDoc>("props_model.json");
export const getProps = (gameId: string) => readJson<PropsDoc>("props", `${gameId}.json`);
export const getGamesForDate = (date: string) => readJson<GamesDoc>("games", `${date}.json`);

// ------------------------------------------------------------------------------------------------ seasons

export const getSeasons = () => readJson<SeasonsDoc>("seasons.json");

/** The current season (the one the record and standings describe), or null before anything is published. */
export function currentSeason(): number | null {
  return getSeasons()?.current ?? null;
}

const bySeason = <T,>(file: string) => (season?: number): T | null => {
  const s = season ?? currentSeason();
  return s == null ? null : readJson<T>("seasons", String(s), file);
};
export const getRecord = bySeason<RecordDoc>("record.json");
export const getPropsRecord = bySeason<PropsRecordDoc>("props_record.json");
export const getPropsVsBook = bySeason<PropsVsBookDoc>("props_vs_book.json");
export const getStandings = bySeason<StandingsDoc>("standings.json");
export const getSchedule = bySeason<ScheduleDoc>("schedule.json");

/** Team ratings for a season, or, with no season given, for the latest season that has them (before the new season starts
 *  that is last season). The returned doc says which season it is. */
export function getTeams(season?: number): TeamsDoc | null {
  if (season != null) return readJson<TeamsDoc>("seasons", String(season), "teams.json");
  const cur = currentSeason();
  if (cur == null) return null;
  for (let s = cur; s >= cur - 3; s--) {
    const t = readJson<TeamsDoc>("seasons", String(s), "teams.json");
    if (t) return t;
  }
  return null;
}

// ------------------------------------------------------------------------------------------------ games

let dateSeason: Map<string, number> | null = null;

/** date -> season for every published games file, read once. */
function dateIndex(): Map<string, number> {
  if (dateSeason) return dateSeason;
  const m = new Map<string, number>();
  try {
    for (const f of readdirSync(path.join(/*turbopackIgnore: true*/ DATA_DIR, "games"))) {
      if (!/^\d{4}-\d{2}-\d{2}\.json$/.test(f)) continue;
      const date = f.replace(".json", "");
      const doc = getGamesForDate(date);
      if (doc) m.set(date, doc.season);
    }
  } catch {
    /* no games folder yet */
  }
  dateSeason = m;
  return m;
}

/** Dates that have a games file, oldest first, optionally for one season. */
export function listGameDates(season?: number): string[] {
  return [...dateIndex().entries()]
    .filter(([, s]) => season == null || s === season)
    .map(([d]) => d)
    .sort();
}

/** Every published game, oldest first, optionally for one season. */
export function getAllGames(season?: number): Game[] {
  return listGameDates(season).flatMap((d) => getGamesForDate(d)?.games ?? []);
}

export function getGame(id: string): Game | null {
  const date = id.slice(0, 10);
  return getGamesForDate(date)?.games.find((g) => g.id === id) ?? null;
}

/** The date the home page shows: today if the current season has games then, else its next date, else its latest.
 *  Null before the current season has any published games, so the home page shows the countdown. */
export function getFocusDate(now: Date = new Date()): string | null {
  const cur = currentSeason();
  const dates = listGameDates(cur ?? undefined);
  if (cur == null || !dates.length) return null;
  const today = todayET(now);
  return dates.find((d) => d >= today) ?? dates[dates.length - 1];
}

/** The first scheduled game of the current season that has not been played, for the pre-season countdown. */
export function getNextScheduled(now: Date = new Date()) {
  const s = getSchedule();
  if (!s) return null;
  const t = now.getTime();
  return s.games.find((g) => g.status === "scheduled" && new Date(g.tipoff).getTime() > t) ?? null;
}
