// Time windows for browsing a season's games: one day, two days, three days, a week, a month, or the whole season.
// Everything works on YYYY-MM-DD strings through UTC dates, so no time zone can shift a day.

export type View = "day" | "2day" | "3day" | "week" | "month" | "season";

export const VIEWS: { id: View; label: string }[] = [
  { id: "day", label: "Day" },
  { id: "2day", label: "2 days" },
  { id: "3day", label: "3 days" },
  { id: "week", label: "Week" },
  { id: "month", label: "Month" },
  { id: "season", label: "Season" },
];

export const isView = (v: string): v is View => VIEWS.some((x) => x.id === v);

/** Windows up to this many days show full game cards; longer ones switch to a compact table. */
export const CARD_VIEWS: View[] = ["day", "2day", "3day"];

export interface Win {
  view: View;
  start: string; // the window's key and first day (YYYY-MM-DD; "all" for the season view)
  end: string; // last day of the window
  dates: string[]; // game days inside it
}

const DAY_MS = 86_400_000;
const toMs = (d: string) => {
  const [y, m, day] = d.split("-").map(Number);
  return Date.UTC(y, m - 1, day);
};
const fromMs = (ms: number) => new Date(ms).toISOString().slice(0, 10);
const addDays = (d: string, n: number) => fromMs(toMs(d) + n * DAY_MS);

function startOf(view: View, date: string, anchor: string): string {
  if (view === "day") return date;
  if (view === "2day" || view === "3day") {
    const n = view === "2day" ? 2 : 3;
    const k = Math.floor((toMs(date) - toMs(anchor)) / DAY_MS / n);
    return addDays(anchor, k * n);
  }
  if (view === "week") {
    const dow = new Date(toMs(date)).getUTCDay(); // 0 Sunday .. 6 Saturday
    return addDays(date, -((dow + 6) % 7)); // back to Monday
  }
  if (view === "month") return `${date.slice(0, 7)}-01`;
  return "all";
}

function endOf(view: View, start: string, last: string): string {
  if (view === "day") return start;
  if (view === "2day") return addDays(start, 1);
  if (view === "3day") return addDays(start, 2);
  if (view === "week") return addDays(start, 6);
  if (view === "month") {
    const [y, m] = start.split("-").map(Number);
    return fromMs(Date.UTC(y, m, 0)); // day 0 of the next month is the last day of this one
  }
  return last;
}

/** The windows for a view, oldest first, built from a season's game days. Multi-day blocks start at the season's first game day. */
export function buildWindows(dates: string[], view: View): Win[] {
  const sorted = [...dates].sort();
  if (!sorted.length) return [];
  const anchor = sorted[0];
  const last = sorted[sorted.length - 1];
  const map = new Map<string, Win>();
  for (const d of sorted) {
    const start = startOf(view, d, anchor);
    const w = map.get(start) ?? { view, start, end: endOf(view, start, last), dates: [] };
    w.dates.push(d);
    map.set(start, w);
  }
  return [...map.values()];
}

/** The window of `view` that contains `date`, or the nearest one if that date has no games in it. */
export function windowFor(wins: Win[], date: string): Win | undefined {
  return wins.find((w) => date >= w.start && date <= w.end) ?? [...wins].reverse().find((w) => w.start <= date) ?? wins[0];
}

const MON = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric" });
const WD = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric", year: "numeric" });
const MONTH = new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "long", year: "numeric" });
const fmt = (f: Intl.DateTimeFormat, d: string) => f.format(new Date(toMs(d)));

export function windowLabel(w: Win, seasonLabel: string): string {
  if (w.view === "season") return `${seasonLabel} season`;
  if (w.view === "month") return fmt(MONTH, w.start);
  if (w.view === "day") return fmt(WD, w.start);
  if (w.view === "week") return `Week of ${fmt(MON, w.start)}`;
  return `${fmt(MON, w.start)} to ${fmt(MON, w.end)}`;
}
