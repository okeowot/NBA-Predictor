import type { Metadata } from "next";
import { DayView } from "@/components/DayView";
import { listGameDates } from "@/lib/data";
import { dateLabel } from "@/lib/format";

export const dynamicParams = false;

export function generateStaticParams() {
  return listGameDates().map((date) => ({ date }));
}

export async function generateMetadata({ params }: { params: Promise<{ date: string }> }): Promise<Metadata> {
  const { date } = await params;
  return { title: `Games on ${dateLabel(date, { year: true })}` };
}

export default async function DayPage({ params }: { params: Promise<{ date: string }> }) {
  const { date } = await params;
  return <DayView date={date} />;
}
