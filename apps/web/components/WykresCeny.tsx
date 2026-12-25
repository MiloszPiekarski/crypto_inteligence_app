"use client";
import {
  CandlestickSeries,
  createChart,
  HistogramSeries,
  type IChartApi,
  LineSeries,
  LineStyle,
  TickMarkType,
  type UTCTimestamp,
} from "lightweight-charts";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { Tabela } from "@/components/kino/Tabela";
import { useStrefa } from "@/components/Strefa";
import { useBlisko } from "@/components/useBlisko";
import {
  cena,
  cenaZLiczby,
  czas,
  dzienDanych,
  etykietaOsi,
  liczba,
  nazwaStrefy,
} from "@/lib/format";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { Candle, IndicatorPoint, Timeframe } from "@/lib/typy";
import {
  brakujaceCzasy,
  KROK_MS,
  luki,
  type NazwaWskaznika,
  seriaWskaznika,
  swieceRosnaco,
} from "@/lib/wykresy";

const INTERWALY: Timeframe[] = ["1h", "4h", "1d"];
type Wskaznik = "ema" | "bb" | "rsi";
const WSKAZNIKI: { id: Wskaznik; nazwa: string }[] = [
  { id: "ema", nazwa: "EMA 20 i 50" },
  { id: "bb", nazwa: "Wstęgi Bollingera" },
  { id: "rsi", nazwa: "RSI 14" },
];

function sekundy(ms: number): UTCTimestamp {
  return (ms / 1000) as UTCTimestamp;
}

/** Czas świecy do opisu: świeca dzienna to dzień UTC (dane dzienne), krótsze świece to chwila
 * w strefie użytkownika (decyzja właściciela 08.12.2026). */
export function czasSwiecy(iso: string, interwal: Timeframe, strefa: string): string {
  return interwal === "1d" ? `${dzienDanych(iso)} (dzień UTC)` : czas(iso, strefa);
}

