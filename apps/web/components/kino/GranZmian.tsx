"use client";
/**
 * Grań rynku w Panoramie: zmiana ceny 24 h każdej pary jako słup warstwic. Słupy rysują
 * cząstki sceny (`slupyGrani` w `lib/kino/uklad.ts`) w torach tej listy; bez WebGL te same
 * słupy rysuje CSS. Wybrana para (mysz albo klawiatura) dostaje złoty akcent i szczegóły
 * obok; kliknięcie prowadzi do jej Obserwatorium. Te same dane i opisy co dotychczasowa
 * „Grań rynku” (komponent usunięty w audycie końcowym 09.12.2026, F4), bez kozy.
 */
import Link from "next/link";
import { useState } from "react";
import { rezim, werdykt } from "@/lib/etykiety";
import { cena, zmiana } from "@/lib/format";
import { pozycjeGrani } from "@/lib/kino/uklad";
import type { Wiersz } from "@/lib/przeglad";

function opis(w: Wiersz): string {
  const z = w.zmiana === null ? "brak danych o zmianie" : zmiana(w.zmiana).czytnik;
  const r = w.ocena ? `ryzyko ${w.ocena.ryzyko}` : "brak aktualnej oceny";
  return `${w.symbol}, ${w.nazwa}: ${z}, ${r}`;
}

/** `pary`: już w kolejności grani (`kolejnoscGrani`), tylko z danymi o zmianie. */
export function GranZmian({ pary, bezDanych }: { pary: Wiersz[]; bezDanych: number }) {
  const [wybrany, setWybrany] = useState<string | null>(null);
  const aktywny = pary.find((p) => p.id === wybrany) ?? pary[0];
  if (!aktywny) return null;
  const { zero, slupy } = pozycjeGrani(pary.map((p) => p.zmiana as number));
  const lider = pary[0] === aktywny;
  // kierunek po zaokrągleniu, jak w kolumnie „Zmiana 24 h” (zero to nie „spadek”)
  const kierunekLidera = aktywny.zmiana === null ? null : zmiana(aktywny.zmiana).kierunek;
  const liderOpis =
    kierunekLidera === "wzrost"
      ? "największy wzrost dnia"
      : kierunekLidera === "neutralny"
        ? "bez zmiany, żadna para nie wzrosła"
        : "najmniejszy spadek dnia";
  const a = aktywny;
  return (
    <figure className="kgran" data-testid="gran-zmian">
      <figcaption className="kgran__naglowek">
        <div>
          <h2 className="kino-h3">Grań rynku: zmiana ceny w 24 h</h2>
          <p className="kgran__opis">
            Każda para to słup warstwic; długość słupa to wielkość zmiany, w tej samej skali dla
            wszystkich par. Od linii zera w górę wzrosty (▲), w dół spadki (▼); na telefonie w prawo
            i w lewo. Podkreślenie symbolu: przerywane = ryzyko podwyższone, podwójne = wysokie.
          </p>
        </div>
        <div className="kgran__szczegoly" data-testid="gran-szczegoly">
          <p className="kgran__wybrany">
            <strong>{a.symbol}</strong> {a.nazwa}
            {lider ? <span className="kgran__lider"> · {liderOpis}</span> : null}
          </p>
          <p className="liczby">
            {cena(a.cena)} USDT · {a.zmiana === null ? "brak danych" : zmiana(a.zmiana).tekst}
            {a.ocena?.pUp != null ? ` · kierunek 24 h: ${werdykt(a.ocena.kierunek)}` : ""}
          </p>
          <p>
            {a.ocena
              ? `ryzyko: ${a.ocena.ryzyko} · reżim: ${rezim(a.ocena.rezim)}`
              : "brak aktualnej oceny"}
          </p>
        </div>
      </figcaption>
      <ol
        className="kgran__slupy"
        data-kino-gran
        style={{ ["--n" as string]: pary.length, ["--zero" as string]: zero }}
      >
        {pary.map((p, i) => {
          const s = slupy[i] as { a: number; l: number };
          const z = zmiana(p.zmiana as number, 1);
          const ryzyko = p.ocena?.ryzyko ?? "brak";
          const wzrost = (p.zmiana as number) >= 0;
          return (
            <li key={p.id} className="kgran__pozycja">
              <Link
                href={`/aktywa/${p.id}`}
                className={`kgran__para kgran__para--ryzyko-${ryzyko === "podwyższone" ? "podwyzszone" : ryzyko}${p.id === a.id ? " kgran__para--wybrana" : ""}`}
                onPointerEnter={() => setWybrany(p.id)}
                onFocus={() => setWybrany(p.id)}
              >
                <span
                  className={`kgran__tor${wzrost ? "" : " kgran__tor--spadek"}`}
                  aria-hidden="true"
                  style={{
                    ["--a" as string]: s.a,
                    ["--l" as string]: s.l,
                    ["--k" as string]: wzrost ? s.a : s.a + s.l,
                  }}
                >
                  <span className="kgran__slup" />
                </span>
                <span className="kgran__symbol" aria-hidden="true">
                  {p.symbol}
                </span>
                <span className="kgran__zmiana liczby" aria-hidden="true">
                  {z.tekst}
                </span>
                <span className="tylko-czytnik">{opis(p)}</span>
              </Link>
            </li>
          );
        })}
      </ol>
      {bezDanych > 0 ? (
        <p className="kgran__opis">Pary bez danych o zmianie 24 h (poza wykresem): {bezDanych}.</p>
      ) : null}
    </figure>
  );
}
