import path from "node:path";
import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";
import { DAWNE_ADRESY_KINA, DAWNY_PRZEGLAD } from "./lib/kino/trasy";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  agentRules: false,
  allowedDevOrigins: ["127.0.0.1"],
  poweredByHeader: false,
  // Jedyny obraz panelu to logo (public/logo-maly.png, 108×72 px): bez serwerowego
  // przeskalowywania obrazów nie ma punktu /_next/image ani zapisu pamięci podręcznej
  // (kontener ma system plików tylko do odczytu).
  images: { unoptimized: true },
  // Obraz kontenera: samodzielny serwer (bez node_modules w obrazie); korzeń śledzenia plików
  // to korzeń monorepo, bo @goatcash/contracts leży poza apps/web.
  output: "standalone",
  outputFileTracingRoot: path.join(import.meta.dirname, "../.."),
  transpilePackages: ["@goatcash/contracts"],
  // PWA (E12-7, recenzja: uwaga 2): worker i strona offline bez pamięci pośredników
  // (Cloudflare, przeglądarka), żeby poprawka albo wersja awaryjna `sw.js` docierała od razu.
  // Arkusz trybu jasnego (E12-6, public/style/jasny-<skrót>.css): skrót treści w nazwie, więc
  // plik niezmienny (nowa treść = nowa nazwa z scripts/motyw-jasny.mjs).
  async headers() {
    return [
      ...["/sw.js", "/offline.html"].map((source) => ({
        source,
        headers: [{ key: "Cache-Control", value: "no-cache, no-store, must-revalidate" }],
      })),
      {
        source: "/style/:plik",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
    ];
  },
  // Dawne adresy kina (przed zamianą, ADR-0010): 308 na adresy zakładek, parametry zostają.
  // Tylko adresy stron: obrazy sceny leżą w public/kino i mają zostać pod /kino/*.webp.
  // Wyszukiwanie ze starego Przeglądu rynku pod `/` (`/?szukaj=`) prowadzi do `/rynek`.
  async redirects() {
    return [
      ...DAWNE_ADRESY_KINA.map((r) => ({ ...r, permanent: true })),
      { ...DAWNY_PRZEGLAD, has: [...DAWNY_PRZEGLAD.has], permanent: true },
    ];
  },
};

// EN (E12-5): next-intl bez segmentu [locale] w adresie, język z ciasteczka (i18n/request.ts)
export default createNextIntlPlugin("./i18n/request.ts")(nextConfig);
