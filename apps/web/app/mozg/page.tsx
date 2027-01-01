import type { Metadata } from "next";
import { Fragment } from "react";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { Pokoj } from "@/components/kino/Pokoj";
import { Spis } from "@/components/kino/Spis";
import { Tabela } from "@/components/kino/Tabela";
import { Porownanie } from "@/components/kino/Wskazniki";
import { Biurko } from "@/components/mozg/Biurko";
import { StanBledu, StanPusty } from "@/components/Stany";
import { Zdania } from "@/components/Zdania";
import { pobierzDaneMozgu } from "@/lib/api";
import { cenaZLiczby, czas, liczba } from "@/lib/format";
import {
  czasDzialania,
  czesciTytulu,
  duzaLiczba,
  funding,
  NAZWA_GIELDY,
  nazwaZrodla,
  wiadomosciNaMinute,
  wierszeRynkow,
  wniosekMozgu,
} from "@/lib/mozg";
import { strefaZadania } from "@/lib/strefa-serwer";
import type { BrainDataStatus } from "@/lib/typy";

// Mózg AI, krok M1 (decyzja M39; zakładka na tle Trafności modeli): dane, które Mózg AI
// zbiera na żywo z OKX i Bybit (połączenia, ceny, kontrakty, likwidacje, newsy). Podgląd
// zbierania, nie sygnały: na górze jeden wniosek zwykłymi słowami (zasada spójności 12).
export const metadata: Metadata = { title: "Mózg AI" };

function Naglowek({ children }: { children?: React.ReactNode }) {
  return (
    <header className="kino-tytul">
      <Pokoj typ="mozg" />
      <p className="kino-kicker">Dane, na których uczy się Mózg AI</p>
      <h1 className="kino-h1">Mózg AI: dane na żywo</h1>
      {children}
    </header>
  );
}

type Rynek = BrainDataStatus["markets"][number];

function Cena({ m }: { m: Rynek | null }) {
  if (m?.close == null) return <span className="drugorzedny">—</span>;
  return <span className="liczby">{cenaZLiczby(m.close)}</span>;
}

function Polaczenia({ s }: { s: BrainDataStatus }) {
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Połączenia z giełdami, przewijane">
      <Tabela data-testid="tabela-polaczen">
        <thead>
          <tr>
            <th scope="col">Giełda</th>
            <th scope="col">Co płynie</th>
            <th scope="col">Wiadomości w ostatniej minucie</th>
            <th scope="col">Od startu procesu</th>
          </tr>
        </thead>
        <tbody>
          {s.connections.map((c) => (
            <tr key={`${c.exchange}-${c.channel}`}>
              <th scope="row">{NAZWA_GIELDY[c.exchange]}</th>
              <td>{c.channel}</td>
              <td className="liczby">{duzaLiczba(c.messages_last_minute)}</td>
              <td className="liczby">{duzaLiczba(c.messages_total)}</td>
            </tr>
          ))}
        </tbody>
      </Tabela>
    </section>
  );
}

function Rynki({ s }: { s: BrainDataStatus }) {
  const wiersze = wierszeRynkow(s);
  if (wiersze.length === 0) {
    return (
      <StanPusty tytul="Brak cen">
        <p>Pierwsze zamknięte świece pojawią się minutę po starcie zbierania.</p>
      </StanPusty>
    );
  }
  return (
    // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
    <section className="przewijanie" tabIndex={0} aria-label="Ceny i kontrakty, przewijane">
      <Tabela data-testid="tabela-rynkow-mozgu">
        <thead>
          <tr>
            <th scope="col">Para</th>
            <th scope="col">Cena OKX</th>
            <th scope="col">Cena Bybit</th>
            <th scope="col">Rozpiętość arkusza OKX</th>
            <th scope="col">Opłata finansowania OKX</th>
            <th scope="col">Opłata finansowania Bybit</th>
          </tr>
        </thead>
        <tbody>
          {wiersze.map((w) => (
            <tr key={w.para}>
              <th scope="row">{w.para.replace("-USDT", "")}</th>
              <td>
                <Cena m={w.okx} />
              </td>
              <td>
                <Cena m={w.bybit} />
              </td>
              <td className="liczby">
                {w.okx?.spread_bps == null ? "—" : `${liczba(w.okx.spread_bps, 2)} pb`}
              </td>
              <td className="liczby">{funding(w.okx?.funding_rate)}</td>
              <td className="liczby">{funding(w.bybit?.funding_rate)}</td>
            </tr>
          ))}
        </tbody>
      </Tabela>
    </section>
  );
}

