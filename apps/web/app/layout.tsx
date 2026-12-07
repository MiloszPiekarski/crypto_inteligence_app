import type { Metadata } from "next";
import type { ReactNode } from "react";
import { BanerPorady } from "@/components/BanerPorady";
import { Scena } from "@/components/kino/Scena";
import { Stopka } from "@/components/Stopka";
import { BRAND, pageTitle } from "@/lib/brand";
import "./globals.css";
import "./komponenty.css";
import "./scena.css";
import "./kino.css";

export const metadata: Metadata = {
  title: { default: pageTitle(), template: `%s · ${BRAND.name}` },
  description: BRAND.tagline,
  icons: { icon: "/logo.png" },
};

// Strony zależą od danych z API i od nagłówka CSP z nonce: zawsze renderowane na żądanie.
export const dynamic = "force-dynamic";

// Frontend kinowy „Grań” (ADR-0010, docs/frontend-kinowy/wizja.md): scena wspólna dla
// wszystkich zakładek, więc płótno cząstek, tła i nawigacja trwają przy przejściu między
// stronami; strony zgłaszają scenie, czym są (MiejsceSceny). Baner porady jest jeden, nad
// <main>; nagłówek z nawigacją, wyszukiwarką i czasem danych daje scena.
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pl">
      <body>
        <a href="#tresc" className="pomin">
          Przejdź do treści
        </a>
        <BanerPorady />
        <main id="tresc" className="ramka widok">
          <Scena stopka={<Stopka />}>{children}</Scena>
        </main>
      </body>
    </html>
  );
}
