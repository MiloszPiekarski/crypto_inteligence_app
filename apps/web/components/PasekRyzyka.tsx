import { StanBrakDanych } from "@/components/Stany";
import { POZIOMY_RYZYKA, TOKEN_RYZYKA, zEtykietamiAgentow } from "@/lib/etykiety";
import { procent } from "@/lib/format";
import type { Assessment, Outlook } from "@/lib/typy";

/** Od tego percentyla wahań tej waluty poziom „niskie” albo „podwyższone” dostaje zastrzeżenie. */
export const PROG_WAHAN_ZASTRZEZENIA = 0.8;

/** Audyt 19.12.2026 (C5, decyzja S46): poziom ryzyka porównuje VaR z jednym progiem dla
 * wszystkich par (90. percentyl z rozgrzewki fuzji), więc BTC rzadko go przekracza. Gdy ten sam
 * ekran pokazuje wahania tej waluty wysoko w jej własnej historii, mówimy to wprost. */
export function zastrzezenieRyzyka(
  ryzyko: Assessment["risk"] | null,
  zmiennosc: Outlook["volatility"] | null | undefined,
): string | null {
  if (!ryzyko || ryzyko.level === "wysokie" || !zmiennosc) return null;
  if (!(zmiennosc.percentile >= PROG_WAHAN_ZASTRZEZENIA)) return null;
  return (
    `Poziom „${ryzyko.level}” liczymy względem jednego progu dla wszystkich 20 par. ` +
    `Na tle własnej historii wahania tej waluty są wysokie: większe niż w ` +
    `${procent(zmiennosc.percentile, 0)} okresów ${zmiennosc.window_days}-dniowych z ostatnich ` +
    `${zmiennosc.days} dni.`
  );
}

/** Poziom ryzyka słowem i pozycją znacznika; kolor jest dodatkiem. */
export function PasekRyzyka({
  ryzyko,
  zmiennosc = null,
}: {
  ryzyko: Assessment["risk"] | null;
  /** wahania tej waluty z `/outlook` tej samej oceny; `null` = brak */
  zmiennosc?: Outlook["volatility"] | null;
}) {
  const zastrzezenie = zastrzezenieRyzyka(ryzyko, zmiennosc);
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
          {zastrzezenie ? (
            <p className="drugorzedny" data-testid="ryzyko-zastrzezenie">
              {zastrzezenie}
            </p>
          ) : null}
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