function Likwidacje({ s, strefa }: { s: BrainDataStatus; strefa: string }) {
  return (
    <>
      <p data-testid="likwidacje-razem">
        Od startu procesu: OKX{" "}
        <strong className="liczby">{duzaLiczba(s.liquidations_total.okx ?? 0)}</strong>, Bybit{" "}
        <strong className="liczby">{duzaLiczba(s.liquidations_total.bybit ?? 0)}</strong> likwidacji
        (OKX podaje tylko próbkę: najwyżej jedną na kontrakt na sekundę).
      </p>
      {s.liquidations_recent.length === 0 ? (
        <p className="drugorzedny">Od startu procesu nie było likwidacji.</p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Ostatnie likwidacje, przewijane">
          <Tabela data-testid="tabela-likwidacji">
            <thead>
              <tr>
                <th scope="col">Kiedy</th>
                <th scope="col">Giełda</th>
                <th scope="col">Para</th>
                <th scope="col">Zlikwidowana pozycja</th>
                <th scope="col">Cena</th>
                <th scope="col">Wielkość</th>
              </tr>
            </thead>
            <tbody>
              {s.liquidations_recent.map((l) => (
                <tr key={`${l.exchange}-${l.symbol}-${l.at}-${l.price}-${l.size}-${l.liquidated}`}>
                  <td>{czas(l.at, strefa)}</td>
                  <td>{NAZWA_GIELDY[l.exchange]}</td>
                  <th scope="row">{l.symbol.replace("-USDT", "")}</th>
                  <td>
                    {l.liquidated === "long" ? (
                      <span className="kierunek-spadek">▼ długa (kupujący)</span>
                    ) : (
                      <span className="kierunek-wzrost">▲ krótka (sprzedający)</span>
                    )}
                  </td>
                  <td className="liczby">{cenaZLiczby(l.price)}</td>
                  <td className="liczby">
                    {liczba(l.size, 4)} {l.size_unit === "contracts" ? "kontr." : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      )}
    </>
  );
}

function Tytul({ tytul }: { tytul: string }) {
  return czesciTytulu(tytul).map((czesc, i, wszystkie) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: stała lista części jednego tytułu, bez zmiany kolejności
    <Fragment key={i}>
      {czesc}
      {i < wszystkie.length - 1 ? <wbr /> : null}
    </Fragment>
  ));
}

function Newsy({ s, strefa }: { s: BrainDataStatus; strefa: string }) {
  if (s.news_recent.length === 0) {
    return (
      <StanPusty tytul="Brak newsów">
        <p>Newsy są pobierane co 5 minut; pierwsze pojawią się po pierwszym cyklu.</p>
      </StanPusty>
    );
  }
  return (
    <ul className="stos-maly" data-testid="lista-newsow">
      {s.news_recent.map((n) => (
        <li key={`${n.source}-${n.received_at}-${n.title}-${n.url ?? ""}`}>
          {n.url ? (
            <a href={n.url} target="_blank" rel="noopener noreferrer nofollow">
              <Tytul tytul={n.title} />
            </a>
          ) : (
            <span>
              <Tytul tytul={n.title} />
            </span>
          )}{" "}
          <span className="drugorzedny">
            ({nazwaZrodla(n.source)}, {czas(n.published_at ?? n.received_at, strefa)})
          </span>
        </li>
      ))}
    </ul>
  );
}

type Parametry = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function MozgAI({ searchParams }: Parametry) {
  const parametry = await searchParams;
  const wynik = await pobierzDaneMozgu();
  const strefa = await strefaZadania();
  const czasDanych = wynik.ok && wynik.data.updated_at ? czas(wynik.data.updated_at, strefa) : null;
  const scena = <MiejsceSceny miejsce="stacja" dane={{ ryzyko: null, stozek: null, czasDanych }} />;
  if (!wynik.ok) {
    return (
      <>
        <div data-widok="mozg" className="kino-tresc">
          <Naglowek />
          <Biurko strefa={strefa} parametry={parametry} />
          <div className="kino-panel" data-kino-panel>
            <StanBledu blad={wynik.blad} sekcja="Dane Mózgu AI" />
          </div>
        </div>
        {scena}
      </>
    );
  }
  const s = wynik.data;
  const m = wiadomosciNaMinute(s);
  const dziala = czasDzialania(s.started_at, new Date());
  return (
    <>
      <div data-widok="mozg" className="kino-tresc">
        <Naglowek>
          {s.available ? (
            <dl className="liczniki">
              <div>
                <dt>OKX · wiadomości/min</dt>
                <dd>{duzaLiczba(m.okx)}</dd>
              </div>
              <div>
                <dt>Bybit · wiadomości/min</dt>
                <dd>{duzaLiczba(m.bybit)}</dd>
              </div>
              <div>
                <dt>Opóźnienie p99</dt>
                <dd>
                  {s.latency_p99_ms == null ? "—" : `${liczba(s.latency_p99_ms, 0, true)} ms`}
                </dd>
              </div>
            </dl>
          ) : null}
          <p className="kino-lead" data-testid="mozg-wniosek">
            <Zdania tekst={wniosekMozgu(s)} />
          </p>
          <p className="kino-drugorzedny">
            {s.updated_at ? `Stan z ${czas(s.updated_at, strefa)}` : "Brak stanu"}
            {dziala ? `; proces zbierania działa od ${dziala}` : ""}.{" "}
            <span className="opis-miary">{s.note}</span>
          </p>
        </Naglowek>

        <Biurko strefa={strefa} parametry={parametry} />

        {s.available ? (
          <>
            <Spis
              sekcje={[
                ["mozg-polaczenia", "Połączenia"],
                ["mozg-rynki", "Ceny"],
                ["mozg-likwidacje", "Likwidacje"],
                ["mozg-newsy", "Wiadomości"],
              ]}
            />
            <section className="kino-panel stos" data-kino-panel aria-labelledby="mozg-polaczenia">
              <h2 id="mozg-polaczenia" className="kino-h3">
                Połączenia z giełdami
              </h2>
              <p>
                W ostatniej minucie: OKX <strong className="liczby">{duzaLiczba(m.okx)}</strong>,
                Bybit <strong className="liczby">{duzaLiczba(m.bybit)}</strong> wiadomości (świece,
                transakcje, arkusz zleceń, kontrakty).
                {s.latency_p99_ms == null
                  ? ""
                  : ` 99% wiadomości dociera w mniej niż ${liczba(s.latency_p99_ms, 0, true)} ms.`}
              </p>
              <Porownanie
                wiersze={[
                  { nazwa: "OKX · wiadomości / min", liczba: m.okx, tekst: duzaLiczba(m.okx) },
                  {
                    nazwa: "Bybit · wiadomości / min",
                    liczba: m.bybit,
                    tekst: duzaLiczba(m.bybit),
                  },
                ]}
              />
              <Polaczenia s={s} />
            </section>

            <section className="kino-panel stos" data-kino-panel aria-labelledby="mozg-rynki">
              <h2 id="mozg-rynki" className="kino-h3">
                Rynek teraz: ceny z dwóch giełd
              </h2>
              <p className="drugorzedny">
                Zamknięcie ostatniej świecy 1 min na każdej giełdzie, rozpiętość arkusza zleceń (w
                punktach bazowych) i opłata finansowania kontraktu wieczystego za jeden okres
                rozliczenia (funding).
              </p>
              <Rynki s={s} />
            </section>

            <section className="kino-panel stos" data-kino-panel aria-labelledby="mozg-likwidacje">
              <h2 id="mozg-likwidacje" className="kino-h3">
                Likwidacje
              </h2>
              <Likwidacje s={s} strefa={strefa} />
            </section>
          </>
        ) : (
          <div className="kino-panel" data-kino-panel>
            <StanPusty tytul="Brak danych zbierania">
              <p>Proces zbierania jeszcze nie zapisał stanu. Odśwież stronę za minutę.</p>
            </StanPusty>
          </div>
        )}

        <section className="kino-panel stos" data-kino-panel aria-labelledby="mozg-newsy">
          <h2 id="mozg-newsy" className="kino-h3">
            Newsy i ogłoszenia giełd
          </h2>
          <p className="drugorzedny">
            Nagłówki z RSS wydawców i ogłoszeń OKX i Bybit, pobierane co 5 minut, bez modelu
            językowego. Mózg AI zapisze je i oceni reakcję cen dopiero w kroku M5.
          </p>
          {s.news_available && !s.news_fresh ? (
            <p data-testid="newsy-nieaktualne">
              Uwaga: newsy nie były odświeżane od ponad 20 minut
              {s.news_updated_at ? ` (ostatnio ${czas(s.news_updated_at, strefa)})` : ""}.
            </p>
          ) : null}
          <Newsy s={s} strefa={strefa} />
        </section>

        {s.available ? (
          <details className="szczegoly-zaawansowane kino-panel" data-kino-panel>
            <summary>Szczegóły dla zaawansowanych</summary>
            <p className="drugorzedny">
              Opóźnienie odbioru (czas odbioru minus czas giełdy) w ostatniej minucie: mediana{" "}
              {s.latency_p50_ms == null ? "—" : `${liczba(s.latency_p50_ms, 0, true)} ms`}, 99.
              percentyl {s.latency_p99_ms == null ? "—" : `${liczba(s.latency_p99_ms, 0, true)} ms`}
              .
            </p>
            <p className="drugorzedny">
              Procesor procesu zbierania:{" "}
              {s.process_cpu_pct == null ? "—" : `${liczba(s.process_cpu_pct, 1)}%`} rdzenia. Pary:{" "}
              {s.pairs.join(", ")}.
            </p>
          </details>
        ) : null}
      </div>
      {scena}
    </>
  );
}
