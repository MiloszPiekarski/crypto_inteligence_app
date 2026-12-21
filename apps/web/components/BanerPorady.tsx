"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { CIASTECZKO_PORADY, PORADA_ZWINIETA, TEKST_PORADY } from "@/lib/porada";

export { TEKST_PORADY };

/**
 * Informacja o braku porady inwestycyjnej nad treścią każdego widoku (F-37). Da się ją
 * zamknąć krzyżykiem (prośba właściciela 11.12.2026): zamknięcie zapisuje ciasteczko sesyjne,
 * więc serwer w tej sesji już jej nie rysuje (bez mignięcia), a w nowej sesji baner wraca.
 * Ten sam tekst jest zawsze w stopce każdego widoku (`Stopka`), więc informacja zostaje na
 * 100% widoków także po zamknięciu.
 */
export function BanerPorady({ zwiniety = false }: { zwiniety?: boolean }) {
  const t = useTranslations("porada");
  const r = useTranslations("rama");
  const [ukryty, ukryj] = useState(zwiniety);
  if (ukryty) return null;
  const zamknij = () => {
    const bezpieczne = window.location.protocol === "https:" ? "; Secure" : "";
    // biome-ignore lint/suspicious/noDocumentCookie: ciasteczko sesyjne bez daty ważności (Cookie Store API nie ma w Safari)
    document.cookie = `${CIASTECZKO_PORADY}=${PORADA_ZWINIETA}; Path=/; SameSite=Lax${bezpieczne}`;
    ukryj(true);
  };
  return (
    // region z nazwą: baner jest punktem orientacyjnym strony (axe `region`, audyt E12b, nr 21)
    <section className="baner-porady" aria-label={t("obszar")}>
      <div role="note" data-testid="baner-porady">
        <div className="ramka baner-porady__tresc">
          <span className="baner-porady__ikona" aria-hidden="true">
            ⓘ
          </span>
          <p>
            {t("tekst")} <Link href="/metody">{r("metody")}</Link>
          </p>
          <button
            type="button"
            className="baner-porady__zamknij"
            onClick={zamknij}
            aria-label={t("zamknij")}
            title={t("zamknijPodpowiedz")}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
      </div>
    </section>
  );
}
