import type { Metadata } from "next";
import Link from "next/link";
import { Bryla } from "@/components/kino/Bryla";
import { pageTitle } from "@/lib/brand";
import { slownik } from "@/lib/slownik";
import pl from "@/messages/pl.json";

/** Tytuł 404 po polsku (metadane statyczne i tytuł strony aktywa bez odpowiedzi API). */
export const TYTUL_404 = pl.brak.tytul;
// strona 404 jest w segmencie głównym, więc szablon tytułu z layout.tsx jej nie dotyczy;
// `not-found` nie ma `generateMetadata`, więc tytuł karty zostaje polski (docs/gates/G12.md)
export const metadata: Metadata = { title: { absolute: pageTitle(TYTUL_404) } };

// 404 w scenie (np. aktywo, którego API nie zna, albo adres spoza tras)
export default async function BrakStrony() {
  const t = (await slownik()).s.brak;
  return (
    <div className="kino-tresc" data-widok="brak">
      <header className="kino-tytul">
        <Bryla typ="brak" />
        <p className="kino-kicker">{t.kicker}</p>
        <h1 className="kino-h1">{t.tytul}</h1>
        <p className="kino-lead">{t.lead}</p>
        <p className="kino-dalej">
          <Link className="przycisk przycisk--glowny" href="/rynek">
            {t.przycisk}
          </Link>
        </p>
      </header>
    </div>
  );
}
