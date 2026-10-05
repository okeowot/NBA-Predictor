import { currentSeason, getSeasons, listGameDates } from "./data";
import { todayET } from "./format";
import { buildWindows, type View, windowFor } from "./windows";

/** The season the Picks page opens on: the current one once it has games, otherwise the latest season that does. */
export function defaultSeason(): number | null {
  const seasons = getSeasons();
  if (!seasons) return null;
  const cur = currentSeason();
  if (cur != null && listGameDates(cur).length) return cur;
  return seasons.seasons.find((s) => listGameDates(s.season).length)?.season ?? cur;
}

/** The window a season opens on: the one holding today (or the next game day) for the current season, the latest otherwise. */
export function defaultWindow(season: number, view: View = "week") {
  const dates = listGameDates(season);
  const wins = buildWindows(dates, view);
  if (!wins.length) return null;
  if (season === currentSeason()) {
    const today = todayET();
    const day = dates.find((d) => d >= today) ?? dates[dates.length - 1];
    return windowFor(wins, day) ?? wins[wins.length - 1];
  }
  return wins[wins.length - 1];
}
