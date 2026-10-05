import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { TeamView } from "@/components/TeamView";
import { getSeasons } from "@/lib/data";
import { TEAMS } from "@/lib/teams";

export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(TEAMS).flatMap((code) => (getSeasons()?.seasons ?? []).map((s) => ({ code, season: String(s.season) })));
}

export async function generateMetadata({ params }: { params: Promise<{ code: string; season: string }> }): Promise<Metadata> {
  const { code, season } = await params;
  const t = TEAMS[code];
  const info = getSeasons()?.seasons.find((s) => String(s.season) === season);
  return t && info ? { title: `${t.city} ${t.nick}, ${info.label}` } : {};
}

export default async function TeamSeasonPage({ params }: { params: Promise<{ code: string; season: string }> }) {
  const { code, season } = await params;
  if (!TEAMS[code] || !getSeasons()?.seasons.some((s) => String(s.season) === season)) notFound();
  return <TeamView code={code} season={Number(season)} />;
}
