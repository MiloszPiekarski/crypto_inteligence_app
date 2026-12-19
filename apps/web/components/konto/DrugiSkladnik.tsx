"use client";
import { startAuthentication, startRegistration } from "@simplewebauthn/browser";
import { useActionState, useEffect, useState, useTransition } from "react";
import {
  anulujPasskey,
  opcjeLogowaniaPasskey,
  opcjeNowegoPasskey,
  potwierdzTotp,
  type StanDrugiegoSkladnika,
  wlaczTotp,
  zalogujPasskey,
  zapiszPasskey,
} from "@/app/konto/drugi-skladnik-akcje";

/** Włączenie TOTP w dwóch krokach (pełny E6, E6-1): klucz do aplikacji uwierzytelniającej
 * i kody zapasowe, potem kod z aplikacji. Klasy panelu, bez własnych kolorów
 * (`docs/frontend-kinowy/spojnosc.md`). */
export function WlaczenieTotp({ haslo }: { haslo: boolean }) {
  const [stan, wlacz, wTrakcie] = useActionState<StanDrugiegoSkladnika, FormData>(wlaczTotp, {
    rodzaj: "pusty",
  });
  const [potwierdzenie, potwierdz, wTrakcie2] = useActionState<StanDrugiegoSkladnika, FormData>(
    potwierdzTotp,
    { rodzaj: "pusty" },
  );
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  if (potwierdzenie.rodzaj === "ok") {
    return (
      <p className="stan stan--pusty" role="status" data-stan="ok">
        {potwierdzenie.tekst}
      </p>
    );
  }
  if (stan.rodzaj !== "konfiguracja") {
    return (
      <form
        action={wlacz}
        className="formularz"
        aria-label="Włączenie weryfikacji dwuetapowej"
        data-testid="totp-wlacz"
        data-gotowy={gotowy ? "tak" : "nie"}
      >
        {haslo ? (
          <div className="pole-formularza">
            <label htmlFor="totp-haslo">Hasło</label>
            <input
              id="totp-haslo"
              name="haslo"
              type="password"
              className="pole"
              autoComplete="current-password"
              maxLength={200}
              required
            />
          </div>
        ) : null}
        <button type="submit" className="przycisk przycisk--glowny" disabled={wTrakcie}>
          Włącz weryfikację dwuetapową
        </button>
        {stan.rodzaj === "blad" ? (
          <p className="stan stan--blad" role="alert" data-stan="blad">
            {stan.tekst}
          </p>
        ) : null}
      </form>
    );
  }
  return (
    <div className="stos-maly" data-testid="totp-konfiguracja">
      <p>
        Dodaj konto w aplikacji uwierzytelniającej (np. Aegis, Google Authenticator), wpisując klucz
        ręcznie:
      </p>
      <p>
        <code data-testid="totp-sekret">{stan.sekret}</code>
      </p>
      <p className="drugorzedny">
        Kody zapasowe (każdy działa raz, gdy telefon zginie). Zapisz je teraz, później nie będą
        pokazane:
      </p>
      <ul className="lista-kart" data-testid="totp-kody">
        {stan.kodyZapasowe.map((k) => (
          <li key={k}>
            <code>{k}</code>
          </li>
        ))}
      </ul>
      <form
        action={potwierdz}
        className="formularz"
        aria-label="Potwierdzenie kodu z aplikacji"
        data-testid="totp-potwierdz"
      >
        <div className="pole-formularza">
          <label htmlFor="totp-kod">Kod z aplikacji (6 cyfr)</label>
          <input
            id="totp-kod"
            name="kod"
            className="pole"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            required
          />
        </div>
        <button type="submit" className="przycisk przycisk--glowny" disabled={wTrakcie2}>
          Potwierdź i włącz
        </button>
        {potwierdzenie.rodzaj === "blad" ? (
          <p className="stan stan--blad" role="alert" data-stan="blad">
            {potwierdzenie.tekst}
          </p>
        ) : null}
      </form>
    </div>
  );
}

/** Dodanie passkey (E6-2): ceremonia WebAuthn w przeglądarce, opcje i weryfikacja w akcjach
 * serwera panelu. Przed ceremonią ponowne potwierdzenie (recenzja 02 C, R3): hasło konta, a na
 * koncie bez hasła z włączonym TOTP kod z aplikacji (rodzaj sprawdza też serwer). */
