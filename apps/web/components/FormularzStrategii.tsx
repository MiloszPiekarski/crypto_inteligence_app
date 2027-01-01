"use client";
import { useActionState, useEffect, useRef, useState } from "react";
import { type StanTestu, uruchomTest } from "@/app/laboratorium/actions";
import { StanLadowania, StanPusty } from "@/components/Stany";
import { useStrefa } from "@/components/Strefa";
import { WynikiTestu } from "@/components/WynikiTestu";
import { type BledyPol, POCZATEK_DANYCH, type Pola } from "@/lib/laboratorium";
import { type NapisyLaboratorium, wstaw } from "@/lib/napisy";
import type { Asset } from "@/lib/typy";

/** Przykłady jednym kliknięciem: wypełniają formularz i od razu uruchamiają test; nazwy
 * w tej samej kolejności w słowniku (`laboratorium.formularz.przyklad`). */
const PRZYKLADY: {
  symbol: string;
  dni: number;
  zmiany: Partial<Pola>;
}[] = [
  {
    symbol: "BTC",
    dni: 365,
    zmiany: { strategia: "buy_and_hold" },
  },
  {
    symbol: "ETH",
    dni: 730,
    zmiany: { strategia: "ema_cross", emaSzybka: "20", emaWolna: "50", sl: "", tp: "" },
  },
  {
    symbol: "SOL",
    dni: 365,
    zmiany: { strategia: "ema_cross", emaSzybka: "12", emaWolna: "26", sl: "5", tp: "10" },
  },
];

function dzienWstecz(dzien: string, dni: number): string {
  const d = new Date(`${dzien}T00:00:00Z`);
  const od = new Date(d.getTime() - dni * 86_400_000).toISOString().slice(0, 10);
  if (od < POCZATEK_DANYCH) return POCZATEK_DANYCH;
  return od;
}

