import { Moneta } from "@/components/Moneta";
import { Podpowiedz } from "@/components/Podpowiedz";
import { StanBrakDanych } from "@/components/Stany";
import { WERDYKT } from "@/lib/etykiety";
import { czas, type JezykFormatu, procent } from "@/lib/format";
import {
  agentN,
  type NapisyAktywa,
  type NapisyEtykiet,
  rezimN,
  ryzykoN,
  wstaw,
} from "@/lib/napisy";
import { czyAktualna, zwrotProsty } from "@/lib/ocena";
import { szansaDoPokazania } from "@/lib/sygnaly";
import type { Assessment } from "@/lib/typy";
import pl from "@/messages/pl.json";

type NapisyOceny = NapisyAktywa["ocena"];

/** Dlaczego ocena nie wskazuje strony (komunikaty oceny E9: metoda albo „blisko rzutu monetą”). */
function powodBrakuPrzewagi(ocena: Assessment, n: NapisyOceny): string {
  if (
    ocena.messages.some((m) => m.id === "metoda_czestosc") ||
    ocena.source_agent?.startsWith("baseline_")
  ) {
    return n.powodMetoda;
  }
  // decyzja S21 (14.12.2026): strona dopiero od 60% w którąś stronę
  if (ocena.p_up !== null && !szansaDoPokazania(ocena.p_up)) {
    return n.powodPonizej60;
  }
  // inny powód werdyktu z API niż dwa znane (recenzja werdyktu, R15): bez zgadywania
  return n.powodInny;
}

export function KartaOceny({
  ocena,
  teraz,
  liczbaAgentow,
  strefa,
  napisy: n = pl.aktywo.ocena,
  etykiety: e = pl.etykiety,
  jezyk: jf = "pl",
}: {
  ocena: Assessment | null;
  teraz: Date;
  liczbaAgentow: number;
  strefa?: string;
  napisy?: NapisyOceny;
  etykiety?: NapisyEtykiet;
  jezyk?: JezykFormatu;
}) {
  if (ocena === null) {
    return (
      <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
        <h2 id="ocena-tytul">{n.tytul}</h2>
        <StanBrakDanych tytul={n.brakTytul} powod={e.brakAktualnejOceny} />
      </section>
    );
  }
  if (!czyAktualna(ocena.as_of, teraz)) {
    return (
      <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
        <h2 id="ocena-tytul">{n.tytul}</h2>
        <StanBrakDanych
          tytul={n.brakTytul}
          powod={n.starsza}
          ostatnie={ocena.as_of}
          jezyk={jf}
          napisOstatnie={n.ostatnieDane}
        />
      </section>
    );
  }
  const w = liczbaAgentow - ocena.missing_agents.length;
  const k = ocena.direction;
  const q = ocena.quantiles;
  return (
    <section className="karta stos" aria-labelledby="ocena-tytul" data-testid="karta-oceny">
      <h2 id="ocena-tytul">{n.tytul}</h2>
      {ocena.p_up === null || !k ? (
        <StanBrakDanych tytul={n.brakKierunkuTytul} powod={n.brakKierunku} />
      ) : (
        <>
          <div className="karta-oceny__glowne" data-testid="werdykt-kierunku" data-kierunek={k}>
            <Moneta stan={k === "up" ? "wzrost" : k === "down" ? "spadek" : "rzut"} />
            <div>
              <p className="karta-oceny__zdanie">
                {n.kierunek24}{" "}
                <strong className={WERDYKT[k].klasa}>
                  {WERDYKT[k].znak} {e.werdykt[k]}
                </strong>{" "}
                <Podpowiedz tresc={e.opisWerdyktu} nazwa={e.wyjasnienie} />
              </p>
              <p className="drugorzedny">
                {k === "no_edge" ? (
                  powodBrakuPrzewagi(ocena, n)
                ) : !szansaDoPokazania(ocena.p_up) ? (
                  // ADR-0011 pkt 2: bez liczby poniżej 60% (audyt 13.12.2026, ustalenie 5)
                  n.slaba
                ) : (
                  <>
                    {n.szansa24} <span className="liczby">{procent(ocena.p_up, 1, jf)}</span>{" "}
                    <Podpowiedz tresc={n.opisSzansy} nazwa={e.wyjasnienie} />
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
        {n.stanRynku} <strong>{rezimN(e, ocena.regime)}</strong> · {n.ryzyko}{" "}
        <strong>{ryzykoN(e, ocena.risk.level)}</strong>
        {q ? (
          <>
            {" "}
            · {n.zakres}{" "}
            <span className="liczby">
              {wstaw(n.odDo, {
                od: procent(zwrotProsty(q.q05), 1, jf),
                do: procent(zwrotProsty(q.q95), 1, jf),
              })}
            </span>
          </>
        ) : null}
      </p>
      <dl className="fakty">
        {/* ADR-0011 pkt 2 (warunek właściciela „bez wyników typu 50% pewności”): przy braku
            przewagi szansa wzrostu z reguły awaryjnej nie jest pokazywana jako liczba */}
        <div>
          <dt>{n.czasOceny}</dt>
          <dd>{czas(ocena.as_of, strefa, jf)}</dd>
        </div>
        <div>
          <dt>{n.modele}</dt>
          <dd>{wstaw(n.zKolei, { w: String(w), razem: String(liczbaAgentow) })}</dd>
        </div>
      </dl>
      <details className="szczegoly-zaawansowane">
        <summary>{n.szczegoly}</summary>
        <dl className="fakty">
          <div>
            <dt>{n.sposob}</dt>
            <dd>
              {ocena.method in e.metoda
                ? e.metoda[ocena.method as keyof NapisyEtykiet["metoda"]]
                : ocena.method}
              {ocena.source_agent ? ` (${agentN(e, ocena.source_agent)})` : ""}
            </dd>
          </div>
          <div>
            <dt>{n.wersjaFuzji}</dt>
            <dd className="mono">{ocena.fusion_version}</dd>
          </div>
        </dl>
      </details>
      {ocena.missing_agents.map((a) => (
        <p key={a} className="plakietka" data-testid="adnotacja-brak-agenta">
          {wstaw(n.bezAgenta, { agent: agentN(e, a) })}
        </p>
      ))}
    </section>
  );
}
