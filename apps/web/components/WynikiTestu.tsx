import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { KrzywaKapitalu } from "@/components/KrzywaKapitalu";
import { Tabela } from "@/components/kino/Tabela";
import { Porownanie } from "@/components/kino/Wskazniki";
import { powodWyjscia } from "@/lib/etykiety";
import { cenaZLiczby, czas, czasTrwania, dzienDanych, liczba, procent } from "@/lib/format";
import { NAZWA_STRATEGII } from "@/lib/laboratorium";
import type { Backtest } from "@/lib/typy";

type Metryki = Backtest["result"]["metrics"];
/** `opis`: jedno zdanie prostym językiem, widoczne pod liczbą (poprawki interfejsu
 * 10.12.2026, pkt 8); nazwa techniczna w nawiasie tylko tam, gdzie jest powszechna. */
type Kafel = { nazwa: string; opis: string; wartosc: (m: Metryki) => string | null };

const BRAK_TRANSAKCJI = "nie dotyczy (0 transakcji)";

function lubBrak(x: number | null, format: (x: number) => string): string | null {
  return x === null ? null : format(x);
}

export const KAFLE: Kafel[] = [
  {
    nazwa: "Zysk albo strata",
    opis: "O ile zmienił się kapitał od początku do końca testu, po kosztach.",
    wartosc: (m) => procent(m.total_return, 1),
  },
  {
    nazwa: "Średnio na rok (CAGR)",
    opis: "Jaki byłby zysk co roku, gdyby wynik rozłożyć równo na lata.",
    wartosc: (m) => lubBrak(m.cagr, (x) => procent(x, 1)),
  },
  {
    nazwa: "Zysk względem wahań (Sharpe)",
    opis: "Ile zysku przypada na nerwowe wahania kapitału. Wyżej znaczy spokojniejszy zysk; poniżej 0 to strata.",
    wartosc: (m) => lubBrak(m.sharpe, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Zysk względem spadków (Sortino)",
    opis: "Jak poprzednia liczba, ale liczy tylko wahania w dół. Wyżej znaczy lepiej.",
    wartosc: (m) => lubBrak(m.sortino, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Największy spadek",
    opis: "Ile najwięcej kapitał stracił od szczytu do dołka i jak długo trwało odrabianie (albo do końca testu).",
    wartosc: (m) => `${procent(m.max_drawdown, 1)} (${czasTrwania(m.max_drawdown_duration_hours)})`,
  },
  {
    nazwa: "Udane transakcje",
    opis: "Jaka część transakcji zakończyła się zyskiem.",
    wartosc: (m) => (m.trades === 0 ? BRAK_TRANSAKCJI : lubBrak(m.win_rate, (x) => procent(x, 1))),
  },
  {
    nazwa: "Zyski do strat (profit factor)",
    opis: "Suma zysków podzielona przez sumę strat. Powyżej 1 zyski przeważają nad stratami.",
    wartosc: (m) =>
      m.trades === 0 ? BRAK_TRANSAKCJI : lubBrak(m.profit_factor, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Liczba transakcji",
    opis: "Ile zakończonych transakcji było w teście.",
    wartosc: (m) => liczba(m.trades, 0, true),
  },
];

export function KafelMetryki({
  kafel,
  wynik,
  odniesienie,
}: {
  kafel: Kafel;
  wynik: Metryki;
  odniesienie: Metryki;
}) {
  const w = kafel.wartosc(wynik);
  const o = kafel.wartosc(odniesienie);
  return (
    <div className="karta stos-maly" data-testid="kafel-metryki">
      <p className="etykieta-karty">{kafel.nazwa}</p>
      <p className="wartosc-glowna">{w ?? <span className="drugorzedny">brak danych</span>}</p>
      <p className="kafel__porownanie">samo posiadanie aktywa: {o ?? "brak danych"}</p>
      <p className="kafel__opis drugorzedny">{kafel.opis}</p>
    </div>
  );
}

/** Wynik testu zwykłym językiem: „Gdyby 10.12.2024 zamienić 10 000 USDT na BTC…” i jedno
 * zdanie porównania z „kup i trzymaj” (poprawki interfejsu 10.12.2026, pkt 8). Wszystkie
 * liczby z odpowiedzi API; różnica kapitałów to odejmowanie dwóch liczb z API. */
export function podsumowanieTestu(wynik: Backtest): [string, string] {
  const r = wynik.result;
  const b = wynik.benchmark;
  const q = wynik.quote;
  const start = cenaZLiczby(wynik.initial_capital);
  const zw = (x: number) => `${x > 0 ? "+" : ""}${procent(x, 1)}`;
  const pierwsze =
    wynik.strategy.type === "buy_and_hold"
      ? `Gdyby ${dzienDanych(wynik.coverage.data_start)} zamienić ${start} ${q} na ${wynik.asset.symbol} i nic nie zmieniać do ${dzienDanych(wynik.coverage.data_end)}, po kosztach byłoby ${cenaZLiczby(r.final_capital)} ${q} (${zw(r.metrics.total_return)}).`
      : `Gdyby ${dzienDanych(wynik.coverage.data_start)} przeznaczyć ${start} ${q} na ${wynik.asset.symbol} według strategii „${NAZWA_STRATEGII[wynik.strategy.type]}”, do ${dzienDanych(wynik.coverage.data_end)} po kosztach byłoby ${cenaZLiczby(r.final_capital)} ${q} (${zw(r.metrics.total_return)}).`;
  const roznica = r.final_capital - b.final_capital;
  const drugie =
    wynik.strategy.type === "buy_and_hold"
      ? "To jest punkt odniesienia: inne strategie porównujemy właśnie z tym wynikiem."
      : Math.abs(roznica) < 0.005
        ? `Samo posiadanie aktywa przez cały okres dałoby tyle samo: ${cenaZLiczby(b.final_capital)} ${q}.`
        : `Samo posiadanie aktywa przez cały okres dałoby ${cenaZLiczby(b.final_capital)} ${q} (${zw(b.metrics.total_return)}), czyli strategia wypadła o ${cenaZLiczby(Math.abs(roznica))} ${q} ${roznica > 0 ? "lepiej" : "gorzej"}.`;
  return [pierwsze, drugie];
}

export function WynikiTestu({ wynik, strefa }: { wynik: Backtest; strefa?: string }) {
  const r = wynik.result;
  const b = wynik.benchmark;
  const [zdanie, porownanie] = podsumowanieTestu(wynik);
  return (
    <div className="stos" data-testid="wyniki-testu">
      <Porownanie
        wiersze={[
          {
            nazwa: "Strategia · zwrot po kosztach",
            liczba: r.metrics.total_return,
            tekst: procent(r.metrics.total_return, 1),
          },
          {
            nazwa: "Kup i trzymaj · zwrot po kosztach",
            liczba: b.metrics.total_return,
            tekst: procent(b.metrics.total_return, 1),
          },
        ]}
      />
      <p className="kino-lead" data-testid="wyniki-podsumowanie">
        {zdanie} {porownanie}
      </p>
      <p className="drugorzedny">Wynik z przeszłości nie mówi, co stanie się dalej.</p>
      <p className="drugorzedny">
        {wynik.asset.symbol}/{wynik.quote}, {dzienDanych(wynik.coverage.data_start)} –{" "}
        {dzienDanych(wynik.coverage.data_end)} (dni UTC); kapitał początkowy{" "}
        <span className="liczby">{cenaZLiczby(wynik.initial_capital)}</span>, końcowy{" "}
        <span className="liczby">{cenaZLiczby(r.final_capital)}</span> {wynik.quote} (kup i trzymaj:{" "}
        <span className="liczby">{cenaZLiczby(b.final_capital)}</span>).
      </p>
      {wynik.coverage.missing_bars > 0 ? (
        <KomunikatOstrzegawczy
          rodzaj="ostrzeżenie"
          tekst={`W wybranym okresie brakuje ${wynik.coverage.missing_bars} z ${wynik.coverage.bars + wynik.coverage.missing_bars} świec godzinowych.`}
        />
      ) : null}
      <div className="kafle">
        {KAFLE.map((k) => (
          <KafelMetryki key={k.nazwa} kafel={k} wynik={r.metrics} odniesienie={b.metrics} />
        ))}
      </div>
      <h2>Jak zmieniał się kapitał</h2>
      <KrzywaKapitalu wynik={r} odniesienie={b} />
      <h2>Transakcje</h2>
      {r.trades.length === 0 ? (
        <p data-testid="brak-transakcji">Strategia nie zawarła żadnej transakcji w tym okresie.</p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Lista transakcji, przewijana">
          <Tabela data-testid="tabela-transakcji">
            <caption className="tylko-czytnik">Lista transakcji strategii</caption>
            <thead>
              <tr>
                <th scope="col">Początek</th>
                <th scope="col">Koniec</th>
                <th scope="col" className="do-prawej">
                  Wynik
                </th>
                <th scope="col">Powód zakończenia</th>
              </tr>
            </thead>
            <tbody>
              {r.trades.map((t) => (
                <tr key={t.entry_ts}>
                  <td>{czas(t.entry_ts, strefa)}</td>
                  <td>{czas(t.exit_ts, strefa)}</td>
                  <td
                    className={`do-prawej liczby ${t.trade_return > 0 ? "kierunek-wzrost" : t.trade_return < 0 ? "kierunek-spadek" : "kierunek-neutralny"}`}
                  >
                    {t.trade_return > 0 ? "+" : ""}
                    {procent(t.trade_return, 2)}
                  </td>
                  <td>{powodWyjscia(t.exit_reason)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      )}
      <section className="stos-maly" aria-label="Uwagi do wyniku">
        {wynik.notes.map((n) => (
          <KomunikatOstrzegawczy key={n} rodzaj="podpowiedź" tekst={n} />
        ))}
        <KomunikatOstrzegawczy
          rodzaj="ostrzeżenie"
          tekst="Uproszczenia testu: brak kosztu finansowania (funding) i stały poślizg, niezależny od wolumenu."
        />
      </section>
    </div>
  );
}
