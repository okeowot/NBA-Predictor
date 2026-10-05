import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { SiteHeader } from "@/components/SiteHeader";
import { SiteFooter } from "@/components/SiteFooter";
import { StaleBanner } from "@/components/StaleBanner";
import { IntroModal } from "@/components/IntroModal";
import { getMeta } from "@/lib/data";
import { SITE_NAME, SITE_TAGLINE, THEME_KEY } from "@/lib/site";

// Runs before first paint: applies a saved Light/Dark choice so the page never flashes the wrong theme.
const THEME_SCRIPT = `try{var t=localStorage.getItem(${JSON.stringify(THEME_KEY)});if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}`;

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: `${SITE_NAME}: ${SITE_TAGLINE}`, template: `%s | ${SITE_NAME}` },
  description:
    "A win probability, projected score, spread and total picks and player projections for every NBA game, made before tip-off and graded against the final score.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  const meta = getMeta();
  return (
    // suppressHydrationWarning: the inline script may set data-theme on <html> before React hydrates.
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="min-h-full flex flex-col bg-bg text-fg">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-accent-fg"
        >
          Skip to content
        </a>
        <SiteHeader />
        {meta && <StaleBanner updatedAt={meta.updatedAt} />}
        <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 pb-16 pt-6 sm:px-6">
          {children}
        </main>
        <SiteFooter updatedAt={meta?.updatedAt ?? null} />
        <IntroModal />
      </body>
    </html>
  );
}
