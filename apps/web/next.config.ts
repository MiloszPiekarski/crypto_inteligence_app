import path from "node:path";
import type { NextConfig } from "next";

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
};

export default nextConfig;
