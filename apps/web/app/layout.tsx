import type { Metadata, Viewport } from "next";
import { cookies } from "next/headers";
import { getLocale, getMessages, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { BanerPorady } from "@/components/BanerPorady";
import { Scena } from "@/components/kino/Scena";
import { PrzelacznikMotywu } from "@/components/PrzelacznikMotywu";
import { RejestracjaSW } from "@/components/RejestracjaSW";
import { Stopka } from "@/components/Stopka";
import { StrefaCzasu } from "@/components/Strefa";
import { pobierzAktywa } from "@/lib/api";
import { ARKUSZ_JASNY } from "@/lib/arkusz-jasny";
import { BRAND, pageTitle } from "@/lib/brand";
import { robotyIndeksowania } from "@/lib/indeksowanie";
import { jezykZCiasteczka } from "@/lib/jezyk";
import { BARWA_PASKA, CIASTECZKO_MOTYWU, type Motyw, motywZCiasteczka } from "@/lib/motyw";
import type { Napisy } from "@/lib/napisy";
import { poradaZwinieta } from "@/lib/porada-serwer";
import { strefaZadania } from "@/lib/strefa-serwer";
import "./globals.css";
import "./komponenty.css";
import "./scena.css";
import "./kino.css";
import "./atlas.css";
import "./biuro.css";
import "./orbita.css";
import "./pietro.css";
import "./wyniki.css";
import "./studio.css";
// tryb jasny (E12-6): arkusz jasny (app/jasny.css + app/jasny-reczne.css) nie jest importowany
// tutaj, tylko wczytywany jako osobny plik przy `motyw=jasny` (ARKUSZ_JASNY niżej), więc tryb
// ciemny go nie pobiera

// Metadane liczone przy żądaniu (strony i tak są dynamiczne): `robots` zależy od zmiennej
// serwera `GOATCASH_INDEXING` (lib/indeksowanie.ts), więc ten sam obraz działa na stagingu
// i na produkcji.
export async function generateMetadata(): Promise<Metadata> {
  return {
    title: { default: pageTitle(), template: `%s · ${BRAND.name}` },
    description: BRAND.tagline,
    // mały favicon (48 px): pełne logo (177 KB) schodziło na każdej zakładce (Lighthouse, E12-10)
    icons: {
      icon: { url: "/ikona-48.png", sizes: "48x48", type: "image/png" },
      apple: "/apple-touch-icon.png",
    },
    // PWA (E12-7): manifest z app/manifest.ts, tryb pełnoekranowy na iOS
    appleWebApp: { capable: true, title: BRAND.name, statusBarStyle: "black-translucent" },
    // Audyt 19.12.2026 (decyzja S46): app.goatcash.app to środowisko testowe z sygnałami tylko
    // dla właściciela (ADR-0011), więc bez indeksowania; to samo mówi nagłówek `X-Robots-Tag`
    // w Caddy. Bez `Disallow` w robots.txt: robot musi wejść, żeby zobaczyć `noindex` (recenzja
    // S26, D1).
    robots: robotyIndeksowania(process.env.GOATCASH_INDEXING),
  };
}

async function motywZadania(): Promise<Motyw> {
  return motywZCiasteczka((await cookies()).get(CIASTECZKO_MOTYWU)?.value);
}

// barwa paska przeglądarki = tło sceny (token `kino.tlo`, w trybie jasnym `kino-jasny.tlo`)
export async function generateViewport(): Promise<Viewport> {
  return { themeColor: BARWA_PASKA[await motywZadania()] };
}

// Strony zależą od danych z API i od nagłówka CSP z nonce: zawsze renderowane na żądanie.
export const dynamic = "force-dynamic";

// Frontend kinowy „Grań” (ADR-0010, docs/frontend-kinowy/wizja.md): scena wspólna dla
// wszystkich zakładek, więc płótno cząstek, tła i nawigacja trwają przy przejściu między
// stronami; strony zgłaszają scenie, czym są (MiejsceSceny). Baner porady jest jeden, nad
// <main>, z krzyżykiem (ciasteczko sesyjne `porada`; tekst zostaje w stopce); nagłówek
// z nawigacją, wyszukiwarką i czasem danych daje scena. Czasy są w strefie przeglądarki
// (ciasteczko `strefa`, decyzja właściciela 08.12.2026; bez ciasteczka UTC).
export default async function RootLayout({ children }: { children: ReactNode }) {
  const [strefa, aktywa, zwinieta, locale, rama, slownik, motyw] = await Promise.all([
    strefaZadania(),
    pobierzAktywa(),
    poradaZwinieta(),
    getLocale(),
    getTranslations("rama"),
    getMessages(),
    motywZadania(),
  ]);
  const jezyk = jezykZCiasteczka(locale);
  // napisy ramy dla komponentów klienckich (bez next-intl w przeglądarce, lib/napisy.ts):
  // tylko przestrzenie typu `Napisy`, bez reszty słownika w danych każdej strony (E12, EN część 4)
  const { rama: r, animacje, jezyk: j, porada, stany } = slownik as unknown as Napisy;
  const napisy: Napisy = { rama: r, animacje, jezyk: j, porada, stany };
  // podpowiedzi wyszukiwarki: tylko id, symbol i nazwa (bez reszty odpowiedzi API w HTML)
  const doSzukania = aktywa.ok
    ? aktywa.data.items.map(({ id, symbol, name }) => ({ id, symbol, name }))
    : [];
  return (
    // tryb kolorów z ciasteczka na <html> już w HTML z serwera: bez mignięcia i bez skryptu;
    // ciemny bez atrybutu (domyślny wygląd bez zmian)
    <html lang={jezyk} data-motyw={motyw === "jasny" ? "jasny" : undefined}>
      <body>
        {/* Arkusz trybu jasnego tylko przy `motyw=jasny` (E12-6): plik z tego samego źródła
            (CSP `style-src 'self'`), nazwa ze skrótem treści (niezmienny, next.config.ts).
            `precedence` przenosi go do <head> po arkuszach sceny (ta sama kaskada co przy
            imporcie) i wstrzymuje pokazanie strony do wczytania: bez mignięcia ciemnego. */}
        {motyw === "jasny" ? (
          <link rel="stylesheet" href={ARKUSZ_JASNY} precedence="motyw-jasny" />
        ) : null}
        <a href="#tresc" className="pomin">
          {rama("pomin")}
        </a>
        <BanerPorady
          zwiniety={zwinieta}
          napisy={{ ...napisy.porada, metody: napisy.rama.metody }}
        />
        <main id="tresc" className="ramka widok">
          <StrefaCzasu strefa={strefa} jezyk={jezyk}>
            <Scena
              stopka={<Stopka />}
              motyw={<PrzelacznikMotywu motyw={motyw} />}
              aktywa={doSzukania}
              napisy={napisy}
              jezyk={jezyk}
            >
              {children}
            </Scena>
          </StrefaCzasu>
        </main>
        <RejestracjaSW />
      </body>
    </html>
  );
}
