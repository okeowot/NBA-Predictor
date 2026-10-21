import type { Metadata } from "next";
import { PropsDayView } from "@/components/PropsDayView";
import { listGameDates } from "@/lib/data";
import { dateLabel } from "@/lib/format";

export const dynamicParams = false;

export function generateStaticParams() {
  return listGameDates().map((date) => ({ date }));
}

export async function generateMetadata({ params }: { params: Promise<{ date: string }> }): Promise<Metadata> {
  const { date } = await params;
  return { title: `Player props for ${dateLabel(date, { year: true })}` };
}

export default async function PropsDayPage({ params }: { params: Promise<{ date: string }> }) {
  const { date } = await params;
  return <PropsDayView date={date} />;
}
