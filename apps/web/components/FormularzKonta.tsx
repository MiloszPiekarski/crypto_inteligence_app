"use client";
import { type ReactNode, useActionState, useEffect, useState } from "react";
import type { StanFormularza } from "@/app/konto/konto-akcje";

type Akcja = (poprzedni: StanFormularza, dane: FormData) => Promise<StanFormularza>;

/** Formularz „Moje konto”: akcja serwera z wynikiem przy formularzu (działa też bez JS:
 * zwykłe wysłanie formularza). Pola przychodzą z serwera jako `children`. */
export function FormularzKonta({
  akcja,
  etykieta,
  przycisk,
  glowny = false,
  niebezpieczny = false,
  testId,
  children,
}: {
  akcja: Akcja;
  etykieta: string;
  przycisk: string;
  glowny?: boolean;
  niebezpieczny?: boolean;
  testId?: string;
  children?: ReactNode;
}) {
  const [stan, wyslij, wTrakcie] = useActionState<StanFormularza, FormData>(akcja, {
    rodzaj: "pusty",
  });
  // Znacznik hydratacji (jak w Laboratorium, lekcja E12b): wysłanie przed hydratacją działa,
  // ale idzie bez JS przez pełne przeładowanie strony, więc wynik przy formularzu pojawia się
  // później; testy czekają na `data-gotowy="tak"` przed wpisywaniem. Przycisk zostaje aktywny,
  // bo formularze konta mają działać także bez JS.
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  const klasa = glowny
    ? "przycisk przycisk--glowny"
    : niebezpieczny
      ? "przycisk przycisk--niebezpieczny"
      : "przycisk";
  return (
    <form
      action={wyslij}
      className="formularz"
      aria-label={etykieta}
      data-testid={testId}
      data-gotowy={gotowy ? "tak" : "nie"}
    >
      {children}
      <button type="submit" className={klasa} disabled={wTrakcie}>
        {przycisk}
      </button>
      {stan.rodzaj === "ok" ? (
        <p className="stan stan--pusty" role="status" data-stan="ok">
          {stan.tekst}
        </p>
      ) : stan.rodzaj === "blad" ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {stan.tekst}
        </p>
      ) : null}
    </form>
  );
}

/** Pole formularza z etykietą (klasy panelu; scena nadaje wygląd). */
export function Pole({
  formularz,
  nazwa,
  etykieta,
  typ = "text",
  autouzupelnianie,
  wartosc,
  min,
  maks,
  opis,
}: {
  /** przedrostek identyfikatora (kilka formularzy na stronie) */
  formularz: string;
  nazwa: string;
  etykieta: string;
  typ?: "text" | "email" | "password";
  autouzupelnianie: string;
  wartosc?: string;
  min?: number;
  maks?: number;
  opis?: string;
}) {
  const id = `${formularz}-${nazwa}`;
  return (
    <div className="pole-formularza">
      <label htmlFor={id}>{etykieta}</label>
      <input
        id={id}
        name={nazwa}
        type={typ}
        className="pole"
        autoComplete={autouzupelnianie}
        defaultValue={wartosc}
        minLength={min}
        maxLength={maks}
        aria-describedby={opis ? `${id}-opis` : undefined}
        required
      />
      {opis ? (
        <p id={`${id}-opis`} className="drugorzedny">
          {opis}
        </p>
      ) : null}
    </div>
  );
}
