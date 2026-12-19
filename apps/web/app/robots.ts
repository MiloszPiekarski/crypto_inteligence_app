import type { MetadataRoute } from "next";

/** Audyt 19.12.2026 (decyzja S46): środowisko testowe bez indeksowania (ADR-0011: sygnały
 * „wyłącznie na użytek właściciela”). Zmiana przy publicznej wersji produktu. */
export default function robots(): MetadataRoute.Robots {
  return { rules: [{ userAgent: "*", disallow: "/" }] };
}
