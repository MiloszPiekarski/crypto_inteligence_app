"use client";
import { useId, useMemo, useState } from "react";
import { useStrefa } from "@/components/Strefa";
import { useWykres } from "@/components/useWykres";
import { cenaZLiczby, czas, liczba, procent } from "@/lib/format";
import { stanNiepotwierdzony } from "@/lib/stanTestu";
import {
  pewneNaMiesiac,
  pewnePrognozy,
  prognozaFundingu,
  sprawdzenieSlowami,
  szansaDotkniecia,
  szansaSlowami,
  zastrzezenieStopu,
} from "@/lib/sygnaly";
import { kolor, RODZINA } from "@/lib/tokeny";
import type { FutureChart, TradeSignal } from "@/lib/typy";

type Poziom = { nazwa: string; cena: number };

/** Poziomy planu (cena sygnału, stop, cele) jako linie na wykresie. Bez szans dotknięcia
 * z symulacji: symulacja nie ma kierunku i liczy inny horyzont niż sygnał, więc jej liczby
 * przeczyłyby pewności planu (audyt 13.12.2026, ustalenie 5). */
function poziomy(s: TradeSignal | null): Poziom[] {
  if (!s) return [];
  return [
    { nazwa: "cena sygnału", cena: s.price },
    { nazwa: "stop", cena: s.stop },
    { nazwa: "cel", cena: s.target1 },
    { nazwa: "cel 2", cena: s.target2 },
  ];
}

function Wykres({ f, sygnal }: { f: FutureChart; sygnal: TradeSignal | null }) {
  const opcje = useMemo(() => {
    const x = f.steps;
    const q = (i: number) => f.quantiles[i]?.prices ?? [];
    const pasmo = (dol: number[], gora: number[], barwa: string, stos: string) => [
      {
        type: "line",
        stack: stos,
        data: x.map((h, i) => [h, dol[i]]),
        lineStyle: { opacity: 0 },
        symbol: "none",
        silent: true,
        tooltip: { show: false },
      },
      {
        type: "line",
        stack: stos,
        data: x.map((h, i) => [h, (gora[i] ?? 0) - (dol[i] ?? 0)]),
        lineStyle: { opacity: 0 },
        areaStyle: { color: barwa, opacity: 1 },
        symbol: "none",
        silent: true,
        tooltip: { show: false },
      },
    ];
    const sciezki = f.paths.map((p) => ({
      type: "line",
      data: x.map((h, i) => [h, p[i]]),
      symbol: "none",
      silent: true,
      tooltip: { show: false },
      lineStyle: { color: kolor("wykres-os"), width: 1, opacity: 0.25 },
    }));
    const linie = poziomy(sygnal).map((p) => ({
      yAxis: p.cena,
      name: p.nazwa,
      label: {
        formatter: `${p.nazwa} ${cenaZLiczby(p.cena)}`,
        color: kolor("tekst"),
        fontFamily: RODZINA,
        position: "insideEndTop",
      },
      lineStyle: {
        color:
          p.nazwa === "stop"
            ? kolor("spadek")
            : p.nazwa.startsWith("cel")
              ? kolor("wzrost")
              : kolor("akcent"),
        type: p.nazwa === "stop" ? "dashed" : "solid",
        width: 1.5,
      },
    }));
    return {
      aria: { enabled: false },
      grid: { left: 16, right: 24, top: 16, bottom: 32, containLabel: true },
      textStyle: { fontFamily: RODZINA, color: kolor("tekst-drugorzedny") },
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: unknown) => (typeof v === "number" ? cenaZLiczby(v) : ""),
      },
      xAxis: {
        type: "value",
        min: 0,
        max: f.horizon_hours,
        axisLine: { lineStyle: { color: kolor("wykres-os") } },
        axisLabel: { formatter: (v: number) => (v === 0 ? "teraz" : `+${liczba(v, 0)} h`) },
      },
      yAxis: {
        type: "value",
        scale: true,
        axisLabel: { formatter: (v: number) => cenaZLiczby(v) },
        splitLine: { lineStyle: { color: kolor("obramowanie") } },
      },
      series: [
        ...sciezki,
        ...pasmo(q(0), q(4), kolor("stozek-pasmo"), "zewnetrzne"),
        ...pasmo(q(1), q(3), kolor("stozek-pasmo-wewnetrzne"), "wewnetrzne"),
        {
          type: "line",
          name: "środek",
          data: x.map((h, i) => [h, q(2)[i]]),
          symbol: "none",
          lineStyle: { color: kolor("stozek-mediana"), width: 2 },
          markLine: linie.length ? { symbol: "none", silent: true, data: linie } : undefined,
        },
      ],
    };
  }, [f, sygnal]);
  const ref = useWykres(opcje);
  return (
    <div
      ref={ref}
      className="wykres"
      style={{ height: "clamp(300px, 50vh, 640px)" }}
      role="img"
      aria-label={`Możliwe ścieżki ceny ${f.asset} na ${f.horizon_hours} godzin. Liczby są opisane pod wykresem.`}
      data-testid="przyszlosc-wykres"
    />
  );
}

