import type { Metadata } from "next";
import { PropsDayView } from "@/components/PropsDayView";
import { getFocusDate } from "@/lib/data";

export const metadata: Metadata = { title: "Player props", description: "Today's player stat projections for every game." };

export default function PropsHome() {
  const focus = getFocusDate();
  if (!focus) {
    return (
      <p className="rounded-2xl border border-dashed border-line p-10 text-center text-muted">
        No player props have been published yet. Check back once the season&apos;s first games are projected.
      </p>
    );
  }
  return <PropsDayView date={focus} />;
}
