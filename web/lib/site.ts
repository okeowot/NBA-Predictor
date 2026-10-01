// Change the name here and it updates everywhere.
export const SITE_NAME = "Ball Knowledge";
export const SITE_TAGLINE = "NBA predictions, graded in public";
export const THEME_KEY = "ballknowledge-theme"; // localStorage key for the light/dark choice
// Logos are optional and are never bundled with this code. To show official logos, put files named by team code
// (BOS.png, NYK.png ...) in web/public/logos and set NEXT_PUBLIC_LOGO_BASE. Until then every team shows a colored badge.
export const LOGO_BASE: string | null = process.env.NEXT_PUBLIC_LOGO_BASE || null;
export const LOGO_EXT: string = process.env.NEXT_PUBLIC_LOGO_EXT || "png";
export const REPO_URL = "https://github.com/okeowot/NBA-Predictor";