export function WykresCeny({
  symbol,
  interwal,
  swiece,
  wskazniki,
}: {
  symbol: string;
  interwal: Timeframe;
  swiece: Candle[];
  wskazniki: IndicatorPoint[] | null;
}) {
  const plotno = useRef<HTMLDivElement>(null);
  // wykres rysowany dopiero przy zbliżeniu do widoku (na telefonie leży daleko pod pierwszym ekranem)
  const blisko = useBlisko(plotno);
  const strefa = useStrefa();
  const [wlaczone, setWlaczone] = useState<Record<Wskaznik, boolean>>({
    ema: true,
    bb: false,
    rsi: true,
  });
  // Przełączenie wskaźnika przebudowuje wykres; na telefonie trwa to chwilę, więc przycisk
  // najpierw pokazuje stan „w toku” (aria-busy), a przebudowa rusza w następnej klatce
  // (uwaga właściciela 11.12.2026: „myślę, że coś się nie klika, mimo że kliknąłem”).
  const [czeka, setCzeka] = useState<Wskaznik | null>(null);
  const przelacz = (id: Wskaznik) => {
    setCzeka(id);
    window.setTimeout(() => setWlaczone((s) => ({ ...s, [id]: !s[id] })), 30);
  };
  const dane = useMemo(() => swieceRosnaco(swiece), [swiece]);
  const ostatniaTs = dane.at(-1)?.ts;
  const opisStrefy =
    interwal === "1d" || !ostatniaTs
      ? "dni w UTC"
      : `czas w strefie ${nazwaStrefy(ostatniaTs, strefa)}`;
  const przerwy = useMemo(() => luki(dane, KROK_MS[interwal]), [dane, interwal]);

  useEffect(() => {
    const el = plotno.current;
    if (!el || !blisko || dane.length === 0) {
      setCzeka(null);
      return;
    }
    const wykres: IChartApi = createChart(el, {
      autoSize: true,
      layout: {
        background: { color: kolor("tlo") },
        textColor: kolor("tekst-drugorzedny"),
        fontFamily: RODZINA,
        fontSize: 12,
        // znak z odnośnikiem wstrzykuje styl bez nonce (CSP) i jest odnośnikiem wewnątrz
        // obrazu (axe); atrybucja biblioteki jest tekstem w stopce
        attributionLogo: false,
        panes: { separatorColor: kolor("obramowanie") },
      },
      grid: {
        vertLines: { color: kolor("obramowanie") },
        horzLines: { color: kolor("obramowanie") },
      },
      rightPriceScale: { borderColor: kolor("wykres-os") },
      timeScale: {
        borderColor: kolor("wykres-os"),
        timeVisible: interwal !== "1d",
        // biblioteka nie ma opcji strefy: etykiety godzin formatujemy w strefie użytkownika,
        // dni świec dziennych zostają w UTC (domyślne etykiety, `null`)
        tickMarkFormatter: (t: unknown, typ: TickMarkType) =>
          interwal !== "1d" && typeof t === "number" && typ >= TickMarkType.DayOfMonth
            ? etykietaOsi(t * 1000, strefa)
            : null,
      },
      localization: {
        locale: "pl-PL",
        priceFormatter: (p: number) => cenaZLiczby(p),
        timeFormatter: (t: number) =>
          czasSwiecy(new Date(t * 1000).toISOString(), interwal, strefa),
      },
    });
    const puste = brakujaceCzasy(przerwy, KROK_MS[interwal]);
    const zPustymi = <T extends { time: UTCTimestamp }>(punkty: T[]) =>
      [...punkty, ...puste.map((t) => ({ time: sekundy(t) }))].sort((a, b) => a.time - b.time);

    // Luka w danych: szary pas na całą wysokość zamiast linii łączącej brzegi.
    if (puste.length > 0) {
      const pas = wykres.addSeries(HistogramSeries, {
        color: kolor("obramowanie"),
        priceScaleId: "luki",
        priceLineVisible: false,
        lastValueVisible: false,
      });
      wykres
        .priceScale("luki")
        .applyOptions({ scaleMargins: { top: 0, bottom: 0 }, visible: false });
      pas.setData(puste.map((t) => ({ time: sekundy(t), value: 1 })));
    }

    const swieczki = wykres.addSeries(CandlestickSeries, {
      upColor: kolor("wzrost"),
      borderUpColor: kolor("wzrost"),
      wickUpColor: kolor("wzrost"),
      // świeca spadkowa: sam obrys (kierunek także kształtem, nie tylko kolorem)
      downColor: kolor("tlo"),
      borderDownColor: kolor("spadek"),
      wickDownColor: kolor("spadek"),
    });
    swieczki.setData(
      zPustymi(
        dane.map((s) => ({
          time: sekundy(s.ts),
          open: s.open,
          high: s.high,
          low: s.low,
          close: s.close,
        })),
      ),
    );

    const linia = (nazwa: NazwaWskaznika, barwa: string, styl: LineStyle, panel = 0) => {
      if (!wskazniki) return;
      const seria = wykres.addSeries(
        LineSeries,
        {
          color: barwa,
          lineWidth: 2,
          lineStyle: styl,
          priceLineVisible: false,
          lastValueVisible: false,
        },
        panel,
      );
      seria.setData(
        seriaWskaznika(wskazniki, nazwa).map((p) =>
          p.wartosc === null ? { time: sekundy(p.ts) } : { time: sekundy(p.ts), value: p.wartosc },
        ),
      );
      return seria;
    };
    if (wlaczone.ema) {
      linia("ema_20", kolor("akcent"), LineStyle.Solid);
      linia("ema_50", kolor("ostrzezenie-tekst"), LineStyle.Dashed);
    }
    if (wlaczone.bb) {
      linia("bb_upper", kolor("wykres-os"), LineStyle.Dotted);
      linia("bb_middle", kolor("wykres-os"), LineStyle.Solid);
      linia("bb_lower", kolor("wykres-os"), LineStyle.Dotted);
    }
    if (wlaczone.rsi && wskazniki) {
      const rsi = linia("rsi_14", kolor("tekst"), LineStyle.Solid, 1);
      rsi?.createPriceLine({
        price: 70,
        color: kolor("wykres-os"),
        lineStyle: LineStyle.Dashed,
        lineWidth: 1,
        title: "70",
      });
      rsi?.createPriceLine({
        price: 30,
        color: kolor("wykres-os"),
        lineStyle: LineStyle.Dashed,
        lineWidth: 1,
        title: "30",
      });
      wykres.panes()[1]?.setHeight(110);
    }
    wykres.timeScale().fitContent();
    setCzeka(null);
    return () => wykres.remove();
  }, [blisko, dane, przerwy, wskazniki, wlaczone, interwal, strefa]);

  const ostatnie = [...dane].reverse().slice(0, 24);
  return (
    <section className="stos" aria-labelledby="wykres-tytul">
      <div className="rzad rzad--miedzy">
        <h2 id="wykres-tytul">Cena {symbol}/USDT</h2>
        <div className="rzad">
          <span className="drugorzedny" id="interwal-opis">
            Interwał świec
          </span>
          {INTERWALY.map((i) => (
            <Link
              key={i}
              href={i === "1h" ? "?" : `?interwal=${i}`}
              scroll={false}
              className="przycisk przycisk--maly"
              aria-current={i === interwal ? "true" : undefined}
              aria-describedby="interwal-opis"
            >
              {i}
            </Link>
          ))}
        </div>
      </div>
      <div className="rzad">
        <span className="drugorzedny">Wskaźniki</span>
        {WSKAZNIKI.map((w) => (
          <button
            key={w.id}
            type="button"
            className="przycisk przycisk--maly"
            aria-pressed={wlaczone[w.id]}
            aria-busy={czeka === w.id ? "true" : undefined}
            disabled={wskazniki === null}
            onClick={() => przelacz(w.id)}
          >
            {w.nazwa}
          </button>
        ))}
        {wskazniki === null ? (
          <span className="drugorzedny">wskaźniki chwilowo niedostępne</span>
        ) : null}
      </div>
      <div
        ref={plotno}
        className="wykres-ceny__plotno"
        role="img"
        aria-label={`Wykres świecowy ${symbol}/USDT, interwał ${interwal}, ${opisStrefy}. Te same dane są w tabeli „Pokaż dane” pod wykresem.`}
        data-testid="wykres-ceny"
      />
      <ul className="legenda" aria-label="Legenda wykresu">
        <li>
          <span className="kierunek-wzrost">▮</span> świeca wzrostowa (wypełniona)
        </li>
        <li>
          <span className="kierunek-spadek">▯</span> świeca spadkowa (sam obrys)
        </li>
        {wlaczone.ema && wskazniki ? (
          <>
            <li>
              <span className="legenda__probka" style={{ color: kolor("akcent") }} />
              EMA 20
            </li>
            <li>
              <span
                className="legenda__probka legenda__probka--przerywana"
                style={{ color: kolor("ostrzezenie-tekst") }}
              />
              EMA 50
            </li>
          </>
        ) : null}
        {wlaczone.bb && wskazniki ? (
          <li>
            <span className="legenda__probka" style={{ color: kolor("wykres-os") }} />
            wstęgi Bollingera (20, 2)
          </li>
        ) : null}
        {wlaczone.rsi && wskazniki ? <li>dolny panel: RSI 14 (linie 30 i 70)</li> : null}
      </ul>
      {przerwy.length > 0 ? (
        <ul className="lista drugorzedny" data-testid="luki">
          {przerwy.map((l) => (
            <li key={l.od}>
              brak danych {czasSwiecy(new Date(l.od).toISOString(), interwal, strefa)} –{" "}
              {czasSwiecy(new Date(l.do).toISOString(), interwal, strefa)} (szary pas na wykresie,
              brakujące świece: {l.brakuje})
            </li>
          ))}
        </ul>
      ) : null}
      <details>
        <summary className="przycisk przycisk--maly">Pokaż dane (ostatnie 24 świece)</summary>
        {/* biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1) */}
        <section className="przewijanie" tabIndex={0} aria-label="Tabela świec, przewijana">
          <Tabela>
            <caption className="tylko-czytnik">
              Ostatnie 24 świece {symbol}/USDT, interwał {interwal}
            </caption>
            <thead>
              <tr>
                <th scope="col">Czas</th>
                <th scope="col" className="do-prawej">
                  Otwarcie
                </th>
                <th scope="col" className="do-prawej">
                  Najwyższa
                </th>
                <th scope="col" className="do-prawej">
                  Najniższa
                </th>
                <th scope="col" className="do-prawej">
                  Cena końcowa
                </th>
              </tr>
            </thead>
            <tbody>
              {swiece.slice(0, 24).map((c) => (
                <tr key={c.ts}>
                  <th scope="row">{czasSwiecy(c.ts, interwal, strefa)}</th>
                  <td className="do-prawej liczby">{cena(c.open)}</td>
                  <td className="do-prawej liczby">{cena(c.high)}</td>
                  <td className="do-prawej liczby">{cena(c.low)}</td>
                  <td className="do-prawej liczby">{cena(c.close)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
        <p className="drugorzedny">
          Liczba świec na wykresie: {liczba(ostatnie.length === 0 ? 0 : dane.length, 0)}.
        </p>
      </details>
    </section>
  );
}
