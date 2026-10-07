import type { Metadata } from "next";
import { BrowseView } from "@/components/BrowseView";
import { defaultSeason, defaultWindow } from "@/lib/browse";
import { getSeasons } from "@/lib/data";
import { SeasonToggle } from "@/components/SeasonToggle";

export const metadata: Metadata = { title: "Picks", description: "Every prediction, by day, week, month or season, with results." };

export default function PicksPage() {
  const season = defaultSeason();
  const win = season != null ? defaultWindow(season) : null;
  if (season != null && win) return <BrowseView season={season} view="week" start={win.start} />;

  const seasons = getSeasons();
  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-bold tracking-tight">Picks</h1>
      {seasons && season != null && <SeasonToggle seasons={seasons.seasons} current={season} hrefFor={(s) => `/picks/${s}`} />}
      <p className="rounded-2xl border border-dashed border-line p-8 text-center text-muted">No predictions have been published yet.</p>
    </div>
  );
}