/** Kalkulator stopu: szansa, że sam szum rynku dotknie stopu w horyzoncie wykresu. */
function Kalkulator({ f }: { f: FutureChart }) {
  const id = useId();
  const [stop, setStop] = useState("3");
  const ruch = Number(stop.replace(",", ".")) / 100;
  const ok = Number.isFinite(ruch) && ruch > 0 && ruch < 1;
  const stan = stanNiepotwierdzony(f);
  const dol = ok && !stan ? szansaDotkniecia(f.touch, ruch, "down") : null;
  const gora = ok && !stan ? szansaDotkniecia(f.touch, ruch, "up") : null;
  return (
    <div className="stos" data-testid="kalkulator-stopu">
      <h3 className="etykieta-karty">Kalkulator stopu</h3>
      <div className="pole-formularza">
        <label htmlFor={id}>Stop w procentach od obecnej ceny</label>
        <input
          id={id}
          className="pole"
          inputMode="decimal"
          value={stop}
          onChange={(e) => setStop(e.target.value)}
          aria-describedby={`${id}-wynik`}
        />
      </div>
      <p className="drugorzedny">
        Kalkulator mierzy zwykły szum ceny, a nie kierunek: to nie jest sygnał ani prognoza.
      </p>
      <p id={`${id}-wynik`} aria-live="polite" data-testid="kalkulator-wynik">
        {stan ? (
          stan.szanse
        ) : dol && gora ? (
          <>
            Przez {f.horizon_hours} h sam zwykły ruch ceny dotknie stopu {procent(ruch)} poniżej
            ceny z szansą <strong>{szansaSlowami(dol)}</strong>, a stopu {procent(ruch)} powyżej
            (pozycja krótka) z szansą <strong>{szansaSlowami(gora)}</strong>. Stop bliżej niż ten
            szum wybije pozycję przypadkiem. {zastrzezenieStopu(f.checked, f.recalibrated)}
          </>
        ) : (
          "Wpisz liczbę większą od 0 i mniejszą od 100."
        )}
      </p>
    </div>
  );
}

/**
 * „Możliwe ścieżki ceny” (E19b, S3): stożek kwantyli i 100 przykładowych ścieżek z API
 * (`GET /v1/assets/{id}/future`, 24 h albo 7 dni), linie planu z szansą dotknięcia i kalkulator
 * stopu. Przełącznik horyzontu bez nowych animacji (zasada spójności 8).
 */
