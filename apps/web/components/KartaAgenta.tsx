import { StanBrakDanych } from "@/components/Stany";
import { opisaneFakty } from "@/lib/fakty";
import { czas, type JezykFormatu, liczba, procent, szansa } from "@/lib/format";
import type { Jezyk } from "@/lib/jezyk";
import {
  agentN,
  type NapisyAktywa,
  type NapisyEtykiet,
  opisAgentaN,
  rezimN,
  wstaw,
  wstawElementy,
} from "@/lib/napisy";
import { zwrotProsty } from "@/lib/ocena";
import { AGENCI_Z_PRZEWAGA, szansaAgentaDoPokazania } from "@/lib/sygnaly";
import type { Agent, AgentMetrics, Evidence, MetricsBlock } from "@/lib/typy";
import pl from "@/messages/pl.json";

type NapisyKarty = NapisyAktywa["agent"];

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
export function porownanieBriera(
  brier: number,
  odniesienie: number,
  n: NapisyKarty = pl.aktywo.agent,
  jf: JezykFormatu = "pl",
): string {
  if (!Number.isFinite(brier) || !Number.isFinite(odniesienie) || !(odniesienie > 0)) {
    return n.porownanieNiedostepne;
  }
  const roznica = (odniesienie - brier) / odniesienie;
  const tekst = procent(Math.abs(roznica), 1, jf);
  if (tekst === procent(0, 1, jf)) return n.takSamo;
  return wstaw(roznica > 0 ? n.brierNizszy : n.brierWyzszy, { o: tekst });
}

/** Trafność po ludzku (poprawki interfejsu 10.12.2026, punkt 7): jak agent wypadł na tle
 * zwykłej częstości wzrostów, bez nazw metryk. Ta sama różnica Briera co w szczegółach. */
export const PROG_TAK_SAMO = 0.01;
export function trafnoscPoLudzku(
  blok: MetricsBlock,
  naZywo = false,
  n: NapisyKarty = pl.aktywo.agent,
  jf: JezykFormatu = "pl",
): string | null {
  const kiedy = naZywo ? n.kiedyZywo : n.kiedyHistoria;
  if (blok.brier !== null && blok.brier_baseline_freq !== null) {
    const b = blok.brier;
    const o = blok.brier_baseline_freq;
    if (!Number.isFinite(b) || !Number.isFinite(o) || !(o > 0)) return null;
    const roznica = (o - b) / o;
    // poniżej 1% różnicy względnej Briera mówimy „tak samo” (różnica w granicach szumu
    // dużej próby; liczby są w szczegółach)
    if (Math.abs(roznica) < PROG_TAK_SAMO) return wstaw(n.trafnoscTakSamo, { kiedy });
    if (roznica < 0) return wstaw(n.trafnoscGorzej, { kiedy });
    // S47 (audyt planu 19.12.2026, W 2.1): „lepiej” tylko z testem istotności po dniach, którego
    // panel nie ma, więc bez tego słowa; liczby są w szczegółach
    return wstaw(n.trafnoscNieWykazano, { kiedy, o: procent(roznica, 1, jf) });
  }
  if (blok.coverage_90 !== null && Number.isFinite(blok.coverage_90)) {
    return wstaw(n.trafnoscPokrycie, { kiedy, procent: procent(blok.coverage_90, 0, jf) });
  }
  return null;
}

const HISTORIA = "test historyczny";

function JednaTrafnosc({ t, n, jf }: { t: ZrodloTrafnosci; n: NapisyKarty; jf: JezykFormatu }) {
  const { blok } = t;
  const historia = t.zrodlo === HISTORIA;
  const opis = wstaw(n.opisBloku, {
    nazwa: historia ? n.nazwaHistoria : n.nazwaZywo,
    zrodlo: historia ? n.zrodloHistoria : n.zrodloZywo,
    n: liczba(blok.n, 0, true, jf),
  });
  if (blok.brier !== null && blok.brier_baseline_freq !== null) {
    return (
      <p className="drugorzedny">
        {wstawElementy(n.brier, {
          opis,
          brier: <span className="liczby">{liczba(blok.brier, 3, false, jf)}</span>,
          odniesienie: (
            <span className="liczby">{liczba(blok.brier_baseline_freq, 3, false, jf)}</span>
          ),
          porownanie: porownanieBriera(blok.brier, blok.brier_baseline_freq, n, jf),
        })}
      </p>
    );
  }
  if (blok.coverage_90 !== null) {
    return (
      <p className="drugorzedny">
        {wstawElementy(n.pokrycie90, {
          opis,
          procent: <span className="liczby">{procent(blok.coverage_90, 1, jf)}</span>,
        })}
      </p>
    );
  }
  return <p className="drugorzedny">{wstaw(n.brakMiary, { opis })}</p>;
}

