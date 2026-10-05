import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import type { Game, GamesDoc, MetaDoc, ModelDoc, PropsDoc, PropsModelDoc, PropsRecordDoc, RecordDoc, ScheduleDoc, StandingsDoc, TeamsDoc } from "./types";
import { todayET } from "./format";

// The web app only reads JSON that the pipeline wrote under web/data; it never runs Python.
// BALLKNOWLEDGE_DATA_DIR points at another folder (used to preview with replayed data without touching the real files).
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
export const getRecord = () => readJson<RecordDoc>("record.json");
export const getModel = () => readJson<ModelDoc>("model.json");
export const getStandings = () => readJson<StandingsDoc>("standings.json");
export const getSchedule = () => readJson<ScheduleDoc>("schedule.json");
export const getTeams = () => readJson<TeamsDoc>("teams.json");
export const getPropsModel = () => readJson<PropsModelDoc>("props_model.json");
export const getPropsRecord = () => readJson<PropsRecordDoc>("props_record.json");
export const getProps = (gameId: string) => readJson<PropsDoc>("props", `${gameId}.json`);
export const getGamesForDate = (date: string) => readJson<GamesDoc>("games", `${date}.json`);

/** Dates that have a games file, oldest first. */
export function listGameDates(): string[] {
  try {
    return readdirSync(path.join(/*turbopackIgnore: true*/ DATA_DIR, "games"))
      .filter((f) => /^\d{4}-\d{2}-\d{2}\.json$/.test(f))
      .map((f) => f.replace(".json", ""))
      .sort();
  } catch {
    return [];
  }
}

/** Every published game (all dates), oldest first. */
export function getAllGames(): Game[] {
  return listGameDates().flatMap((d) => getGamesForDate(d)?.games ?? []);
}

export function getGame(id: string): Game | null {
  const date = id.slice(0, 10);
  return getGamesForDate(date)?.games.find((g) => g.id === id) ?? null;
}

/** The date the home page shows: today if it has games, else the next date with games, else the latest past one. */
export function getFocusDate(now: Date = new Date()): string | null {
  const dates = listGameDates();
  if (!dates.length) return null;
  const today = todayET(now);
  return dates.find((d) => d >= today) ?? dates[dates.length - 1];
}

/** The first scheduled game of the season that has not been played, for the pre-season countdown. */
export function getNextScheduled(now: Date = new Date()) {
  const s = getSchedule();
  if (!s) return null;
  const t = now.getTime();
  return s.games.find((g) => g.status === "scheduled" && new Date(g.tipoff).getTime() > t) ?? null;
}
