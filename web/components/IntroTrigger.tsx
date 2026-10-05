"use client";

export function IntroTrigger({ className = "" }: { className?: string }) {
  return (
    <button type="button" className={className}
      onClick={(e) => {
        const r = e.currentTarget.getBoundingClientRect(); // the dialog grows from this button
        window.dispatchEvent(new CustomEvent("ballknowledge-intro", { detail: { x: r.left + r.width / 2, y: r.top + r.height / 2 } }));
      }}
    >
      How it works
    </button>
  );
}
