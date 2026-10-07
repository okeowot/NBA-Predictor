import type { Metadata } from "next";
import { StandingsView } from "@/components/StandingsView";
import { currentSeason } from "@/lib/data";

export const metadata: Metadata = { title: "Standings", description: "Regular-season records by conference." };

export default function StandingsPage() {
  const season = currentSeason();
  if (season == null) return <p className="text-muted">Standings aren&apos;t published yet.</p>;
  return <StandingsView season={season} />;
}
