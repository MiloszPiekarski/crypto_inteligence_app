import { StanBrakDanych } from "@/components/Stany";
import { AGENCI, agent as etykietaAgenta, rezim } from "@/lib/etykiety";
import { opisaneFakty } from "@/lib/fakty";
import { czas, liczba, procent, szansa } from "@/lib/format";
import { zwrotProsty } from "@/lib/ocena";
import type { Agent, AgentMetrics, Evidence, MetricsBlock } from "@/lib/typy";

/** Blok metryk do plakietki „eksperymentalny”: test historyczny (walk-forward, duża próba),
 * a gdy go nie ma albo ma za mało prognoz, rozliczenia na żywo z Ledgera. */
export function blokTrafnosci(
  m: AgentMetrics | null,
): { blok: MetricsBlock; zrodlo: string } | null {
  return blokiTrafnosci(m)[0] ?? null;
}

type ZrodloTrafnosci = { blok: MetricsBlock; zrodlo: string; nazwa: string };

/** Oba źródła trafności, każde z własną etykietą (decyzja D17, drugi audyt E12b, U4): test
 * historyczny i prognozy rozliczone na żywo w Ledgerze mogą się różnić (np. Brier na żywo
 * gorszy od punktu odniesienia przy remisie w teście historycznym), więc panel nie wybiera
 * jednego po cichu. Tylko bloki z wystarczającą liczbą prognoz. */
export function blokiTrafnosci(m: AgentMetrics | null): ZrodloTrafnosci[] {
  if (!m) return [];
  const out: ZrodloTrafnosci[] = [];
  if (m.walk_forward?.enough) {
    out.push({ blok: m.walk_forward, zrodlo: "test historyczny", nazwa: "Trafność w historii" });
  }
  if (m.live.enough) {
    out.push({ blok: m.live, zrodlo: "prognozy rozliczone na żywo", nazwa: "Trafność na żywo" });
  }
  return out;
}

/** Brier względem punktu odniesienia (częstość z historii), różnica względna: „Brier niższy
 * o 2,1%” (niżej = lepiej). Tabela Metod podaje różnicę bezwzględną tymi samymi słowami.
 * Punkt odniesienia 0 albo wartość nieskończona: bez porównania zamiast błędu strony
 * (drugi audyt E12b, U8). */
export function porownanieBriera(brier: number, odniesienie: number): string {
  if (!Number.isFinite(brier) || !Number.isFinite(odniesienie) || !(odniesienie > 0)) {
    return "porównanie niedostępne";
  }
  const roznica = (odniesienie - brier) / odniesienie;
  const tekst = procent(Math.abs(roznica), 1);
  if (tekst === "0,0%") return "tak samo jak punkt odniesienia";
  return roznica > 0 ? `Brier niższy o ${tekst}` : `Brier wyższy o ${tekst}`;
}

function JednaTrafnosc({ t }: { t: ZrodloTrafnosci }) {
  const { blok, zrodlo, nazwa } = t;
  const opis = `${nazwa} (${zrodlo}, n = ${liczba(blok.n, 0, true)})`;
  if (blok.brier !== null && blok.brier_baseline_freq !== null) {
    return (
      <p className="drugorzedny">
        {opis}: Brier <span className="liczby">{liczba(blok.brier, 3)}</span> (punkt odniesienia{" "}
        <span className="liczby">{liczba(blok.brier_baseline_freq, 3)}</span>,{" "}
        {porownanieBriera(blok.brier, blok.brier_baseline_freq)}; niżej = lepiej).
      </p>
    );
  }
  if (blok.coverage_90 !== null) {
    return (
      <p className="drugorzedny">
        {opis}: w przedziale 90% mieściło się{" "}
        <span className="liczby">{procent(blok.coverage_90, 1)}</span> wyników.
      </p>
    );
  }
  return <p className="drugorzedny">{opis}: brak miary dla tego agenta.</p>;
}

function Trafnosc({ metryki }: { metryki: AgentMetrics | null }) {
  const bloki = blokiTrafnosci(metryki);
  if (bloki.length === 0) {
    const n = metryki?.live.n ?? 0;
    const min = metryki?.min_settled ?? 30;
    return (
      <p className="drugorzedny">
        Trafność w historii: za mało rozliczonych prognoz ({n}/{min}).
      </p>
    );
  }
  return (
    <div className="stos-maly" data-testid="trafnosc">
      {bloki.map((t) => (
        <JednaTrafnosc key={t.zrodlo} t={t} />
      ))}
    </div>
  );
}

