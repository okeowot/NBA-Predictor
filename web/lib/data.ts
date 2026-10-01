import { readFileSync } from "node:fs";
import path from "node:path";
import type { GamesDoc } from "./types";

// The web app only reads JSON that the pipeline wrote under web/data; it never runs Python.
const DATA_DIR = path.join(process.cwd(), "data");

export function getGamesForDate(date: string): GamesDoc | null {
  try {
    return JSON.parse(readFileSync(path.join(DATA_DIR, "games", `${date}.json`), "utf8")) as GamesDoc;
  } catch {
    return null;
  }
}
