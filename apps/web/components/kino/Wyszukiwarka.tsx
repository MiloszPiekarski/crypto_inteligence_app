"use client";
import Form from "next/form";
import { type KeyboardEvent, useMemo, useState } from "react";
import { type AktywoSzukane, podpowiedzi } from "@/lib/kino/szukaj";
import { type Napisy, wstaw } from "@/lib/napisy";

const LISTA = "kino-podpowiedzi";
const opcja = (i: number) => `kino-podpowiedz-${i}`;

function liczbaPodpowiedzi(n: number, t: Napisy["rama"]): string {
  return n === 1 ? t.jednaPodpowiedz : wstaw(t.wielePodpowiedzi, { n: String(n) });
}

/** Wyszukiwarka w nagłówku sceny (prośba właściciela 08.12.2026): przy pisaniu lista
 * pasujących aktywów (symbol i nazwa), wybór myszą albo strzałkami i Enter prowadzi od
 * razu na stronę aktywa przez scenę. Wysłanie formularza bez wybranej podpowiedzi działa
 * jak dotąd: filtruje tabelę Przeglądu rynku (`/rynek?szukaj=`), także bez JS. Wzorzec ARIA
 * „combobox z listą” (WAI-ARIA APG): fokus zostaje w polu, aktywna podpowiedź przez
 * `aria-activedescendant`. */
export function Wyszukiwarka({
  aktywa,
  idz,
  napisy: t,
}: {
  aktywa: readonly AktywoSzukane[];
  idz: (href: string) => void;
  /** napisy ramy w języku interfejsu (z serwera, lib/napisy.ts) */
  napisy: Napisy["rama"];
}) {
  const [fraza, setFraza] = useState("");
  const [otwarta, setOtwarta] = useState(false);
  const [aktywna, setAktywna] = useState(-1);
  const lista = useMemo(() => podpowiedzi(aktywa, fraza), [aktywa, fraza]);
  const widoczna = otwarta && lista.length > 0;

  const zamknij = () => {
    setOtwarta(false);
    setAktywna(-1);
  };
  const wybierz = (a: AktywoSzukane) => {
    zamknij();
    setFraza("");
    idz(`/aktywa/${a.id}`);
  };
  const klawisz = (e: KeyboardEvent<HTMLInputElement>) => {
    const n = lista.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (n === 0) return;
      e.preventDefault();
      setOtwarta(true);
      const w = e.key === "ArrowDown" ? 1 : -1;
      setAktywna((i) => (i < 0 ? (w > 0 ? 0 : n - 1) : (i + w + n) % n));
    } else if (e.key === "Enter" && widoczna && aktywna >= 0) {
      const a = lista[aktywna];
      if (!a) return;
      e.preventDefault();
      wybierz(a);
    } else if (e.key === "Escape" && widoczna) {
      e.preventDefault();
      zamknij();
    }
  };

  return (
    <search className="kino-szukaj">
      <Form action="/rynek" scroll={false} onSubmit={zamknij}>
        <label htmlFor="kino-szukaj" className="tylko-czytnik">
          {t.szukajEtykieta}
        </label>
        <div className="kino-szukaj__pole">
          <input
            id="kino-szukaj"
            name="szukaj"
            type="search"
            placeholder={t.szukajPodpowiedz}
            autoComplete="off"
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={widoczna}
            aria-controls={LISTA}
            aria-activedescendant={widoczna && aktywna >= 0 ? opcja(aktywna) : undefined}
            value={fraza}
            onChange={(e) => {
              setFraza(e.target.value);
              setOtwarta(true);
              setAktywna(-1);
            }}
            onFocus={() => setOtwarta(true)}
            onBlur={zamknij}
            onKeyDown={klawisz}
          />
          <div
            id={LISTA}
            role="listbox"
            aria-label={t.podpowiedzi}
            className="kino-podpowiedzi"
            hidden={!widoczna}
          >
            {lista.map((a, i) => (
              // biome-ignore lint/a11y/useKeyWithClickEvents: klawiatura obsługuje listę z pola (strzałki, Enter), fokus zostaje w polu (wzorzec combobox)
              <div
                key={a.id}
                id={opcja(i)}
                role="option"
                aria-selected={i === aktywna}
                // fokus zostaje w polu (aria-activedescendant); -1 tylko dla programowego fokusu
                tabIndex={-1}
                // mousedown zabrałby fokus polu i zamknął listę przed kliknięciem
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => wybierz(a)}
              >
                <span className="kino-podpowiedzi__symbol">{a.symbol}</span>{" "}
                <span className="kino-podpowiedzi__nazwa">{a.name}</span>
              </div>
            ))}
          </div>
        </div>
        <button type="submit" className="kino-przycisk">
          {t.szukaj}
        </button>
        <p className="tylko-czytnik" aria-live="polite">
          {widoczna ? liczbaPodpowiedzi(lista.length, t) : ""}
        </p>
      </Form>
    </search>
  );
}