function Wniosek({ d }: { d: Evidence }) {
  return (
    <div className="stos-maly">
      {d.p_up !== null ? (
        <p>
          Szansa wzrostu w 24 h według tego agenta:{" "}
          <strong className="liczby">{szansa(d.p_up)}</strong>.
        </p>
      ) : null}
      {d.quantiles ? (
        <p>
          Zwrot w 24 h między{" "}
          <span className="liczby">{procent(zwrotProsty(d.quantiles.q05), 1)}</span> a{" "}
          <span className="liczby">{procent(zwrotProsty(d.quantiles.q95), 1)}</span> z
          prawdopodobieństwem ok. 90% (model).
        </p>
      ) : null}
      {d.regime_view ? <p>Rozpoznany reżim: {rezim(d.regime_view)}.</p> : null}
      {d.p_up === null && !d.quantiles && !d.regime_view ? (
        <p className="drugorzedny">Agent nie podał oceny w tej godzinie.</p>
      ) : null}
    </div>
  );
}

export function KartaAgenta({
  nazwa,
  opis,
  dowod,
  metryki,
  strefa,
}: {
  nazwa: string;
  opis: Agent | null;
  dowod: Evidence | null;
  metryki: AgentMetrics | null;
  strefa?: string;
}) {
  const eksperymentalny =
    opis?.status === "experimental" || blokTrafnosci(metryki)?.blok.experimental === true;
  const fakty = dowod ? opisaneFakty(dowod.facts, strefa) : null;
  return (
    <article
      className="karta karta-agenta stos"
      data-testid={`agent-${nazwa}`}
      id={`agent-${nazwa}`}
    >
      <div className="stos-maly">
        <h3>
          {etykietaAgenta(nazwa)}{" "}
          {eksperymentalny ? <span className="plakietka">eksperymentalny</span> : null}
        </h3>
        <p className="drugorzedny">Metoda: {AGENCI[nazwa]?.krotko ?? "opis w zakładce Metody"}.</p>
      </div>
      {dowod === null ? (
        <StanBrakDanych
          tytul="Brak dowodu"
          powod="Ten agent nie wydał jeszcze dowodu dla tego aktywa."
        />
      ) : dowod.status !== "active" ? (
        <StanBrakDanych
          tytul="Brak aktualnego dowodu"
          powod={`Ostatni dowód: ${czas(dowod.as_of, strefa)}, ${dowod.status === "expired" ? "wygasł" : dowod.status === "invalidated" ? "unieważniony" : "rozliczony"}.`}
        />
      ) : (
        <>
          <Wniosek d={dowod} />
          <Trafnosc metryki={metryki} />
          <details>
            <summary>Dlaczego?</summary>
            <div className="stos">
              {fakty && fakty.glowne.length > 0 ? (
                <dl className="fakty">
                  {fakty.glowne.map((f) => (
                    <div key={f.klucz}>
                      <dt>{f.opis}</dt>
                      <dd>{f.wartosc}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              <p className="drugorzedny">Kiedy dowód traci ważność: {dowod.invalidation}</p>
              <dl className="fakty">
                <div>
                  <dt>Czas oceny</dt>
                  <dd>{czas(dowod.as_of, strefa)}</dd>
                </div>
                <div>
                  <dt>Dane do</dt>
                  <dd>{czas(dowod.data_cutoff, strefa)}</dd>
                </div>
                <div>
                  <dt>Wersja agenta</dt>
                  <dd className="mono">{dowod.agent.version}</dd>
                </div>
                {dowod.model_version ? (
                  <div>
                    <dt>Wersja modelu</dt>
                    <dd className="mono">{dowod.model_version}</dd>
                  </div>
                ) : null}
              </dl>
              {fakty && fakty.techniczne.length > 0 ? (
                <details>
                  <summary>Szczegóły techniczne</summary>
                  <dl className="fakty">
                    {fakty.techniczne.map((f) => (
                      <div key={f.klucz}>
                        <dt className="mono">{f.opis}</dt>
                        <dd className="mono">{f.wartosc}</dd>
                      </div>
                    ))}
                  </dl>
                </details>
              ) : null}
            </div>
          </details>
        </>
      )}
    </article>
  );
}
