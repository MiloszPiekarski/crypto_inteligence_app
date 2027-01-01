import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { KrzywaKapitalu } from "@/components/KrzywaKapitalu";
import { Tabela } from "@/components/kino/Tabela";
import { Porownanie } from "@/components/kino/Wskazniki";
import { useJezykFormatu } from "@/components/Strefa";
import {
  cenaZLiczby,
  czas,
  czasTrwania,
  dzienDanych,
  type JezykFormatu,
  liczba,
  procent,
} from "@/lib/format";
import { type NapisyWynikow, wstaw, wstawElementy } from "@/lib/napisy";
import { nazwaStrategiiN } from "@/lib/nazwa-strategii";
import type { Backtest } from "@/lib/typy";

type Metryki = Backtest["result"]["metrics"];
type NapisyKafli = NapisyWynikow["wyniki"]["kafle"];
/** Kafel metryki: nazwa i jedno zdanie prostym językiem (widoczne pod liczbą, poprawki
 * interfejsu 10.12.2026, pkt 8) są w słowniku pod kluczem `klucz`; nazwa techniczna
 * w nawiasie tylko tam, gdzie jest powszechna. `null` = brak danych, `nieDotyczy` = 0 transakcji. */
type Kafel = {
  klucz: keyof NapisyKafli;
  wartosc: (m: Metryki, jf: JezykFormatu) => string | null | typeof NIE_DOTYCZY;
};

const NIE_DOTYCZY = Symbol("nie dotyczy");

function lubBrak(x: number | null, format: (x: number) => string): string | null {
  return x === null ? null : format(x);
}

export const KAFLE: Kafel[] = [
  { klucz: "zysk", wartosc: (m, jf) => procent(m.total_return, 1, jf) },
  { klucz: "cagr", wartosc: (m, jf) => lubBrak(m.cagr, (x) => procent(x, 1, jf)) },
  { klucz: "sharpe", wartosc: (m, jf) => lubBrak(m.sharpe, (x) => liczba(x, 2, false, jf)) },
  { klucz: "sortino", wartosc: (m, jf) => lubBrak(m.sortino, (x) => liczba(x, 2, false, jf)) },
  {
    klucz: "spadek",
    wartosc: (m, jf) =>
      `${procent(m.max_drawdown, 1, jf)} (${czasTrwania(m.max_drawdown_duration_hours)})`,
  },
  {
    klucz: "udane",
    wartosc: (m, jf) =>
      m.trades === 0 ? NIE_DOTYCZY : lubBrak(m.win_rate, (x) => procent(x, 1, jf)),
  },
  {
    klucz: "zyskiDoStrat",
    wartosc: (m, jf) =>
      m.trades === 0 ? NIE_DOTYCZY : lubBrak(m.profit_factor, (x) => liczba(x, 2, false, jf)),
  },
  { klucz: "transakcje", wartosc: (m, jf) => liczba(m.trades, 0, true, jf) },
];

export function KafelMetryki({
  kafel,
  wynik,
  odniesienie,
  napisy: n,
}: {
  kafel: Kafel;
  wynik: Metryki;
  odniesienie: Metryki;
  napisy: NapisyWynikow["wyniki"];
}) {
  const jf = useJezykFormatu();
  const tekst = (x: ReturnType<Kafel["wartosc"]>) => (x === NIE_DOTYCZY ? n.nieDotyczy : x);
  const w = tekst(kafel.wartosc(wynik, jf));
  const o = tekst(kafel.wartosc(odniesienie, jf));
  const { nazwa, opis } = n.kafle[kafel.klucz];
  return (
    <div className="karta stos-maly" data-testid="kafel-metryki">
      <p className="etykieta-karty">{nazwa}</p>
      <p className="wartosc-glowna">{w ?? <span className="drugorzedny">{n.brakDanych}</span>}</p>
      <p className="kafel__porownanie">{wstaw(n.odniesienie, { wartosc: o ?? n.brakDanych })}</p>
      <p className="kafel__opis drugorzedny">{opis}</p>
    </div>
  );
}

/** Wynik testu zwykłym językiem: „Gdyby 10.12.2024 zamienić 10 000 USDT na BTC…” i jedno
 * zdanie porównania z „kup i trzymaj” (poprawki interfejsu 10.12.2026, pkt 8). Wszystkie
 * liczby z odpowiedzi API; różnica kapitałów to odejmowanie dwóch liczb z API. */
