"use client";
/**
 * Laboratorium w kinowym frontendzie: Stół reliefowy (wizja „Grań”). Nad formularzem testu
 * leży stół: teren z historii (przed testem zamknięcia dzienne, po teście kapitał
 * „kup i trzymaj”, który podąża za ceną), a po teście po terenie biegnie złota trasa strategii,
 * czyli jej krzywa kapitału po kosztach. Obie w tej samej skali: trasa pod terenem = strategia
 * gorsza niż „kup i trzymaj”. Formularz i wyniki to te same komponenty co w dotychczasowym
 * Laboratorium (walidacja, akcja serwera, wyniki bez zmian).
 */
import Link from "next/link";
import { useCallback, useMemo, useState } from "react";
import { type StanTestu, zapiszStrategie } from "@/app/laboratorium/actions";
import { FormularzKonta, Pole } from "@/components/FormularzKonta";
import { FormularzStrategii } from "@/components/FormularzStrategii";
import { type DaneSceny, useScena } from "@/components/kino/kontekst";
import { MiejsceSceny } from "@/components/kino/MiejsceSceny";
import { NaKontoPapierowe } from "@/components/NaKontoPapierowe";
import { useJezykFormatu } from "@/components/Strefa";
import { cenaZLiczby, dzienDanych } from "@/lib/format";
import { naReliefie, ukladReliefu, wygladz } from "@/lib/kino/uklad";
import type { Pola } from "@/lib/laboratorium";
import { type NapisyLaboratorium, wstaw, wstawElementy } from "@/lib/napisy";
import { nazwaStrategiiN } from "@/lib/nazwa-strategii";
import type { Asset, Backtest } from "@/lib/typy";

export type TerenStartowy = {
  symbol: string;
  zamkniecia: number[];
  od: string;
  do: string;
};

type Podpis = { tekst: string; x: number; y: number; rodzaj: "trasa" | "teren" | "os" };

/** Podpisy końców serii; gdy leżą zbyt blisko, rozsuwa je w pionie. */
function rozsun(a: Podpis, b: Podpis): void {
  const odstep = 0.07;
  if (Math.abs(a.y - b.y) >= odstep) return;
  const srodek = (a.y + b.y) / 2;
  const [gorny, dolny] = a.y <= b.y ? [a, b] : [b, a];
  gorny.y = srodek - odstep / 2;
  dolny.y = srodek + odstep / 2;
}

/** Warstwy w głębi stołu dla wersji bez WebGL (te same co w cząstkach, rzadziej). */
const GLEBIE_ZAPASU = [1, 0.8, 0.6, 0.4, 0.2];

function sciezka(seria: number[], u: ReturnType<typeof ukladReliefu>, d = 0): string {
  const k = seria.length;
  const s = d === 0 ? seria : wygladz(seria, Math.round(d * k * 0.05));
  return s
    .map((v, i) => {
      const [x, y] = naReliefie(k === 1 ? 0 : i / (k - 1), v, d, u);
      return `${i === 0 ? "M" : "L"}${(x * 1000).toFixed(1)} ${(y * 1000).toFixed(1)}`;
    })
    .join(" ");
}