export function NowyPasskey({ haslo, totp }: { haslo: boolean; totp: boolean }) {
  const [stan, setStan] = useState<{ rodzaj: "ok" | "blad"; tekst: string } | null>(null);
  const [wTrakcie, start] = useTransition();
  const [nazwa, setNazwa] = useState("");
  const [potwierdzenie, setPotwierdzenie] = useState("");
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  const pole = haslo ? "haslo" : totp ? "kod" : null;
  const dodaj = () =>
    start(async () => {
      const opcje = await opcjeNowegoPasskey(pole ? { [pole]: potwierdzenie } : {});
      if ("blad" in opcje) {
        setStan({ rodzaj: "blad", tekst: opcje.blad });
        return;
      }
      setPotwierdzenie("");
      try {
        const odpowiedz = await startRegistration({
          optionsJSON: opcje.opcje,
        });
        const wynik = await zapiszPasskey(odpowiedz, nazwa.trim());
        if ("blad" in wynik) await anulujPasskey();
        setStan(
          "blad" in wynik
            ? { rodzaj: "blad", tekst: wynik.blad }
            : { rodzaj: "ok", tekst: "Klucz dodany." },
        );
      } catch {
        // wyzwanie rejestracji nie zostaje ważne po przerwaniu (recenzja audytu panelu, R2)
        await anulujPasskey().catch(() => undefined);
        setStan({ rodzaj: "blad", tekst: "Dodanie klucza przerwane albo nieobsługiwane." });
      }
    });
  return (
    <form
      className="formularz"
      aria-label="Dodanie klucza passkey"
      data-testid="passkey-dodaj"
      data-gotowy={gotowy ? "tak" : "nie"}
      onSubmit={(e) => {
        e.preventDefault();
        dodaj();
      }}
    >
      <div className="pole-formularza">
        <label htmlFor="passkey-nazwa">Nazwa klucza (np. „Laptop”)</label>
        <input
          id="passkey-nazwa"
          className="pole"
          maxLength={60}
          value={nazwa}
          onChange={(e) => setNazwa(e.target.value)}
        />
      </div>
      {pole === "haslo" ? (
        <div className="pole-formularza">
          <label htmlFor="passkey-haslo">Hasło</label>
          <input
            id="passkey-haslo"
            type="password"
            className="pole"
            autoComplete="current-password"
            maxLength={200}
            required
            value={potwierdzenie}
            onChange={(e) => setPotwierdzenie(e.target.value)}
          />
        </div>
      ) : pole === "kod" ? (
        <div className="pole-formularza">
          <label htmlFor="passkey-kod">Kod z aplikacji (6 cyfr)</label>
          <input
            id="passkey-kod"
            className="pole"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9]{6}"
            maxLength={6}
            required
            value={potwierdzenie}
            onChange={(e) => setPotwierdzenie(e.target.value)}
          />
        </div>
      ) : null}
      <button type="submit" className="przycisk" disabled={wTrakcie}>
        Dodaj klucz (passkey)
      </button>
      {stan ? (
        <p
          className={stan.rodzaj === "ok" ? "stan stan--pusty" : "stan stan--blad"}
          role={stan.rodzaj === "ok" ? "status" : "alert"}
          data-stan={stan.rodzaj}
        >
          {stan.tekst}
        </p>
      ) : null}
    </form>
  );
}

/** Logowanie kluczem passkey (gość). */
export function LogowaniePasskey() {
  const [blad, setBlad] = useState<string | null>(null);
  const [wTrakcie, start] = useTransition();
  const [gotowy, setGotowy] = useState(false);
  useEffect(() => setGotowy(true), []);
  const zaloguj = () =>
    start(async () => {
      const opcje = await opcjeLogowaniaPasskey();
      if ("blad" in opcje) {
        setBlad(opcje.blad);
        return;
      }
      try {
        const odpowiedz = await startAuthentication({
          optionsJSON: opcje.opcje,
        });
        const wynik = await zalogujPasskey(odpowiedz);
        if (wynik) setBlad(wynik.blad);
      } catch {
        setBlad("Logowanie kluczem przerwane albo nieobsługiwane.");
      }
    });
  return (
    <div className="stos-maly" data-testid="passkey-logowanie" data-gotowy={gotowy ? "tak" : "nie"}>
      <button type="button" className="przycisk" onClick={zaloguj} disabled={wTrakcie}>
        Zaloguj kluczem (passkey)
      </button>
      {blad ? (
        <p className="stan stan--blad" role="alert" data-stan="blad">
          {blad}
        </p>
      ) : null}
    </div>
  );
}
