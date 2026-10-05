"use client";

import { useSyncExternalStore } from "react";
import { stampET } from "@/lib/format";

const STALE_AFTER_HOURS = 36; // the data refreshes several times a day, so a day and a half without one means the job is failing
const subscribe = () => () => {};

/** Warns when the data files are old (the refresh job may be failing). Evaluated in the browser so it stays honest between deploys. */
export function StaleBanner({ updatedAt }: { updatedAt: string }) {
  const stale = useSyncExternalStore(
    subscribe,
    () => Date.now() - new Date(updatedAt).getTime() > STALE_AFTER_HOURS * 3600 * 1000,
    () => false, // never shown in the server render, so there is no hydration mismatch
  );
  if (!stale) return null;
  return (
    <div role="status" className="border-b border-line bg-push-soft px-4 py-2 text-center text-sm text-push">
      This data may be out of date. It was last refreshed {stampET(updatedAt)}.
    </div>
  );
}
