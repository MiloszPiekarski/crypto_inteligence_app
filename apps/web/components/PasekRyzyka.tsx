import { StanBrakDanych } from "@/components/Stany";
import { POZIOMY_RYZYKA, TOKEN_RYZYKA, zEtykietamiAgentow } from "@/lib/etykiety";
import { type JezykFormatu, procent } from "@/lib/format";
import { type NapisyAktywa, type NapisyEtykiet, ryzykoN, wstaw } from "@/lib/napisy";
import type { Assessment, Outlook } from "@/lib/typy";
import pl from "@/messages/pl.json";

type NapisyRyzyka = NapisyAktywa["ryzyko"];

/** Od tego percentyla wahań tej waluty poziom „niskie” albo „podwyższone” dostaje zastrzeżenie. */
export const PROG_WAHAN_ZASTRZEZENIA = 0.8;

/** Audyt 19.12.2026 (C5, decyzja S46): poziom ryzyka porównuje VaR z jednym progiem dla
 * wszystkich par (90. percentyl z rozgrzewki fuzji), więc BTC rzadko go przekracza. Gdy ten sam
 * ekran pokazuje wahania tej waluty wysoko w jej własnej historii, mówimy to wprost. */
export function zastrzezenieRyzyka(
  ryzyko: Assessment["risk"] | null,
  zmiennosc: Outlook["volatility"] | null | undefined,
  n: NapisyRyzyka = pl.aktywo.ryzyko,
  e: NapisyEtykiet = pl.etykiety,
  jf: JezykFormatu = "pl",
): string | null {
  if (!ryzyko || ryzyko.level === "wysokie" || !zmiennosc) return null;
  if (!(zmiennosc.percentile >= PROG_WAHAN_ZASTRZEZENIA)) return null;
  return wstaw(n.zastrzezenie, {
    poziom: ryzykoN(e, ryzyko.level),
    procent: procent(zmiennosc.percentile, 0, jf),
    okno: String(zmiennosc.window_days),
    dni: String(zmiennosc.days),
  });
}

/** Poziom ryzyka słowem i pozycją znacznika; kolor jest dodatkiem. */
export function PasekRyzyka({
  ryzyko,
  zmiennosc = null,
  napisy: n = pl.aktywo.ryzyko,
  etykiety: e = pl.etykiety,
  jezyk: jf = "pl",
}: {
  ryzyko: Assessment["risk"] | null;
  /** wahania tej waluty z `/outlook` tej samej oceny; `null` = brak */
  zmiennosc?: Outlook["volatility"] | null;
  napisy?: NapisyRyzyka;
  etykiety?: NapisyEtykiet;
  jezyk?: JezykFormatu;
}) {
  const zastrzezenie = zastrzezenieRyzyka(ryzyko, zmiennosc, n, e, jf);
  return (
    <section className="karta stos" aria-labelledby="ryzyko-tytul" data-testid="pasek-ryzyka">
      <h2 id="ryzyko-tytul">{n.tytul}</h2>
      {ryzyko === null ? (
        <StanBrakDanych tytul={n.brakTytul} powod={n.brak} />
      ) : (
        <>
          <p className="karta-oceny__zdanie">
            {n.ryzyko}{" "}
            <span className={`plakietka--${TOKEN_RYZYKA[ryzyko.level]}`}>
              {ryzykoN(e, ryzyko.level)}
            </span>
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
                <span key={p}>{ryzykoN(e, p)}</span>
              ))}
            </div>
          </div>
          {zastrzezenie ? (
            <p className="drugorzedny" data-testid="ryzyko-zastrzezenie">
              {zastrzezenie}
            </p>
          ) : null}
          {ryzyko.reasons.length === 0 ? (
            <p className="drugorzedny">{n.zadna}</p>
          ) : (
            <div className="stos-maly">
              <p className="etykieta-karty">{n.powody}</p>
              <ul className="lista">
                {ryzyko.reasons.map((r) => (
                  <li key={r.code} data-z-api="">
                    {zEtykietamiAgentow(r.text)}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </section>
  );
}