function Pole({
  nazwa,
  etykieta,
  bledy,
  ...rest
}: {
  nazwa: keyof Pola;
  etykieta: string;
  bledy: BledyPol;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  const blad = bledy[nazwa];
  return (
    <div className="pole-formularza">
      <label htmlFor={`pole-${nazwa}`}>{etykieta}</label>
      <input
        id={`pole-${nazwa}`}
        name={nazwa}
        className="pole"
        aria-invalid={blad ? true : undefined}
        aria-describedby={blad ? `blad-${nazwa}` : undefined}
        {...rest}
      />
      {blad ? (
        <p id={`blad-${nazwa}`} className="blad-pola">
          <span aria-hidden="true">⚠ </span>
          {blad}
        </p>
      ) : null}
    </div>
  );
}

export function FormularzStrategii({
  aktywa,
  poczatkowe,
  naStan,
  napisy,
}: {
  aktywa: Asset[];
  poczatkowe: Pola;
  napisy: NapisyLaboratorium;
  /** Opcjonalnie: powiadomienie o stanie testu (scena kinowa rysuje z wyniku Stół reliefowy).
   * Nie zmienia działania formularza. */
  naStan?: (stan: StanTestu, trwa: boolean) => void;
}) {
  const [stan, akcja, trwa] = useActionState<StanTestu, FormData>(uruchomTest, { rodzaj: "pusty" });
  const strefa = useStrefa();
  useEffect(() => naStan?.(stan, trwa), [naStan, stan, trwa]);
  const [pola, setPola] = useState<Pola>(poczatkowe);
  // Formularz po hydratacji: wysłanie wcześniej (bez JS) przeładowuje stronę z wartościami
  // domyślnymi i gubi wynik walidacji, więc przycisk czeka na hydratację, a testy na znacznik
  // (niestabilny test w CI #203, lekcja E12b).
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  // przykład: najpierw nowe pola w formularzu, potem wysłanie (po narysowaniu nowych wartości)
  const formularz = useRef<HTMLFormElement>(null);
  const [doWyslania, setDoWyslania] = useState(false);
  useEffect(() => {
    if (!doWyslania) return;
    setDoWyslania(false);
    formularz.current?.requestSubmit();
  }, [doWyslania]);
  const t = napisy.formularz;
  const przyklady = PRZYKLADY.flatMap((p, i) => {
    const a = aktywa.find((x) => x.symbol === p.symbol);
    return a ? [{ ...p, id: a.id, nazwa: t.przyklad[i] ?? p.symbol }] : [];
  });
  const bledy = stan.rodzaj === "bledy" ? stan.bledy : {};
  const ustaw =
    (nazwa: keyof Pola) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      setPola((p) => ({ ...p, [nazwa]: e.target.value }));
  const pole = (
    nazwa: keyof Pola,
    etykieta: string,
    rest: React.InputHTMLAttributes<HTMLInputElement> = {},
  ) => (
    <Pole
      nazwa={nazwa}
      etykieta={etykieta}
      bledy={bledy}
      value={pola[nazwa]}
      onChange={ustaw(nazwa)}
      {...rest}
    />
  );

  return (
    <div className="siatka">
      {przyklady.length > 0 ? (
        <div className="kol-12 stos-maly" data-testid="przyklady-strategii">
          <p>{t.przyklady}</p>
          <div className="przyklady">
            {przyklady.map((p) => (
              <button
                key={p.nazwa}
                type="button"
                className="przycisk"
                disabled={trwa || !gotowy}
                onClick={() => {
                  setPola((s) => ({
                    ...s,
                    ...p.zmiany,
                    aktywo: p.id,
                    od: dzienWstecz(s.do, p.dni),
                  }));
                  setDoWyslania(true);
                }}
              >
                {p.nazwa}
              </button>
            ))}
          </div>
        </div>
      ) : null}
      <form
        ref={formularz}
        action={akcja}
        className="formularz kol-4"
        noValidate
        data-testid="formularz-strategii"
        data-gotowy={gotowy ? "tak" : "nie"}
      >
        <div className="pole-formularza">
          <label htmlFor="pole-aktywo">{t.aktywo}</label>
          <select
            id="pole-aktywo"
            name="aktywo"
            className="pole"
            value={pola.aktywo}
            onChange={ustaw("aktywo")}
          >
            {aktywa.map((a) => (
              <option key={a.id} value={a.id}>
                {a.symbol} · {a.name}
              </option>
            ))}
          </select>
          {bledy.aktywo ? <p className="blad-pola">{bledy.aktywo}</p> : null}
        </div>
        <div className="pary-pol">
          {pole("od", t.od, { type: "date", min: "2023-01-01" })}
          {pole("do", t.do, { type: "date" })}
        </div>
        <p className="drugorzedny">{t.zakres}</p>
        <fieldset>
          <legend>{t.strategia}</legend>
          {napisy.strategie.map((s) => (
            <label key={s.id} className="opcja">
              <input
                type="radio"
                name="strategia"
                value={s.id}
                checked={pola.strategia === s.id}
                onChange={ustaw("strategia")}
              />
              <span>
                {s.nazwa} <span className="drugorzedny">({s.opis})</span>
              </span>
            </label>
          ))}
        </fieldset>
        {pola.strategia === "ema_cross" ? (
          <fieldset>
            <legend>{t.parametryEma}</legend>
            <div className="pary-pol">
              {pole("emaSzybka", t.emaSzybka, { inputMode: "numeric" })}
              {pole("emaWolna", t.emaWolna, { inputMode: "numeric" })}
              {pole("sl", t.sl, { inputMode: "decimal" })}
              {pole("tp", t.tp, { inputMode: "decimal" })}
            </div>
          </fieldset>
        ) : null}
        {pola.strategia === "assessment_threshold" ? (
          <fieldset>
            <legend>{t.progi}</legend>
            <div className="pary-pol">
              {pole("progStart", t.progStart, { inputMode: "decimal" })}
              {pole("progKoniec", t.progKoniec, { inputMode: "decimal" })}
            </div>
          </fieldset>
        ) : null}
        <fieldset>
          <legend>{t.koszty}</legend>
          <div className="pary-pol">
            {pole("prowizja", t.prowizja, { inputMode: "decimal" })}
            {pole("poslizg", t.poslizg, { inputMode: "decimal" })}
          </div>
        </fieldset>
        {/* przed hydratacją klik wysłałby formularz bez JS i wynik walidacji by przepadł */}
        <button type="submit" className="przycisk przycisk--glowny" disabled={trwa || !gotowy}>
          {trwa ? t.licze : t.uruchom}
        </button>
        {stan.rodzaj === "bledy" ? (
          <p role="alert" className="blad-pola">
            {wstaw(t.bledy, { ile: String(Object.keys(stan.bledy).length) })}
          </p>
        ) : null}
      </form>
      <section className="kol-8 stos" aria-label={t.sekcjaWyniku} aria-live="polite">
        {trwa ? (
          <StanLadowania wiersze={4} wysokosc={72} napis={napisy.ladowanie} />
        ) : stan.rodzaj === "wynik" ? (
          <WynikiTestu wynik={stan.wynik} strefa={strefa} napisy={napisy} />
        ) : stan.rodzaj === "blad" ? (
          <div className="stan stan--blad" role="alert" data-stan="blad">
            <span className="stan__ikona" aria-hidden="true">
              ⚠
            </span>
            <div className="stos-maly">
              <p className="stan__tytul">
                {t.bladTestu} <span data-z-api="">{stan.blad.title}</span>
              </p>
              {stan.blad.detail ? <p data-z-api="">{stan.blad.detail}</p> : null}
              {/* dopisek o zakresie danych tylko przy błędzie parametrów (422); przy 503
                  i limicie czasu sugerowałby złą przyczynę (drugi audyt E12b, U15) */}
              {stan.blad.status === 422 ? (
                <p data-testid="dopisek-zakres">{t.dopisekZakres}</p>
              ) : (
                <p data-testid="dopisek-ponow">{t.dopisekPonow}</p>
              )}
            </div>
          </div>
        ) : (
          <StanPusty tytul={t.pustyTytul}>
            <p>{t.pustyOpis}</p>
            <svg
              viewBox="0 0 320 80"
              className="przyklad-krzywej"
              role="img"
              aria-label={t.ilustracjaEtykieta}
            >
              <path d="M0 60 L40 52 L80 58 L120 40 L160 46 L200 28 L240 36 L280 18 L320 24" />
            </svg>
            <p className="drugorzedny">{t.ilustracja}</p>
          </StanPusty>
        )}
      </section>
    </div>
  );
}
