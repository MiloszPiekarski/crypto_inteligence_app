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
import { useStrefa } from "@/components/Strefa";
import { WynikiTestu } from "@/components/WynikiTestu";
import { MAKS_ZDANIA, opisOkresuPominietego } from "@/lib/ai";
import { dzienDanych, liczba, procent } from "@/lib/format";
import { NAZWA_STRATEGII } from "@/lib/laboratorium";
import type { Asset, BacktestRequest, StrategyDraftAnswer } from "@/lib/typy";

/** Etykiety pól konfiguracji (ścieżki jak w `defaults` i `invalid_fields` z API). */
export const POLA: Record<string, string> = {
  asset_id: "aktywo",
  start: "początek okresu",
  end: "koniec okresu",
  period: "okres",
  initial_capital: "kapitał początkowy",
  "strategy.fast": "szybka EMA",
  "strategy.slow": "wolna EMA",
  "strategy.stop_loss": "stop loss",
  "strategy.take_profit": "take profit",
  "strategy.enter_above": "próg wejścia",
  "strategy.exit_below": "próg wyjścia",
  "costs.taker_fee": "prowizja",
  "costs.slippage": "poślizg",
};

export function etykietaPola(sciezka: string): string {
  return POLA[sciezka] ?? sciezka;
}

/** Wiersze podglądu konfiguracji (etykieta, wartość) w kolejności formularza. */
export function wierszePodgladu(z: BacktestRequest, aktywa: Asset[]): [string, string][] {
  const s = z.strategy;
  const symbol = aktywa.find((a) => a.id === z.asset_id)?.symbol ?? "aktywo spoza listy";
  const wiersze: [string, string][] = [
    ["Aktywo", symbol],
    ["Okres", `${dzienDanych(z.start)} – ${dzienDanych(z.end)} (dni UTC)`],
    ["Strategia", NAZWA_STRATEGII[s.type]],
  ];
  if (s.type === "ema_cross") {
    wiersze.push(["EMA szybka / wolna", `${s.fast ?? 12} / ${s.slow ?? 26} świec 1 h`]);
    wiersze.push(["Stop loss", s.stop_loss == null ? "brak" : procent(s.stop_loss, 2)]);
    wiersze.push(["Take profit", s.take_profit == null ? "brak" : procent(s.take_profit, 2)]);
  }
  if (s.type === "assessment_threshold") {
    wiersze.push(["Próg wejścia (szansa wzrostu)", procent(s.enter_above ?? 0.55, 1)]);
    wiersze.push(["Próg wyjścia", procent(s.exit_below ?? 0.5, 1)]);
  }
  wiersze.push(["Kapitał początkowy", `${liczba(z.initial_capital ?? 10_000, 2, true)} USDT`]);
  wiersze.push(["Prowizja", procent(z.costs?.taker_fee ?? 0.001, 3)]);
  wiersze.push(["Poślizg", procent(z.costs?.slippage ?? 0.0005, 3)]);
  return wiersze;
}

function Podglad({ szkic, aktywa }: { szkic: StrategyDraftAnswer; aktywa: Asset[] }) {
  const [stan, akcja, trwa] = useActionState<StanSzkicu, FormData>(uruchomSzkic, {
    rodzaj: "pusty",
  });
  const strefa = useStrefa();
  if (szkic.status !== "ready" || szkic.request === null) {
    return (
      <div
        className={`komunikat ${szkic.status === "unavailable" ? "komunikat--ostrzezenie" : "komunikat--podpowiedz"} stos-maly`}
        data-testid="szkic-bez-podgladu"
        data-status={szkic.status}
      >
        <p>{szkic.message ?? "Opis nie dał konfiguracji testu."}</p>
        {szkic.invalid_fields.length > 0 ? (
          <p>Poza zakresem: {szkic.invalid_fields.map(etykietaPola).join(", ")}.</p>
        ) : null}
        <p className="drugorzedny">{szkic.note}</p>
      </div>
    );
  }
  const zadanie = szkic.request;
  return (
    <div className="stos" data-testid="podglad-szkicu">
      <h3>Podgląd konfiguracji</h3>
      <dl className="fakty">
        {wierszePodgladu(zadanie, aktywa).map(([e, w]) => (
          <div key={e}>
            <dt>{e}</dt>
            <dd>{w}</dd>
          </div>
        ))}
      </dl>
      {szkic.defaults.length > 0 ? (
        <p className="drugorzedny" data-testid="wartosci-domyslne">
          Wartości domyślne (opis ich nie podaje): {szkic.defaults.map(etykietaPola).join(", ")}.
        </p>
      ) : null}
      {szkic.period_skipped ? (
        <p className="drugorzedny" data-testid="okres-pominiety">
          {opisOkresuPominietego(szkic.period_skipped)}
        </p>
      ) : null}
      <p className="drugorzedny">{szkic.note}</p>
      {stan.rodzaj === "wynik" ? null : (
        <form action={akcja} className="stos-maly">
          <input type="hidden" name="konfiguracja" value={JSON.stringify(zadanie)} />
          <p>Test jeszcze nie ruszył: konfiguracja czeka na potwierdzenie.</p>
          <div>
            <button type="submit" className="przycisk przycisk--glowny" disabled={trwa}>
              {trwa ? "Trwa test…" : "Uruchom test z tą konfiguracją"}
            </button>
          </div>
        </form>
      )}
      {stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {stan.blad.title}
          {stan.blad.detail ? `: ${stan.blad.detail}` : ""}
        </p>
      ) : null}
      {trwa ? <StanLadowania /> : null}
      {stan.rodzaj === "wynik" ? (
        <>
          <WynikiTestu wynik={stan.wynik} strefa={strefa} />
          <NaKontoPapierowe wynik={stan.wynik} miejsce="generator" />
        </>
      ) : null}
    </div>
  );
}

export function GeneratorStrategii({ aktywa }: { aktywa: Asset[] }) {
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
          <label htmlFor="zdanie">Opis strategii jednym zdaniem</label>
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
            Przykład: „EMA 20 i 50 na ETH przez ostatni rok, stop loss 5%”. Model językowy zamienia
            opis na konfigurację testu; liczby są sprawdzane ze zdaniem.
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
            {trwa ? "Trwa opis…" : "Pokaż konfigurację"}
          </button>
        </div>
      </form>
      {stan.rodzaj === "limit" ? (
        <p className="stan stan--blad" role="alert" data-stan="limit">
          {opisLimitu(stan.blad.ponowZa, "opis")}
        </p>
      ) : stan.rodzaj === "bez-sesji" ? (
        <p className="stan stan--blad" role="alert" data-stan="bez-sesji">
          Sesja wygasła. <a href="/konto">Zaloguj się ponownie</a>, żeby opisać strategię.
        </p>
      ) : stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {stan.blad.title}
          {stan.blad.detail ? `: ${stan.blad.detail}` : ""}
        </p>
      ) : null}
      {trwa ? <StanLadowania wiersze={2} /> : null}
      {stan.rodzaj === "szkic" ? (
        <Podglad key={stan.zdanie} szkic={stan.szkic} aktywa={aktywa} />
      ) : null}
    </div>
  );
}
