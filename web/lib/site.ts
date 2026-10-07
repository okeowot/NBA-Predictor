// Change the name here and it updates everywhere.
export const SITE_NAME = "Ball Knowledge";
export const SITE_TAGLINE = "NBA predictions, graded in public";
export const THEME_KEY = "ballknowledge-theme"; // localStorage key for the light/dark choice
// Team logos are the files in web/public/logos, named by team code (BOS.png, NY.png, UTAH.png ...), supplied by the project owner.
// next.config.ts detects them at build time and sets LOGO_BASE; if they are removed, every team falls back to a colored badge.
export const LOGO_BASE: string | null = process.env.NEXT_PUBLIC_LOGO_BASE || null;
export const LOGO_EXT: string = process.env.NEXT_PUBLIC_LOGO_EXT || "png";
export const REPO_URL = "https://github.com/okeowot/NBA-Predictor";
