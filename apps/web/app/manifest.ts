import type { MetadataRoute } from "next";
import { BRAND } from "@/lib/brand";

// E12-7 (PWA, bramka G12): manifest aplikacji pod /manifest.webmanifest. Barwy z tokenów sceny
// (`design/kino-tokens.json`, `kino.tlo`), bez nowych kolorów (docs/frontend-kinowy/spojnosc.md,
// zasada 4). Ikony powstały z `public/logo.png` na tle sceny (raport G12).
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: BRAND.name,
    short_name: BRAND.name,
    description: BRAND.tagline,
    lang: "pl",
    dir: "ltr",
    start_url: "/",
    scope: "/",
    id: "/",
    display: "standalone",
    background_color: "#04060B",
    theme_color: "#04060B",
    icons: [
      { src: "/ikona-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/ikona-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      {
        src: "/ikona-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
