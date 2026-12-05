import { StanBrakDanych } from "@/components/Stany";
import { POZIOMY_RYZYKA, TOKEN_RYZYKA, zEtykietamiAgentow } from "@/lib/etykiety";
import type { Assessment } from "@/lib/typy";

/** Poziom ryzyka słowem i pozycją znacznika; kolor jest dodatkiem. */
export function PasekRyzyka({ ryzyko }: { ryzyko: Assessment["risk"] | null }) {
  return (
    <section className="karta stos" aria-labelledby="ryzyko-tytul" data-testid="pasek-ryzyka">
      <h2 id="ryzyko-tytul">Ryzyko</h2>
      {ryzyko === null ? (
        <StanBrakDanych
          tytul="Brak oceny ryzyka"
          powod="Poziom ryzyka pojawi się razem z aktualną oceną łączną."
        />
      ) : (
        <>
          <p className="karta-oceny__zdanie">
            Ryzyko:{" "}
            <span className={`plakietka--${TOKEN_RYZYKA[ryzyko.level]}`}>{ryzyko.level}</span>
          </p>
          <div aria-hidden="true">
            <div className="pasek-ryzyka">
              {POZIOMY_RYZYKA.map((p) => (
                <div
                  key={p}
                  className={`pasek-ryzyka__segment znacznik-ryzyka--${TOKEN_RYZYKA[p].replace("ryzyko-", "")}${p === ryzyko.level ? " pasek-ryzyka__segment--aktywny" : ""}`}
                />
              ))}
            </div>
            <div className="pasek-ryzyka__podpisy">
              {POZIOMY_RYZYKA.map((p) => (
                <span key={p}>{p}</span>
              ))}
            </div>
          </div>
          {ryzyko.reasons.length === 0 ? (
            <p className="drugorzedny">Żadna reguła ryzyka nie została przekroczona.</p>
          ) : (
            <div className="stos-maly">
              <p className="etykieta-karty">Powody</p>
              <ul className="lista">
                {ryzyko.reasons.map((r) => (
                  <li key={r.code}>{zEtykietamiAgentow(r.text)}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  );
}