function Trafnosc({
  metryki,
  n,
  jf,
}: {
  metryki: AgentMetrics | null;
  n: NapisyKarty;
  jf: JezykFormatu;
}) {
  const bloki = blokiTrafnosci(metryki);
  if (bloki.length === 0) {
    const liczbaRozliczonych = metryki?.live.n ?? 0;
    const min = metryki?.min_settled ?? 30;
    return (
      <p className="drugorzedny">
        {wstaw(n.zaMalo, { n: String(liczbaRozliczonych), min: String(min) })}
      </p>
    );
  }
  const zdania = bloki
    .map((t) => trafnoscPoLudzku(t.blok, t.zrodlo !== HISTORIA, n, jf))
    .filter((z): z is string => z !== null);
  return (
    <div className="stos-maly" data-testid="trafnosc">
      {zdania.length > 0 ? (
        <p data-testid="trafnosc-po-ludzku">
          {zdania.map((z, i) => (
            <span key={z}>
              {i ? " " : ""}
              {z}
            </span>
          ))}
        </p>
      ) : null}
      <details className="szczegoly-zaawansowane">
        <summary>{n.szczegoly}</summary>
        <div className="stos-maly">
          {bloki.map((t) => (
            <JednaTrafnosc key={t.zrodlo} t={t} n={n} jf={jf} />
          ))}
        </div>
      </details>
    </div>
  );
}

/** Zmierzone pokrycia zakresu 90% agenta (test historyczny i na żywo, gdy zmierzone). */
export function pokryciaZakresu(m: AgentMetrics | null): number[] {
  return blokiTrafnosci(m)
    .map((t) => t.blok.coverage_90)
    .filter((c): c is number => c !== null && Number.isFinite(c));
}

/** S47 (audyt planu 19.12.2026, poz. 10–12): „9 na 10” tylko, gdy każde zmierzone pokrycie
 * zakresu 90% mieści się w 87–93%; inaczej zakres pod nazwą, z tym, co naprawdę obejmował. */
export function opisZakresu(
  pokrycie: number[],
  n: NapisyKarty = pl.aktywo.agent,
  jf: JezykFormatu = "pl",
): string {
  if (pokrycie.length === 0) return n.zakresNiezmierzony;
  const najgorsze = pokrycie.reduce((a, b) => (Math.abs(b - 0.9) > Math.abs(a - 0.9) ? b : a));
  if (pokrycie.every((c) => c >= 0.87 && c <= 0.93)) return n.zakres9na10;
  return wstaw(n.zakresInny, { procent: procent(najgorsze, 0, jf) });
}

