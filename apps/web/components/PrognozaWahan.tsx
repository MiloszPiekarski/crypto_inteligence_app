import type { VolatilityForecast } from "@/lib/typy";
import { NIE_KIERUNEK, wahaniaSlowami } from "@/lib/wahania";

/**
 * „Dziś spokojniej czy burzliwiej niż wczoraj?” na stronie waluty (S27b, decyzja S47): twierdzenie
 * z preregistrowanego testu (ok. 81% w 2024–2026) albo powód braku prognozy. Liczby wyłącznie
 * z `GET /v1/assets/{id}/volatility`; panel tylko je opisuje.
 */
export function PrognozaWahan({ dane, symbol }: { dane: VolatilityForecast; symbol: string }) {
  const [glowne, ...reszta] = wahaniaSlowami(dane, symbol);
  return (
    <section
      className="kino-panel stos"
      data-kino-panel
      aria-labelledby="wahania-tytul"
      data-testid="prognoza-wahan"
    >
      <h2 id="wahania-tytul" className="kino-h3">
        Dziś spokojniej czy burzliwiej niż wczoraj?
      </h2>
      <p
        className={dane.state === "prognoza" ? "kino-lead" : undefined}
        data-testid="wahania-wniosek"
      >
        {glowne}
      </p>
      {reszta.map((z) => (
        <p key={z} className="kino-drugorzedny">
          {z}
        </p>
      ))}
      <p className="drugorzedny">{NIE_KIERUNEK}</p>
    </section>
  );
}
