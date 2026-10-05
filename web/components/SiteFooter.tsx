import Link from "next/link";
import { stampET } from "@/lib/format";
import { REPO_URL, SITE_NAME } from "@/lib/site";

export function SiteFooter({ updatedAt }: { updatedAt: string | null }) {
  return (
    <footer className="border-t border-line bg-surface-2/60">
      <div className="mx-auto grid max-w-5xl gap-3 px-4 py-8 text-sm text-muted sm:px-6">
        <p>
          {SITE_NAME} is an independent project, not affiliated with the NBA, ESPN or any sportsbook. Predictions are analysis and
          entertainment, not betting advice. The model never sees sportsbook lines. Team names are trademarks of their respective owners and
          are used for identification only.
        </p>
        <p>
          Data from{" "}
          <a className="underline underline-offset-2 hover:text-fg" href="https://github.com/sportsdataverse/hoopR-nba-data" target="_blank" rel="noreferrer">
            hoopR NBA data
          </a>{" "}
          (SportsDataverse,{" "}
          <a className="underline underline-offset-2 hover:text-fg" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">
            CC BY 4.0
          </a>
          , modified) and ESPN&apos;s public scoreboard and injury feeds. See{" "}
          <Link prefetch={false} className="underline underline-offset-2 hover:text-fg" href="/about">
            About
          </Link>{" "}
          for methods and limits.
        </p>
        <p className="flex flex-wrap gap-x-4 gap-y-1">
          {updatedAt && <span>Data updated {stampET(updatedAt)}</span>}
          <a className="inline-block py-3 underline underline-offset-2 hover:text-fg" href={REPO_URL} target="_blank" rel="noreferrer">
            Source code
          </a>
        </p>
      </div>
    </footer>
  );
}