export function WykresPrzyszlosci({
  dzien,
  tydzien,
  sygnal,
}: {
  dzien: FutureChart | null;
  tydzien: FutureChart | null;
  sygnal: TradeSignal | null;
}) {
  const strefa = useStrefa();
  const [horyzont, setHoryzont] = useState<"24h" | "7d">(dzien ? "24h" : "7d");
  const f = horyzont === "24h" ? dzien : tydzien;
  if (!f) return null;
  const q = f.quantiles;
  const koniec = (i: number) => q[i]?.prices.at(-1) ?? Number.NaN;
  return (
    <div className="stos" data-testid="przyszlosc">
      <fieldset className="rzad grupa" data-testid="przyszlosc-horyzont">
        <legend className="tylko-czytnik">Horyzont wykresu</legend>
        {(
          [
            ["24h", "24 godziny", dzien],
            ["7d", "7 dni", tydzien],
          ] as const
        ).map(([klucz, podpis, dane]) =>
          dane ? (
            <button
              key={klucz}
              type="button"
              className="przycisk"
              aria-pressed={horyzont === klucz}
              onClick={() => setHoryzont(klucz)}
            >
              {podpis}
            </button>
          ) : null,
        )}
      </fieldset>
      <p className="drugorzedny" data-testid="przyszlosc-pewne-od">
        Prognozy liczone od {czas(f.as_of, strefa)} (zamknięcie ostatniej świecy 1 h); „ani razu”
        sprawdzamy na dołkach i szczytach świec 1 h ceny referencyjnej (mediana giełd, jak na
        wykresie), także krótkich knotach.
      </p>
      <ul className="stos-maly" data-testid="przyszlosc-pewne">
        {pewnePrognozy(f.confident, f.asset, f.horizon_hours, "USDT", strefa).map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
      {f.confident.month ? (
        <>
          <p className="drugorzedny">Na 30 dni:</p>
          <ul className="stos-maly" data-testid="przyszlosc-miesiac">
            {pewneNaMiesiac(f.confident.month, f.asset).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="drugorzedny">Funding (kontrakt wieczysty):</p>
      <ul className="stos-maly" data-testid="przyszlosc-funding">
        {prognozaFundingu(f.funding, f.asset, strefa).map((t) => (
          <li key={t}>{t}</li>
        ))}
      </ul>
      <Wykres f={f} sygnal={sygnal} />
      <p data-testid="przyszlosc-opis">
        {/* S27c: pasmo z mapy kalibracji (w teście ok. 90%); S27e: w stanie rynku bez
            potwierdzenia pokrycie zmierzone w tym stanie zamiast „90%” */}
        Za {f.horizon_hours === 24 ? "24 godziny" : "7 dni"} cena {f.asset}{" "}
        {stanNiepotwierdzony(f)?.pasmo ??
          (f.recalibrated ? "w paśmie 90% (skalibrowanym)" : "w 9 na 10 symulacji")}{" "}
        mieściła się między <span className="liczby">{cenaZLiczby(koniec(0))}</span> a{" "}
        <span className="liczby">{cenaZLiczby(koniec(4))}</span> USDT
        {/* recenzja W5: pasma 50% w stanie niepotwierdzonym nie podajemy (np. 39,8% w trendzie) */}
        {stanNiepotwierdzony(f)?.polowa === false ? (
          ""
        ) : (
          <>
            , a w połowie między <span className="liczby">{cenaZLiczby(koniec(1))}</span> a{" "}
            <span className="liczby">{cenaZLiczby(koniec(3))}</span> USDT
          </>
        )}{" "}
        (start: cena {cenaZLiczby(f.price)} z {czas(f.as_of, strefa)}). {f.note}
      </p>
      <p className="drugorzedny" data-testid="przyszlosc-sprawdzenie">
        {sprawdzenieSlowami(f.checked, f.horizon_hours)}
      </p>
      {sygnal ? (
        <p className="drugorzedny" data-testid="przyszlosc-poziomy">
          Linie planu (
          {poziomy(sygnal)
            .map((p) => `${p.nazwa} ${cenaZLiczby(p.cena)}`)
            .join(", ")}
          ) pokazują, gdzie leżą poziomy na tle zwykłych wahań. Szansę planu podaje karta „Plan
          transakcji”; symulacja nie zna kierunku, więc nie liczymy z niej szans celu ani stopu.
        </p>
      ) : null}
      <Kalkulator f={f} />
    </div>
  );
}
