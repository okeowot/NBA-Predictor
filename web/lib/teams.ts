import { LOGO_BASE, LOGO_EXT } from "./site";

// Static team info keyed by the ESPN abbreviations the pipeline uses. Names and colors; logo files, if present, are looked up by code (see logoUrl).
export interface Team {
  code: string;
  city: string;
  nick: string;
  conf: "East" | "West";
  div: "Atlantic" | "Central" | "Southeast" | "Northwest" | "Pacific" | "Southwest";
  color: string;
  accent: string; // secondary color, used for the badge ring
}

const T = (code: string, city: string, nick: string, conf: Team["conf"], div: Team["div"], color: string, accent: string): Team => ({
  code, city, nick, conf, div, color, accent,
});

export const TEAMS: Record<string, Team> = Object.fromEntries(
  [
    T("BOS", "Boston", "Celtics", "East", "Atlantic", "#007A33", "#BA9653"),
    T("BKN", "Brooklyn", "Nets", "East", "Atlantic", "#111111", "#FFFFFF"),
    T("NY", "New York", "Knicks", "East", "Atlantic", "#006BB6", "#F58426"),
    T("PHI", "Philadelphia", "76ers", "East", "Atlantic", "#006BB6", "#ED174C"),
    T("TOR", "Toronto", "Raptors", "East", "Atlantic", "#CE1141", "#111111"),
    T("CHI", "Chicago", "Bulls", "East", "Central", "#CE1141", "#111111"),
    T("CLE", "Cleveland", "Cavaliers", "East", "Central", "#860038", "#FDBB30"),
    T("DET", "Detroit", "Pistons", "East", "Central", "#C8102E", "#1D42BA"),
    T("IND", "Indiana", "Pacers", "East", "Central", "#002D62", "#FDBB30"),
    T("MIL", "Milwaukee", "Bucks", "East", "Central", "#00471B", "#EEE1C6"),
    T("ATL", "Atlanta", "Hawks", "East", "Southeast", "#E03A3E", "#C1D32F"),
    T("CHA", "Charlotte", "Hornets", "East", "Southeast", "#1D1160", "#00788C"),
    T("MIA", "Miami", "Heat", "East", "Southeast", "#98002E", "#F9A01B"),
    T("ORL", "Orlando", "Magic", "East", "Southeast", "#0077C0", "#C4CED4"),
    T("WSH", "Washington", "Wizards", "East", "Southeast", "#002B5C", "#E31837"),
    T("DEN", "Denver", "Nuggets", "West", "Northwest", "#0E2240", "#FEC524"),
    T("MIN", "Minnesota", "Timberwolves", "West", "Northwest", "#0C2340", "#78BE20"),
    T("OKC", "Oklahoma City", "Thunder", "West", "Northwest", "#007AC1", "#EF3B24"),
    T("POR", "Portland", "Trail Blazers", "West", "Northwest", "#E03A3E", "#111111"),
    T("UTAH", "Utah", "Jazz", "West", "Northwest", "#002B5C", "#F9A01B"),
    T("GS", "Golden State", "Warriors", "West", "Pacific", "#1D428A", "#FFC72C"),
    T("LAC", "Los Angeles", "Clippers", "West", "Pacific", "#C8102E", "#1D428A"),
    T("LAL", "Los Angeles", "Lakers", "West", "Pacific", "#552583", "#FDB927"),
    T("PHX", "Phoenix", "Suns", "West", "Pacific", "#1D1160", "#E56020"),
    T("SAC", "Sacramento", "Kings", "West", "Pacific", "#5A2D81", "#63727A"),
    T("DAL", "Dallas", "Mavericks", "West", "Southwest", "#00538C", "#B8C4CA"),
    T("HOU", "Houston", "Rockets", "West", "Southwest", "#CE1141", "#C4CED4"),
    T("MEM", "Memphis", "Grizzlies", "West", "Southwest", "#5D76A9", "#12173F"),
    T("NO", "New Orleans", "Pelicans", "West", "Southwest", "#0C2340", "#C8102E"),
    T("SA", "San Antonio", "Spurs", "West", "Southwest", "#8A9399", "#111111"),
  ].map((t) => [t.code, t]),
);

export const DIVISIONS: { name: string; conf: "East" | "West"; teams: string[] }[] = (
  [
    ["East", ["Atlantic", "Central", "Southeast"]],
    ["West", ["Northwest", "Pacific", "Southwest"]],
  ] as const
).flatMap(([conf, divs]) =>
  divs.map((div) => ({ name: `${conf} ${div}`, conf, teams: Object.values(TEAMS).filter((t) => t.conf === conf && t.div === div).map((t) => t.code) })),
);

export function team(code: string): Team {
  return TEAMS[code] ?? { code, city: code, nick: code, conf: "East", div: "Atlantic", color: "#5b6b86", accent: "#FFFFFF" };
}

export const teamName = (code: string) => `${team(code).city} ${team(code).nick}`;

/** Black or white, whichever reads better on the team color. */
export function textOn(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.4 ? "#111111" : "#ffffff";
}

/** Where a team's logo file lives, or null when no logos have been added (the default). See LOGO_BASE in lib/site.ts. */
export function logoUrl(code: string): string | null {
  return LOGO_BASE ? `${LOGO_BASE}/${code}.${LOGO_EXT}` : null;
}