function Wniosek({
  d,
  pokrycie,
  n,
  e,
  jf,
}: {
  d: Evidence;
  pokrycie: number[];
  n: NapisyKarty;
  e: NapisyEtykiet;
  jf: JezykFormatu;
}) {
  return (
    <div className="stos-maly">
      {/* recenzja S26, B1: liczba tylko dla agenta z potwierdzoną przewagą (dziś żaden) */}
      {d.p_up !== null && szansaAgentaDoPokazania(d.agent.name, d.p_up) ? (
        <p>
          {n.szansa24} <strong className="liczby">{szansa(d.p_up, jf)}</strong>.
        </p>
      ) : null}
      {d.p_up !== null && !szansaAgentaDoPokazania(d.agent.name, d.p_up) ? (
        <p data-testid="agent-bez-przewagi">
          {n.kierunek24}{" "}
          {AGENCI_Z_PRZEWAGA.has(d.agent.name) ? e.bezPrzewagi : e.bezPotwierdzonejPrzewagi}.
        </p>
      ) : null}
      {d.quantiles ? (
        <p data-testid="agent-zakres">
          {wstawElementy(n.zakresOdDo, {
            opis: opisZakresu(pokrycie, n, jf),
            od: <span className="liczby">{procent(zwrotProsty(d.quantiles.q05), 1, jf)}</span>,
            do: <span className="liczby">{procent(zwrotProsty(d.quantiles.q95), 1, jf)}</span>,
          })}
        </p>
      ) : null}
      {d.regime_view ? <p>{wstaw(n.stanRynku, { stan: rezimN(e, d.regime_view) })}</p> : null}
      {d.p_up === null && !d.quantiles && !d.regime_view ? (
        <p className="drugorzedny">{n.brakOceny}</p>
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
  napisy: n = pl.aktywo.agent,
  etykiety: e = pl.etykiety,
  jezyk = "pl",
}: {
  nazwa: string;
  opis: Agent | null;
  dowod: Evidence | null;
  metryki: AgentMetrics | null;
  strefa?: string;
  napisy?: NapisyKarty;
  etykiety?: NapisyEtykiet;
  jezyk?: Jezyk;
}) {
  const o = opisAgentaN(e, nazwa);
  const eksperymentalny =
    opis?.status === "experimental" || blokTrafnosci(metryki)?.blok.experimental === true;
  const jf: JezykFormatu = jezyk;
  const fakty = dowod ? opisaneFakty(dowod.facts, strefa, nazwa, jezyk) : null;
  return (
    <article
      className="karta karta-agenta stos"
      data-testid={`agent-${nazwa}`}
      id={`agent-${nazwa}`}
    >
      <div className="stos-maly">
        <h3>
          {agentN(e, nazwa)}{" "}
          {eksperymentalny ? <span className="plakietka">{n.eksperymentalny}</span> : null}
        </h3>
        <p className="drugorzedny">
          {o?.poLudzku ?? wstaw(n.metoda, { metoda: o?.krotko ?? n.opisWTrafnosci })}
        </p>
      </div>
      {dowod === null ? (
        <StanBrakDanych tytul={n.brakDowoduTytul} powod={n.brakDowodu} />
      ) : dowod.status !== "active" ? (
        <StanBrakDanych
          tytul={n.brakAktualnegoTytul}
          powod={wstaw(n.ostatniDowod, {
            czas: czas(dowod.as_of, strefa, jf),
            stan:
              dowod.status === "expired"
                ? n.wygasl
                : dowod.status === "invalidated"
                  ? n.uniewazniony
                  : n.rozliczony,
          })}
        />
      ) : (
        <>
          <Wniosek d={dowod} pokrycie={pokryciaZakresu(metryki)} n={n} e={e} jf={jf} />
          <Trafnosc metryki={metryki} n={n} jf={jf} />
          <details>
            <summary>{n.naCzym}</summary>
            <div className="stos">
              {o?.poLudzku ? (
                <p className="drugorzedny">{wstaw(n.metoda, { metoda: o.krotko })}</p>
              ) : null}
              {fakty && fakty.glowne.length > 0 ? (
                <dl className="fakty">
                  {fakty.glowne.map((f) => (
                    <div key={f.klucz}>
                      <dt>{f.opis}</dt>
                      <dd data-z-api={f.klucz === "model" ? "" : undefined}>{f.wartosc}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
              <p className="drugorzedny">
                {n.traciWaznosc} <span data-z-api="">{dowod.invalidation}</span>
              </p>
              <dl className="fakty">
                <div>
                  <dt>{n.czasOceny}</dt>
                  <dd>{czas(dowod.as_of, strefa, jf)}</dd>
                </div>
                <div>
                  <dt>{n.daneDo}</dt>
                  <dd>{czas(dowod.data_cutoff, strefa, jf)}</dd>
                </div>
                <div>
                  <dt>{n.wersjaAgenta}</dt>
                  <dd className="mono">{dowod.agent.version}</dd>
                </div>
                {dowod.model_version ? (
                  <div>
                    <dt>{n.wersjaModelu}</dt>
                    <dd className="mono">{dowod.model_version}</dd>
                  </div>
                ) : null}
              </dl>
              {fakty && fakty.techniczne.length > 0 ? (
                <details>
                  <summary>{n.techniczne}</summary>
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
