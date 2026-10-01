import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import type { GamesDoc, ModelDoc, RecordDoc } from "./types";

// The web app only reads JSON that the pipeline wrote under web/data; it never runs Python.
const DATA_DIR = path.join(process.cwd(), "data");

function readJson<T>(...parts: string[]): T | null {
  try {
    const file = path.join(DATA_DIR, ...parts);
    return existsSync(file) ? (JSON.parse(readFileSync(file, "utf8")) as T) : null;
  } catch {
    return null;
  }
}

export function getGamesForDate(date: string): GamesDoc | null {
  return readJson<GamesDoc>("games", `${date}.json`);
}

/** Dates that have a games file, oldest first. */
export function listGameDates(): string[] {
  try {
    return readdirSync(path.join(DATA_DIR, "games"))
      .filter((f) => /^\d{4}-\d{2}-\d{2}\.json$/.test(f))
      .map((f) => f.replace(".json", ""))
      .sort();
  } catch {
    return [];
  }
}

export function getRecord(): RecordDoc | null {
  return readJson<RecordDoc>("record.json");
}

export function getModel(): ModelDoc | null {
  return readJson<ModelDoc>("model.json");
}
