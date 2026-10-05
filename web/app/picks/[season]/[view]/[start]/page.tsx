import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { BrowseView } from "@/components/BrowseView";
import { getSeasons, listGameDates } from "@/lib/data";
import { buildWindows, isView, VIEWS, windowLabel } from "@/lib/windows";

export const dynamicParams = false;

export function generateStaticParams() {
  const out: { season: string; view: string; start: string }[] = [];
  for (const s of getSeasons()?.seasons ?? []) {
    const dates = listGameDates(s.season);
    for (const v of VIEWS) for (const w of buildWindows(dates, v.id)) out.push({ season: String(s.season), view: v.id, start: w.start });
  }
  return out;
}

export async function generateMetadata({ params }: { params: Promise<{ season: string; view: string; start: string }> }): Promise<Metadata> {
  const { season, view, start } = await params;
  const info = getSeasons()?.seasons.find((s) => String(s.season) === season);
  if (!info || !isView(view)) return {};
  const win = buildWindows(listGameDates(info.season), view).find((w) => w.start === start);
  return win ? { title: `Picks, ${windowLabel(win, info.label)}` } : {};
}

export default async function BrowsePage({ params }: { params: Promise<{ season: string; view: string; start: string }> }) {
  const { season, view, start } = await params;
  if (!isView(view) || !getSeasons()?.seasons.some((s) => String(s.season) === season)) notFound();
  return <BrowseView season={Number(season)} view={view} start={start} />;
}