export function StolReliefowy({
  aktywa,
  poczatkowe,
  teren,
  czasDanych,
  konto,
  napisy,
}: {
  aktywa: Asset[];
  napisy: NapisyLaboratorium;
  poczatkowe: Pola;
  teren: TerenStartowy | null;
  czasDanych: string | null;
  /** zapis wyniku na koncie: `null` = logowanie wyłączone na serwerze */
  konto: "zalogowany" | "niezalogowany" | null;
}) {
  const { webgl } = useScena();
  const t = napisy.stol;
  const jf = useJezykFormatu();
  const [wynik, setWynik] = useState<Backtest | null>(null);
  const naStan = useCallback((stan: StanTestu, trwa: boolean) => {
    if (trwa) return;
    // błąd albo walidacja: stół wraca do terenu z historii (bez starej trasy)
    setWynik(stan.rodzaj === "wynik" ? stan.wynik : null);
  }, []);

  const seria = useMemo(() => {
    if (wynik) {
      return {
        teren: wynik.benchmark.equity.map((p) => p.equity),
        trasa: wynik.result.equity.map((p) => p.equity),
      };
    }
    return teren && teren.zamkniecia.length >= 2 ? { teren: teren.zamkniecia, trasa: null } : null;
  }, [wynik, teren]);

  const dane = useMemo<DaneSceny>(
    () => ({ ryzyko: null, stozek: null, czasDanych, relief: seria }),
    [czasDanych, seria],
  );

  const u = useMemo(() => (seria ? ukladReliefu(seria.teren, seria.trasa) : null), [seria]);

  const podpisy = useMemo<Podpis[]>(() => {
    if (!seria || !u) return [];
    const koniecTerenu = naReliefie(1, seria.teren.at(-1) as number, 0, u);
    if (wynik && seria.trasa) {
      const koniecTrasy = naReliefie(1, seria.trasa.at(-1) as number, 0, u);
      const start = naReliefie(0, wynik.initial_capital, 0, u);
      const a: Podpis = {
        tekst: wstaw(t.podpisStrategia, {
          kwota: cenaZLiczby(wynik.result.final_capital, jf),
          q: wynik.quote,
        }),
        x: koniecTrasy[0],
        y: koniecTrasy[1],
        rodzaj: "trasa",
      };
      const b: Podpis = {
        tekst: wstaw(t.podpisKup, {
          kwota: cenaZLiczby(wynik.benchmark.final_capital, jf),
          q: wynik.quote,
        }),
        x: koniecTerenu[0],
        y: koniecTerenu[1],
        rodzaj: "teren",
      };
      rozsun(a, b);
      return [
        {
          tekst: wstaw(t.podpisStart, {
            kwota: cenaZLiczby(wynik.initial_capital, jf),
            q: wynik.quote,
          }),
          x: start[0],
          y: start[1],
          rodzaj: "os",
        },
        a,
        b,
      ];
    }
    if (teren) {
      return [
        {
          tekst: `${teren.symbol}: ${cenaZLiczby(teren.zamkniecia.at(-1) as number, jf)} USDT`,
          x: koniecTerenu[0],
          y: koniecTerenu[1],
          rodzaj: "teren",
        },
      ];
    }
    return [];
  }, [seria, u, wynik, teren, t, jf]);

  const od = wynik ? wynik.coverage.data_start : teren?.od;
  const do_ = wynik ? wynik.coverage.data_end : teren?.do;

  return (
    <>
      <section
        className="kino-panel kino-relief"
        data-kino-panel
        aria-labelledby="relief-tytul"
        data-testid="stol-reliefowy"
      >
        <div className="kino-relief__naglowek">
          <h2 id="relief-tytul">
            {wynik
              ? t.tytulWynik
              : teren
                ? wstaw(t.tytulCena, { symbol: teren.symbol })
                : t.tytulHistoria}
          </h2>
          <p className="drugorzedny" data-testid="relief-opis">
            {wynik
              ? wstaw(t.opisWynik, { symbol: wynik.asset.symbol })
              : teren
                ? wstaw(t.opisTeren, {
                    symbol: teren.symbol,
                    dni: String(teren.zamkniecia.length),
                  })
                : t.opisBrak}
          </p>
        </div>
        <div className="kino-relief__stol" data-kino-relief aria-hidden="true">
          {seria && u && webgl === false ? (
            <svg
              viewBox="0 0 1000 1000"
              preserveAspectRatio="none"
              className="kino-relief__zapas"
              aria-hidden="true"
            >
              {GLEBIE_ZAPASU.map((d) => (
                <path
                  key={d}
                  d={sciezka(seria.teren, u, d)}
                  className="kino-relief__linia-terenu"
                  opacity={0.9 - 0.75 * d}
                />
              ))}
              <path d={sciezka(seria.teren, u)} className="kino-relief__linia-terenu" />
              {seria.trasa ? (
                <path d={sciezka(seria.trasa, u)} className="kino-relief__linia-trasy" />
              ) : null}
            </svg>
          ) : null}
          {podpisy.map((p) => (
            <span
              // nowy tekst = nowy element: podpis pojawia się, gdy cząstki złożą wynik
              key={`${p.rodzaj}-${p.tekst}`}
              className={`kino-relief__podpis kino-relief__podpis--${p.rodzaj} liczby`}
              style={{ left: `${p.x * 100}%`, top: `${p.y * 100}%` }}
            >
              {p.tekst}
            </span>
          ))}
        </div>
        {od && do_ ? (
          <p className="kino-relief__daty liczby" aria-hidden="true">
            <span>{dzienDanych(od, jf)}</span>
            <span>{dzienDanych(do_, jf)}</span>
          </p>
        ) : null}
      </section>
      <div className="kino-panel kino-laboratorium" data-kino-panel>
        <FormularzStrategii
          aktywa={aktywa}
          poczatkowe={poczatkowe}
          naStan={naStan}
          napisy={napisy}
        />
        {wynik && konto === "zalogowany" ? (
          <>
            <FormularzKonta
              // nowy wynik = nowy formularz (bez komunikatu po poprzednim zapisie)
              key={JSON.stringify([wynik.strategy, wynik.costs])}
              akcja={zapiszStrategie}
              etykieta={t.zapisEtykieta}
              przycisk={t.zapisPrzycisk}
              testId="zapis-strategii"
            >
              <Pole
                formularz="zapis-strategii"
                nazwa="nazwa"
                etykieta={t.nazwaStrategii}
                autouzupelnianie="off"
                wartosc={`${wynik.asset.symbol}: ${nazwaStrategiiN(napisy.nazwyStrategii, wynik.strategy.type)}`}
                min={1}
                maks={80}
              />
              <input
                type="hidden"
                name="konfiguracja"
                value={JSON.stringify({ strategy: wynik.strategy, costs: wynik.costs })}
              />
            </FormularzKonta>
            <NaKontoPapierowe wynik={wynik} napisy={napisy} />
          </>
        ) : wynik && konto === "niezalogowany" ? (
          <p className="drugorzedny" data-stan="zapis-niezalogowany">
            {wstawElementy(t.zapisNiezalogowany, {
              link: <Link href="/konto">{t.logowanie}</Link>,
            })}
          </p>
        ) : null}
      </div>
      <MiejsceSceny miejsce="laboratorium" dane={dane} przebudowa={wynik ? "lot" : "cicha"} />
    </>
  );
}
