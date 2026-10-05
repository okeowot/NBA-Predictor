"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

const KEY = "ballknowledge-intro-v1";

/** Shown once per browser. Storage may be unavailable (private mode), so everything is wrapped. */
export function IntroModal() {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const open = (e?: Event) => {
      const d = ref.current;
      if (!d || d.open) return;
      d.showModal();
      const at = (e as CustomEvent<{ x: number; y: number }> | undefined)?.detail;
      if (at) {
        const r = d.getBoundingClientRect();
        d.style.transformOrigin = `${at.x - r.left}px ${at.y - r.top}px`; // grow from the trigger, not the center
      }
    };
    try {
      if (!localStorage.getItem(KEY)) open();
    } catch {
      /* storage blocked: just don't show it */
    }
    window.addEventListener("ballknowledge-intro", open); // the "How it works" button on the home page
    return () => window.removeEventListener("ballknowledge-intro", open);
  }, []);

  function close() {
    try {
      localStorage.setItem(KEY, "1");
    } catch {
      /* ignore */
    }
    ref.current?.close();
  }

  return (
    <dialog ref={ref} aria-labelledby="intro-title" className="m-auto w-[min(92vw,32rem)] rounded-2xl border border-line bg-surface p-0 shadow-xl">
      <div className="grid gap-4 p-6">
        <h2 id="intro-title" className="text-xl font-bold tracking-[-0.01em]">
          How this works
        </h2>
        <ol className="grid gap-3 text-sm leading-6 text-muted">
          <li>
            <strong className="text-fg">Before tip-off</strong>, the model publishes a win probability, a projected score, and spread and
            total picks for every game, plus projections for key players.
          </li>
          <li>
            <strong className="text-fg">Locked at tip-off.</strong> Once a game starts, its prediction can&apos;t change. Until then it
            updates as injury news comes in.
          </li>
          <li>
            <strong className="text-fg">Graded in public.</strong> Every pick is marked hit, miss or push against the final score, and the
            full record is on the Model page.
          </li>
        </ol>
        <p className="rounded-lg bg-surface-2 p-3 text-sm text-muted">
          The model doesn&apos;t use sportsbook lines. In testing it picks winners nearly as often as the book but has no edge on spreads or
          totals, so treat it as analysis, not betting advice.
        </p>
        <div className="flex flex-wrap justify-end gap-2">
          <Link prefetch={false} href="/model" onClick={close} className="press inline-flex min-h-11 items-center rounded-lg border border-line px-4 text-sm font-medium hover:bg-surface-2">
            See the record
          </Link>
          <button onClick={close} className="press min-h-11 rounded-lg bg-accent px-4 text-sm font-semibold text-accent-fg hover:opacity-90">
            Got it
          </button>
        </div>
      </div>
    </dialog>
  );
}
