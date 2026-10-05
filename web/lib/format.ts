import type { Tally } from "./types";

const TIP = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  weekday: "short",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
});

/** "Tue, Oct 22, 7:30 PM ET" (always Eastern, so server and client agree). */
export function tipoffET(iso: string): string {
  const p = Object.fromEntries(TIP.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.weekday}, ${p.month} ${p.day}, ${p.hour}:${p.minute} ${p.dayPeriod} ET`;
}

const CLOCK = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hour: "numeric", minute: "2-digit" });
export const clockET = (iso: string) => `${CLOCK.format(new Date(iso))} ET`;

const STAMP = new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
export const stampET = (iso: string) => `${STAMP.format(new Date(iso))} ET`;

/** A YYYY-MM-DD game date as "Tue, Oct 22". Built from the parts so no time zone shifts it. */
export function dateLabel(date: string, opts: { year?: boolean } = {}): string {
  const [y, m, d] = date.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d, 12));
  return new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric", ...(opts.year ? { year: "numeric" } : {}) }).format(dt);
}

export function monthLabel(ym: string): string {
  const [y, m] = ym.split("-").map(Number);
  return new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "long", year: "numeric" }).format(new Date(Date.UTC(y, m - 1, 1, 12)));
}

/** Today's date in US Eastern as YYYY-MM-DD. */
export function todayET(now: Date = new Date()): string {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(now).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}`;
}

export const pct = (p: number | null | undefined, digits = 0) => (p == null ? "n/a" : `${(p * 100).toFixed(digits)}%`);

/** Spread line as bettors write it: -3.5, +3.5, PK. */
export function line(n: number): string {
  if (n === 0) return "PK";
  return n > 0 ? `+${n}` : `${n}`;
}

export const tallyText = (t: Tally) => `${t.hit}-${t.miss}${t.push ? `-${t.push}` : ""}`;

export function tallyPct(t: Tally): number | null {
  const n = t.hit + t.miss;
  return n ? t.hit / n : null;
}

export function ordinal(n: number): string {
  const v = n % 100;
  if (v >= 11 && v <= 13) return `${n}th`;
  return `${n}${["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
}

export const num = (n: number, digits = 1) => n.toFixed(digits);
export const signed = (n: number, digits = 1) => `${n > 0 ? "+" : n < 0 ? "-" : ""}${Math.abs(n).toFixed(digits)}`;
