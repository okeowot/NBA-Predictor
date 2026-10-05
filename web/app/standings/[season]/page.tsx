import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { StandingsView } from "@/components/StandingsView";
import { getSeasons } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return (getSeasons()?.seasons ?? []).map((s) => ({ season: String(s.season) }));
}

export async function generateMetadata({ params }: { params: Promise<{ season: string }> }): Promise<Metadata> {
  const { season } = await params;
  const info = getSeasons()?.seasons.find((s) => String(s.season) === season);
  return { title: info ? `Standings, ${info.label}` : "Standings" };
}

export default async function SeasonStandingsPage({ params }: { params: Promise<{ season: string }> }) {
  const { season } = await params;
  if (!getSeasons()?.seasons.some((s) => String(s.season) === season)) notFound();
  return <StandingsView season={Number(season)} />;
}
