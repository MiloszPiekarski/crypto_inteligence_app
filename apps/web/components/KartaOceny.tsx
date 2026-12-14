import { Moneta } from "@/components/Moneta";
import { Podpowiedz } from "@/components/Podpowiedz";
import { StanBrakDanych } from "@/components/Stany";
import { agent, METODA_OCENY, OPIS_WERDYKTU, rezim, WERDYKT } from "@/lib/etykiety";
import { czas, procent } from "@/lib/format";
import { BRAK_AKTUALNEJ_OCENY, czyAktualna, zwrotProsty } from "@/lib/ocena";
import { szansaDoPokazania } from "@/lib/sygnaly";
import type { Assessment } from "@/lib/typy";

const OPIS_SZANSY =
  "Szacowane prawdopodobieństwo, że cena za 24 h będzie wyższa niż w chwili oceny. Ocena opisuje model, nie pewność.";

/** Dlaczego ocena nie wskazuje strony (komunikaty oceny E9: metoda albo „blisko rzutu monetą”). */
function powodBrakuPrzewagi(ocena: Assessment): string {
  if (
    ocena.messages.some((m) => m.id === "metoda_czestosc") ||
    ocena.source_agent?.startsWith("baseline_")
  ) {
    return "Sprawdzone na historii: żaden model nie przewiduje kierunku na 24 h lepiej niż częstość wzrostów, więc ocena nie wskazuje strony.";
  }
  // decyzja S21 (14.12.2026): strona dopiero od 60% w którąś stronę
  if (ocena.p_up !== null && !szansaDoPokazania(ocena.p_up)) {
    return "Szansa wzrostu i spadku jest poniżej 60%, więc przewaga żadnej strony jest zbyt mała, żeby ją wskazać.";
  }
  // inny powód werdyktu z API niż dwa znane (recenzja werdyktu, R15): bez zgadywania
  return "Ocena nie ma przewagi kierunku sprawdzonej na historii, więc nie wskazuje strony.";
}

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
        <h2 id="ocena-tytul">Kierunek ceny</h2>
        <StanBrakDanych tytul="Brak aktualnej oceny" powod={BRAK_AKTUALNEJ_OCENY} />
      </section>
    );
  }
  if (!czyAktualna(ocena.as_of, teraz)) {
    return (
      <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
        <h2 id="ocena-tytul">Kierunek ceny</h2>
        <StanBrakDanych
          tytul="Brak aktualnej oceny"
          powod="Ostatnia ocena jest starsza niż 2 h, więc nie pokazujemy jej jako aktualnej."
          ostatnie={ocena.as_of}
        />
      </section>
    );
  }
  const w = liczbaAgentow - ocena.missing_agents.length;
  const k = ocena.direction;
  const q = ocena.quantiles;
  return (
    <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
      <h2 id="ocena-tytul">Kierunek ceny</h2>
      {ocena.p_up === null || !k ? (
        <StanBrakDanych
          tytul="Brak oceny kierunku"
          powod="Żaden agent nie podał szansy wzrostu dla tego aktywa."
        />
      ) : (
        <>
          <div className="karta-oceny__glowne" data-testid="werdykt-kierunku" data-kierunek={k}>
            <Moneta stan={k === "up" ? "wzrost" : k === "down" ? "spadek" : "rzut"} />
            <div>
              <p className="karta-oceny__zdanie">
                Kierunek na 24 h:{" "}
                <strong className={WERDYKT[k].klasa}>
                  {WERDYKT[k].znak} {WERDYKT[k].tekst}
                </strong>{" "}
                <Podpowiedz tresc={OPIS_WERDYKTU} />
              </p>
              <p className="drugorzedny">
                {k === "no_edge" ? (
                  powodBrakuPrzewagi(ocena)
                ) : !szansaDoPokazania(ocena.p_up) ? (
                  // ADR-0011 pkt 2: bez liczby poniżej 60% (audyt 13.12.2026, ustalenie 5)
                  "Przewaga jest słaba: szansa w stronę kierunku poniżej 60%, więc nie podajemy liczby."
                ) : (
                  <>
                    Szansa wzrostu w 24 h: <span className="liczby">{procent(ocena.p_up, 1)}</span>{" "}
                    <Podpowiedz tresc={OPIS_SZANSY} />
                  </>
                )}
              </p>
            </div>
          </div>
          {k !== "no_edge" && szansaDoPokazania(ocena.p_up) ? (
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
          ) : null}
        </>
      )}
      <p data-testid="ocena-konkret">
        Stan rynku: <strong>{rezim(ocena.regime)}</strong> · ryzyko:{" "}
        <strong>{ocena.risk.level}</strong>
        {q ? (
          <>
            {" "}
            · zmiana ceny w 24 h w 9 na 10 przypadków:{" "}
            <span className="liczby">
              od {procent(zwrotProsty(q.q05), 1)} do {procent(zwrotProsty(q.q95), 1)}
            </span>
          </>
        ) : null}
      </p>
      <dl className="fakty">
        {/* ADR-0011 pkt 2 (warunek właściciela „bez wyników typu 50% pewności”): przy braku
            przewagi szansa wzrostu z reguły awaryjnej nie jest pokazywana jako liczba */}
        <div>
          <dt>Czas oceny</dt>
          <dd>{czas(ocena.as_of, strefa)}</dd>
        </div>
        <div>
          <dt>Modele w ocenie</dt>
          <dd>
            {w} z {liczbaAgentow}
          </dd>
        </div>
      </dl>
      <details className="szczegoly-zaawansowane">
        <summary>Szczegóły dla zaawansowanych</summary>
        <dl className="fakty">
          <div>
            <dt>Sposób liczenia</dt>
            <dd>
              {METODA_OCENY[ocena.method] ?? ocena.method}
              {ocena.source_agent ? ` (${agent(ocena.source_agent)})` : ""}
            </dd>
          </div>
          <div>
            <dt>Wersja fuzji</dt>
            <dd className="mono">{ocena.fusion_version}</dd>
          </div>
        </dl>
      </details>
      {ocena.missing_agents.map((a) => (
        <p key={a} className="plakietka" data-testid="adnotacja-brak-agenta">
          Ocena bez agenta: {agent(a)} (brak dowodu)
        </p>
      ))}
    </section>
  );
}
