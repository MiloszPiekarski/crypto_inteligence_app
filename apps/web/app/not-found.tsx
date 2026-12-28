import type { Metadata } from "next";
import Link from "next/link";
import { Bryla } from "@/components/kino/Bryla";
import { pageTitle } from "@/lib/brand";

export const TYTUL_404 = "Nie ma takiej strony";
// strona 404 jest w segmencie głównym, więc szablon tytułu z layout.tsx jej nie dotyczy
export const metadata: Metadata = { title: { absolute: pageTitle(TYTUL_404) } };

// 404 w scenie (np. aktywo, którego API nie zna, albo adres spoza tras)
export default function BrakStrony() {
  return (
    <div className="kino-tresc" data-widok="brak">
      <header className="kino-tytul">
        <Bryla typ="brak" />
        <p className="kino-kicker">Błąd 404</p>
        <h1 className="kino-h1">{TYTUL_404}</h1>
        <p className="kino-lead">
          Pod tym adresem nic nie ma. Lista wszystkich par jest w przeglądzie rynku.
        </p>
        <p className="kino-dalej">
          <Link className="przycisk przycisk--glowny" href="/rynek">
            Przegląd rynku
          </Link>
        </p>
      </header>
    </div>
  );
}
