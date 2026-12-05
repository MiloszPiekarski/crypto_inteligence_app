import Link from "next/link";

export const TEKST_PORADY =
  "To nie jest porada inwestycyjna. GoatCash pokazuje wyniki analizy w formie informacyjnej; decyzje inwestycyjne należą do Ciebie.";

/** Stała informacja na każdym widoku (F-37): w układzie strony, bez możliwości zamknięcia. */
export function BanerPorady() {
  return (
    // region z nazwą: baner jest punktem orientacyjnym strony (axe `region`, audyt E12b, nr 21)
    <section className="baner-porady" aria-label="Informacja o braku porady inwestycyjnej">
      <div role="note" data-testid="baner-porady">
        <div className="ramka baner-porady__tresc">
          <span className="baner-porady__ikona" aria-hidden="true">
            ⓘ
          </span>
          <p>
            {TEKST_PORADY} <Link href="/metody">Jak liczymy oceny</Link>
          </p>
        </div>
      </div>
    </section>
  );
}
