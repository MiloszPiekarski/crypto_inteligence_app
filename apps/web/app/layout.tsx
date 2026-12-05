import type { Metadata } from "next";
import type { ReactNode } from "react";
import { BanerPorady } from "@/components/BanerPorady";
import { Naglowek } from "@/components/Naglowek";
import { Stopka } from "@/components/Stopka";
import { BRAND, pageTitle } from "@/lib/brand";
import "./globals.css";
import "./komponenty.css";
import "./scena.css";

export const metadata: Metadata = {
  title: { default: pageTitle(), template: `%s · ${BRAND.name}` },
  description: BRAND.tagline,
  icons: { icon: "/logo.png" },
};

// Strony zależą od danych z API i od nagłówka CSP z nonce: zawsze renderowane na żądanie.
export const dynamic = "force-dynamic";

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pl">
      <body>
        <a href="#tresc" className="pomin">
          Przejdź do treści
        </a>
        <Naglowek />
        <BanerPorady />
        <main id="tresc" className="ramka widok">
          {children}
        </main>
        <Stopka />
      </body>
    </html>
  );
}
