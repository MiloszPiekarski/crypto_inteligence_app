"use client";
import { useActionState, useEffect, useState } from "react";
import {
  opiszSlowami,
  type StanGeneratora,
  type StanSzkicu,
  uruchomSzkic,
} from "@/app/laboratorium/actions";
import { opisLimitu } from "@/components/Czat";
import { NaKontoPapierowe } from "@/components/NaKontoPapierowe";
import { StanLadowania } from "@/components/Stany";
import { useJezykFormatu, useStrefa } from "@/components/Strefa";
import { WynikiTestu } from "@/components/WynikiTestu";
import { MAKS_ZDANIA } from "@/lib/ai";
import { dzienDanych, type JezykFormatu, liczba, procent } from "@/lib/format";
import { type NapisyLaboratorium, wstaw, wstawElementy } from "@/lib/napisy";
import { nazwaStrategiiN } from "@/lib/nazwa-strategii";
import type { Asset, BacktestRequest, StrategyDraftAnswer } from "@/lib/typy";

type NapisyGeneratora = NapisyLaboratorium["generator"];

/** Etykieta pola konfiguracji (ścieżki jak w `defaults` i `invalid_fields` z API, np.
 * `strategy.fast`; w słowniku kropka jest podkreślnikiem, bo klucze next-intl nie mają kropek). */
export function etykietaPola(sciezka: string, pola: NapisyGeneratora["pola"]): string {
  const klucz = sciezka.replaceAll(".", "_");
  // ścieżka przychodzi z API: tylko własne klucze słownika (nie `toString` z prototypu)
  return Object.hasOwn(pola, klucz) ? pola[klucz as keyof typeof pola] : sciezka;
}

/** Wiersze podglądu konfiguracji (etykieta, wartość) w kolejności formularza. */
export function wierszePodgladu(
  z: BacktestRequest,
  aktywa: Asset[],
  napisy: Pick<NapisyLaboratorium, "generator" | "nazwyStrategii">,
  jf: JezykFormatu = "pl",
): [string, string][] {
  const w = napisy.generator.wiersze;
  const s = z.strategy;
  const symbol = aktywa.find((a) => a.id === z.asset_id)?.symbol ?? w.spozaListy;
  const wiersze: [string, string][] = [
    [w.aktywo, symbol],
    [w.okres, wstaw(w.okresWartosc, { od: dzienDanych(z.start, jf), do: dzienDanych(z.end, jf) })],
    [w.strategia, nazwaStrategiiN(napisy.nazwyStrategii, s.type)],
  ];
  if (s.type === "ema_cross") {
    wiersze.push([
      w.ema,
      wstaw(w.emaWartosc, { szybka: String(s.fast ?? 12), wolna: String(s.slow ?? 26) }),
    ]);
    wiersze.push([w.sl, s.stop_loss == null ? w.brak : procent(s.stop_loss, 2, jf)]);
    wiersze.push([w.tp, s.take_profit == null ? w.brak : procent(s.take_profit, 2, jf)]);
  }
  if (s.type === "assessment_threshold") {
    wiersze.push([w.progWejscia, procent(s.enter_above ?? 0.55, 1, jf)]);
    wiersze.push([w.progWyjscia, procent(s.exit_below ?? 0.5, 1, jf)]);
  }
  wiersze.push([w.kapital, `${liczba(z.initial_capital ?? 10_000, 2, true, jf)} USDT`]);
  wiersze.push([w.prowizja, procent(z.costs?.taker_fee ?? 0.001, 3, jf)]);
  wiersze.push([w.poslizg, procent(z.costs?.slippage ?? 0.0005, 3, jf)]);
  return wiersze;
}

