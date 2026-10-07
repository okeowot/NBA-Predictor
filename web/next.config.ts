import fs from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

// Team logos are optional. If logo files named by team code exist in public/logos (BOS.png or BOS.svg, ...), the site
// uses them automatically at build time; otherwise it shows its own colored badges.
const dir = path.join(process.cwd(), "public", "logos");
const ext = ["png", "svg", "webp"].find((e) => fs.existsSync(path.join(dir, `BOS.${e}`)));

const nextConfig: NextConfig = {
  images: {
    // Next.js 16 only serves image qualities that are listed here. 100 keeps the small logos crisp.
    qualities: [75, 90, 100],
  },
  env: {
    NEXT_PUBLIC_LOGO_BASE: ext ? "/logos" : "",
    NEXT_PUBLIC_LOGO_EXT: ext ?? "",
  },
};

export default nextConfig;
