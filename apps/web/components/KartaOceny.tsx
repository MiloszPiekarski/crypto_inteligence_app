import { Moneta } from "@/components/Moneta";
import { Podpowiedz } from "@/components/Podpowiedz";
import { StanBrakDanych } from "@/components/Stany";
import { agent, METODA_OCENY, rezim } from "@/lib/etykiety";
import { czas, szansa } from "@/lib/format";
import { BRAK_AKTUALNEJ_OCENY, czyAktualna } from "@/lib/ocena";
import type { Assessment } from "@/lib/typy";

const OPIS_SZANSY =
  "Szacowane prawdopodobieństwo, że cena za 24 h będzie wyższa niż w chwili oceny. 50% to brak przewagi żadnego kierunku; ocena opisuje model, nie pewność.";

export function KartaOceny({
  ocena,
  teraz,
  liczbaAgentow,
  strefa,
}: {
  ocena: Assessment | null;
  teraz: Date;
  liczbaAgentow: number;
  strefa?: string;
}) {
  if (ocena === null) {
    return (
      <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
        <h2 id="ocena-tytul">Ocena łączna</h2>
        <StanBrakDanych tytul="Brak aktualnej oceny" powod={BRAK_AKTUALNEJ_OCENY} />
      </section>
    );
  }
  if (!czyAktualna(ocena.as_of, teraz)) {
    return (
      <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
        <h2 id="ocena-tytul">Ocena łączna</h2>
        <StanBrakDanych
          tytul="Brak aktualnej oceny"
          powod="Ostatnia ocena jest starsza niż 2 h, więc nie pokazujemy jej jako aktualnej."
          ostatnie={ocena.as_of}
        />
      </section>
    );
  }
  const blisko = ocena.messages.some((m) => m.id === "blisko_rzutu_moneta");
  const w = liczbaAgentow - ocena.missing_agents.length;
  return (
    <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
      <h2 id="ocena-tytul">Ocena łączna</h2>
      {ocena.p_up === null ? (
        <StanBrakDanych
          tytul="Brak oceny kierunku"
          powod="Żaden agent nie podał szansy wzrostu dla tego aktywa."
        />
      ) : (
        <>
          <div className="karta-oceny__glowne">
            {/* dokładnie 50%: brak przewagi kierunku, moneta jak przy „blisko rzutu monetą”
                (drugi audyt E12b, U17: było „spadek”) */}
            <Moneta
              stan={blisko || ocena.p_up === 0.5 ? "rzut" : ocena.p_up > 0.5 ? "wzrost" : "spadek"}
            />
            <div>
              <p className="karta-oceny__zdanie">
                Szansa wzrostu w 24 h: <span className="liczby">{szansa(ocena.p_up)}</span>{" "}
                <Podpowiedz tresc={OPIS_SZANSY} />
              </p>
              {blisko ? <p className="drugorzedny">blisko rzutu monetą</p> : null}
            </div>
          </div>
          <div>
            <div className="pasek-szansy" aria-hidden="true">
              <div
                className="pasek-szansy__wypelnienie"
                style={{ width: `${ocena.p_up * 100}%` }}
              />
              <div className="pasek-szansy__polowa" />
            </div>
            <div className="pasek-szansy__skala" aria-hidden="true">
              <span>0%</span>
              <span>50%</span>
              <span>100%</span>
            </div>
          </div>
        </>
      )}
      <dl className="fakty">
        <div>
          <dt>Reżim</dt>
          <dd>{rezim(ocena.regime)}</dd>
        </div>
        <div>
          <dt>Czas oceny</dt>
          <dd>{czas(ocena.as_of, strefa)}</dd>
        </div>
        <div>
          <dt>Agenci w ocenie</dt>
          <dd>
            {w} z {liczbaAgentow}
          </dd>
        </div>
        <div>
          <dt>Sposób liczenia</dt>
          <dd>
            {METODA_OCENY[ocena.method] ?? ocena.method}
            {ocena.source_agent ? ` (${agent(ocena.source_agent)})` : ""}
          </dd>
        </div>
      </dl>
      {ocena.missing_agents.map((a) => (
        <p key={a} className="plakietka" data-testid="adnotacja-brak-agenta">
          Ocena bez agenta: {agent(a)} (brak dowodu)
        </p>
      ))}
    </section>
  );
}