function Podglad({
  szkic,
  aktywa,
  napisy,
}: {
  szkic: StrategyDraftAnswer;
  aktywa: Asset[];
  napisy: NapisyLaboratorium;
}) {
  const g = napisy.generator;
  const pola = (sciezki: string[]) => sciezki.map((p) => etykietaPola(p, g.pola)).join(", ");
  const [stan, akcja, trwa] = useActionState<StanSzkicu, FormData>(uruchomSzkic, {
    rodzaj: "pusty",
  });
  const strefa = useStrefa();
  const jf = useJezykFormatu();
  if (szkic.status !== "ready" || szkic.request === null) {
    return (
      <div
        className={`komunikat ${szkic.status === "unavailable" ? "komunikat--ostrzezenie" : "komunikat--podpowiedz"} stos-maly`}
        data-testid="szkic-bez-podgladu"
        data-status={szkic.status}
      >
        {szkic.message != null ? <p data-z-api="">{szkic.message}</p> : <p>{g.bezKonfiguracji}</p>}
        {szkic.invalid_fields.length > 0 ? (
          <p>{wstaw(g.pozaZakresem, { pola: pola(szkic.invalid_fields) })}</p>
        ) : null}
        <p className="drugorzedny" data-z-api="">
          {szkic.note}
        </p>
      </div>
    );
  }
  const zadanie = szkic.request;
  return (
    <div className="stos" data-testid="podglad-szkicu">
      <h3>{g.podglad}</h3>
      <dl className="fakty">
        {wierszePodgladu(zadanie, aktywa, napisy, jf).map(([e, w]) => (
          <div key={e}>
            <dt>{e}</dt>
            <dd>{w}</dd>
          </div>
        ))}
      </dl>
      {szkic.defaults.length > 0 ? (
        <p className="drugorzedny" data-testid="wartosci-domyslne">
          {wstaw(g.domyslne, { pola: pola(szkic.defaults) })}
        </p>
      ) : null}
      {szkic.period_skipped ? (
        <p className="drugorzedny" data-testid="okres-pominiety">
          {wstaw(g.okresPominiety, { okres: szkic.period_skipped, okresy: g.okresy })}
        </p>
      ) : null}
      <p className="drugorzedny" data-z-api="">
        {szkic.note}
      </p>
      {stan.rodzaj === "wynik" ? null : (
        <form action={akcja} className="stos-maly">
          <input type="hidden" name="konfiguracja" value={JSON.stringify(zadanie)} />
          <p>{g.czeka}</p>
          <div>
            <button type="submit" className="przycisk przycisk--glowny" disabled={trwa}>
              {trwa ? g.trwaTest : g.uruchom}
            </button>
          </div>
        </form>
      )}
      {stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          <span data-z-api="">{stan.blad.title}</span>
          {stan.blad.detail ? (
            <>
              : <span data-z-api="">{stan.blad.detail}</span>
            </>
          ) : null}
        </p>
      ) : null}
      {trwa ? <StanLadowania napis={napisy.ladowanie} /> : null}
      {stan.rodzaj === "wynik" ? (
        <>
          <WynikiTestu wynik={stan.wynik} strefa={strefa} napisy={napisy} />
          <NaKontoPapierowe wynik={stan.wynik} miejsce="generator" napisy={napisy} />
        </>
      ) : null}
    </div>
  );
}

export function GeneratorStrategii({
  aktywa,
  napisy,
}: {
  aktywa: Asset[];
  napisy: NapisyLaboratorium;
}) {
  const g = napisy.generator;
  const [stan, akcja, trwa] = useActionState<StanGeneratora, FormData>(opiszSlowami, {
    rodzaj: "pusty",
  });
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  return (
    <div className="stos">
      <form
        action={akcja}
        className="formularz"
        data-testid="formularz-generatora"
        data-gotowy={gotowy ? "tak" : "nie"}
      >
        <div className="pole-formularza">
          <label htmlFor="zdanie">{g.opisPola}</label>
          <textarea
            id="zdanie"
            name="zdanie"
            className="pole"
            rows={2}
            maxLength={MAKS_ZDANIA}
            required
            aria-describedby="zdanie-podpowiedz"
            aria-invalid={stan.rodzaj === "zdanie" ? true : undefined}
          />
          <p id="zdanie-podpowiedz" className="drugorzedny">
            {g.podpowiedz}
          </p>
          {stan.rodzaj === "zdanie" ? (
            <p className="blad-pola" role="alert">
              <span aria-hidden="true">⚠ </span>
              {stan.tekst}
            </p>
          ) : null}
        </div>
        <div>
          <button type="submit" className="przycisk" disabled={trwa || !gotowy}>
            {trwa ? g.trwa : g.pokaz}
          </button>
        </div>
      </form>
      {stan.rodzaj === "limit" ? (
        <p className="stan stan--blad" role="alert" data-stan="limit">
          {opisLimitu(stan.blad.ponowZa, "opis", g.limit)}
        </p>
      ) : stan.rodzaj === "bez-sesji" ? (
        <p className="stan stan--blad" role="alert" data-stan="bez-sesji">
          {wstawElementy(g.sesja, { link: <a href="/konto">{g.zalogujPonownie}</a> })}
        </p>
      ) : stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          <span data-z-api="">{stan.blad.title}</span>
          {stan.blad.detail ? (
            <>
              : <span data-z-api="">{stan.blad.detail}</span>
            </>
          ) : null}
        </p>
      ) : null}
      {trwa ? <StanLadowania wiersze={2} napis={napisy.ladowanie} /> : null}
      {stan.rodzaj === "szkic" ? (
        <Podglad key={stan.zdanie} szkic={stan.szkic} aktywa={aktywa} napisy={napisy} />
      ) : null}
    </div>
  );
}
