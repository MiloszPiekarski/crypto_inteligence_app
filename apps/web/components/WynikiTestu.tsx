import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { KrzywaKapitalu } from "@/components/KrzywaKapitalu";
import { Podpowiedz } from "@/components/Podpowiedz";
import { powodWyjscia } from "@/lib/etykiety";
import { cenaZLiczby, czas, czasTrwania, dzienDanych, liczba, procent } from "@/lib/format";
import type { Backtest } from "@/lib/typy";

type Metryki = Backtest["result"]["metrics"];
type Kafel = { nazwa: string; opis: string; wartosc: (m: Metryki) => string | null };

const BRAK_TRANSAKCJI = "nie dotyczy (0 transakcji)";

function lubBrak(x: number | null, format: (x: number) => string): string | null {
  return x === null ? null : format(x);
}

export const KAFLE: Kafel[] = [
  {
    nazwa: "Zwrot całkowity",
    opis: "Zmiana kapitału od początku do końca testu, po kosztach.",
    wartosc: (m) => procent(m.total_return, 1),
  },
  {
    nazwa: "CAGR",
    opis: "Średni zwrot roczny, gdyby wynik rozłożyć równo na lata.",
    wartosc: (m) => lubBrak(m.cagr, (x) => procent(x, 1)),
  },
  {
    nazwa: "Sharpe",
    opis: "Zwrot w stosunku do zmienności wyniku (rocznie). Wyżej = więcej zwrotu na jednostkę wahań.",
    wartosc: (m) => lubBrak(m.sharpe, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Sortino",
    opis: "Jak Sharpe, ale liczy tylko wahania w dół.",
    wartosc: (m) => lubBrak(m.sortino, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Maks. obsunięcie",
    opis: "Największy spadek kapitału od szczytu do dołka i czas do odrobienia albo do końca testu.",
    wartosc: (m) => `${procent(m.max_drawdown, 1)} (${czasTrwania(m.max_drawdown_duration_hours)})`,
  },
  {
    nazwa: "Trafność",
    opis: "Odsetek transakcji zakończonych zyskiem.",
    wartosc: (m) => (m.trades === 0 ? BRAK_TRANSAKCJI : lubBrak(m.win_rate, (x) => procent(x, 1))),
  },
  {
    nazwa: "Profit factor",
    opis: "Suma zysków podzielona przez sumę strat z transakcji. Powyżej 1 zyski przeważają.",
    wartosc: (m) =>
      m.trades === 0 ? BRAK_TRANSAKCJI : lubBrak(m.profit_factor, (x) => liczba(x, 2)),
  },
  {
    nazwa: "Liczba transakcji",
    opis: "Ile razy strategia była na rynku i z niego zeszła.",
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
      <p className="etykieta-karty">
        {kafel.nazwa} <Podpowiedz tresc={kafel.opis} nazwa={`Co oznacza: ${kafel.nazwa}`} />
      </p>
      <p className="wartosc-glowna">{w ?? <span className="drugorzedny">brak danych</span>}</p>
      <p className="kafel__porownanie">kup i trzymaj: {o ?? "brak danych"}</p>
    </div>
  );
}

export function WynikiTestu({ wynik, strefa }: { wynik: Backtest; strefa?: string }) {
  const r = wynik.result;
  const b = wynik.benchmark;
  return (
    <div className="stos" data-testid="wyniki-testu">
      <p>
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
      <h2>Krzywa kapitału</h2>
      <KrzywaKapitalu wynik={r} odniesienie={b} />
      <h2>Transakcje</h2>
      {r.trades.length === 0 ? (
        <p data-testid="brak-transakcji">Strategia nie zawarła żadnej transakcji w tym okresie.</p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Lista transakcji, przewijana">
          <table data-testid="tabela-transakcji">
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
          </table>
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
