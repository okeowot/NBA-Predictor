import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { BrowseView } from "@/components/BrowseView";
import { defaultWindow } from "@/lib/browse";
import { getSeasons } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return (getSeasons()?.seasons ?? []).map((s) => ({ season: String(s.season) }));
}

export async function generateMetadata({ params }: { params: Promise<{ season: string }> }): Promise<Metadata> {
  const { season } = await params;
  const info = getSeasons()?.seasons.find((s) => String(s.season) === season);
  return { title: info ? `Picks, ${info.label}` : "Picks" };
}

export default async function SeasonPicksPage({ params }: { params: Promise<{ season: string }> }) {
  const { season: raw } = await params;
  const season = Number(raw);
  if (!getSeasons()?.seasons.some((s) => s.season === season)) notFound();
  const win = defaultWindow(season);
  // A season with no games yet (the new one, before opening night) renders the empty state through BrowseView.
  return <BrowseView season={season} view="week" start={win?.start ?? "all"} />;
}
