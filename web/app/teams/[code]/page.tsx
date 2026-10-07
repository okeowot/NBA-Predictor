import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { TeamView } from "@/components/TeamView";
import { currentSeason } from "@/lib/data";
import { TEAMS } from "@/lib/teams";

export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(TEAMS).map((code) => ({ code }));
}

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }): Promise<Metadata> {
  const { code } = await params;
  const t = TEAMS[code];
  return t ? { title: `${t.city} ${t.nick}`, description: `${t.city} ${t.nick} ratings, schedule and our predictions.` } : {};
}

export default async function TeamPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const season = currentSeason();
  if (!TEAMS[code] || season == null) notFound();
  return <TeamView code={code} season={season} />;
}
