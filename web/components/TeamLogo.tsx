"use client";

import Image from "next/image";
import { useState } from "react";
import { logoUrl, team, textOn } from "@/lib/teams";

/** A team badge: an original roundel in the team’s two colors with its code. If logo files have been added (see LOGO_BASE in lib/site.ts) the logo is
 *  shown directly on the page instead, falling back to the badge if a file is missing, so there is never a broken image. */
export function TeamLogo({ code, size }: { code: string; size: number }) {
  const [failed, setFailed] = useState(false);
  const t = team(code);
  const box = { width: size, height: size };
  const src = logoUrl(code);

  if (failed || !src) {
    const fg = textOn(t.color);
    return (
      <svg aria-hidden viewBox="0 0 40 40" width={size} height={size} className="shrink-0">
        <circle cx="20" cy="20" r="19.5" fill={t.color} />
        <circle cx="20" cy="20" r="16" fill="none" stroke={t.accent} strokeWidth="2.2" />
        <text
          x="20"
          y="20"
          textAnchor="middle"
          dominantBaseline="central"
          fill={fg}
          fontSize={code.length > 2 ? 12.5 : 15}
          fontWeight="800"
          fontFamily="var(--font-geist-sans), system-ui, sans-serif"
          letterSpacing="-0.3"
        >
          {code}
        </text>
      </svg>
    );
  }
  // next/image serves a resized, compressed copy (the source files are ~2400px wide), so pages stay light.
  // `sizes` claims a slot twice as wide as it is drawn, so the browser picks a source with ~2x the pixels
  // (sharp on high-density screens); quality 100 avoids visible compression on the small logos.
  // No backing disc: the logo sits directly on the page. In dark mode a hairline light outline keeps dark logos visible.
  const inner = size;
  return (
    <span aria-hidden style={box} className="grid shrink-0 place-items-center">
      <Image
        src={src}
        alt=""
        width={inner}
        height={inner}
        quality={100}
        sizes={`${inner * 2}px`}
        onError={() => setFailed(true)}
        className="object-contain [filter:var(--logo-filter)]"
        style={{ width: inner, height: inner }}
      />
    </span>
  );
}