export function podsumowanieTestu(
  wynik: Backtest,
  napisy: NapisyWynikow,
  jf: JezykFormatu = "pl",
): [string, string] {
  const n = napisy.wyniki;
  const r = wynik.result;
  const b = wynik.benchmark;
  const q = wynik.quote;
  const zw = (x: number) => `${x > 0 ? "+" : ""}${procent(x, 1, jf)}`;
  const kupITrzymaj = wynik.strategy.type === "buy_and_hold";
  const pierwsze = wstaw(kupITrzymaj ? n.zdanieKup : n.zdanieStrategia, {
    od: dzienDanych(wynik.coverage.data_start, jf),
    do: dzienDanych(wynik.coverage.data_end, jf),
    start: cenaZLiczby(wynik.initial_capital, jf),
    q,
    symbol: wynik.asset.symbol,
    nazwa: nazwaStrategiiN(napisy.nazwyStrategii, wynik.strategy.type),
    koniec: cenaZLiczby(r.final_capital, jf),
    zmiana: zw(r.metrics.total_return),
  });
  const roznica = r.final_capital - b.final_capital;
  const wartosci = {
    kwota: cenaZLiczby(b.final_capital, jf),
    q,
    zmiana: zw(b.metrics.total_return),
    roznica: cenaZLiczby(Math.abs(roznica), jf),
  };
  const drugie = kupITrzymaj
    ? n.punktOdniesienia
    : wstaw(Math.abs(roznica) < 0.005 ? n.tyleSamo : roznica > 0 ? n.lepiej : n.gorzej, wartosci);
  return [pierwsze, drugie];
}

export function WynikiTestu({
  wynik,
  strefa,
  napisy,
}: {
  wynik: Backtest;
  strefa?: string;
  napisy: NapisyWynikow;
}) {
  const jf = useJezykFormatu();
  const n = napisy.wyniki;
  const r = wynik.result;
  const b = wynik.benchmark;
  const [zdanie, porownanie] = podsumowanieTestu(wynik, napisy, jf);
  return (
    <div className="stos" data-testid="wyniki-testu">
      <Porownanie
        wiersze={[
          {
            nazwa: n.zwrotStrategii,
            liczba: r.metrics.total_return,
            tekst: procent(r.metrics.total_return, 1, jf),
          },
          {
            nazwa: n.zwrotKup,
            liczba: b.metrics.total_return,
            tekst: procent(b.metrics.total_return, 1, jf),
          },
        ]}
      />
      <p className="kino-lead" data-testid="wyniki-podsumowanie">
        <span>{zdanie}</span> <span>{porownanie}</span>
      </p>
      <p className="drugorzedny">{napisy.przeszlosc}</p>
      <p className="drugorzedny">
        {wstawElementy(n.zakres, {
          para: `${wynik.asset.symbol}/${wynik.quote}`,
          od: dzienDanych(wynik.coverage.data_start, jf),
          do: dzienDanych(wynik.coverage.data_end, jf),
          start: <span className="liczby">{cenaZLiczby(wynik.initial_capital, jf)}</span>,
          koniec: <span className="liczby">{cenaZLiczby(r.final_capital, jf)}</span>,
          q: wynik.quote,
          kup: <span className="liczby">{cenaZLiczby(b.final_capital, jf)}</span>,
        })}
      </p>
      {wynik.coverage.missing_bars > 0 ? (
        <KomunikatOstrzegawczy
          rodzaj="ostrzeżenie"
          napisy={napisy.komunikat}
          tekst={wstaw(n.luka, {
            brak: String(wynik.coverage.missing_bars),
            wszystkie: String(wynik.coverage.bars + wynik.coverage.missing_bars),
          })}
        />
      ) : null}
      <div className="kafle">
        {KAFLE.map((k) => (
          <KafelMetryki
            key={k.klucz}
            kafel={k}
            wynik={r.metrics}
            odniesienie={b.metrics}
            napisy={n}
          />
        ))}
      </div>
      <h2>{n.kapital}</h2>
      <KrzywaKapitalu wynik={r} odniesienie={b} napisy={n.krzywa} />
      <h2>{n.transakcje}</h2>
      {r.trades.length === 0 ? (
        <p data-testid="brak-transakcji">{n.brakTransakcji}</p>
      ) : (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label={n.listaTransakcji}>
          <Tabela data-testid="tabela-transakcji">
            <caption className="tylko-czytnik">{n.podpisTabeli}</caption>
            <thead>
              <tr>
                <th scope="col">{n.poczatek}</th>
                <th scope="col">{n.koniec}</th>
                <th scope="col" className="do-prawej">
                  {n.wynik}
                </th>
                <th scope="col">{n.powod}</th>
              </tr>
            </thead>
            <tbody>
              {r.trades.map((t) => (
                <tr key={t.entry_ts}>
                  <td>{czas(t.entry_ts, strefa, jf)}</td>
                  <td>{czas(t.exit_ts, strefa, jf)}</td>
                  <td
                    className={`do-prawej liczby ${t.trade_return > 0 ? "kierunek-wzrost" : t.trade_return < 0 ? "kierunek-spadek" : "kierunek-neutralny"}`}
                  >
                    {t.trade_return > 0 ? "+" : ""}
                    {procent(t.trade_return, 2, jf)}
                  </td>
                  <td>
                    {Object.hasOwn(n.powody, t.exit_reason)
                      ? n.powody[t.exit_reason as keyof typeof n.powody]
                      : t.exit_reason}
                  </td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      )}
      <section className="stos-maly" aria-label={n.uwagi}>
        {wynik.notes.map((uwaga) => (
          <KomunikatOstrzegawczy
            key={uwaga}
            rodzaj="podpowiedź"
            tekst={uwaga}
            napisy={napisy.komunikat}
          />
        ))}
        <KomunikatOstrzegawczy
          rodzaj="ostrzeżenie"
          tekst={n.uproszczenia}
          napisy={napisy.komunikat}
        />
      </section>
    </div>
  );
}
