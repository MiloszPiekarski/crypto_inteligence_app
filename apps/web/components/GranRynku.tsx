"use client";
import Link from "next/link";
import { type PointerEvent, useMemo, useRef, useState } from "react";
import { Koza } from "@/components/Koza";
import { rezim, werdykt } from "@/lib/etykiety";
import { cena, zmiana } from "@/lib/format";
import type { Wiersz } from "@/lib/przeglad";

const MAKS_WYSOKOSC = 104;
const MIN_WYSOKOSC = 6;
const MAKS_OBROT = 9;

export type Szczyt = { w: Wiersz; wysokosc: number; wGore: boolean };

/** Pary od największego wzrostu do największego spadku; wysokość słupka proporcjonalna do
 * modułu zmiany 24 h (najwyższy słupek = największa zmiana dnia). Pary bez zmiany na końcu. */
export function szczyty(wiersze: Wiersz[]): Szczyt[] {
  const zDanymi = wiersze.filter((w) => w.zmiana !== null);
  const maks = Math.max(0, ...zDanymi.map((w) => Math.abs(w.zmiana as number)));
  return [...zDanymi]
    .sort((a, b) => (b.zmiana as number) - (a.zmiana as number))
    .map((w) => {
      const z = w.zmiana as number;
      const udzial = maks === 0 ? 0 : Math.abs(z) / maks;
      return {
        w,
        wysokosc: Math.round(MIN_WYSOKOSC + udzial * (MAKS_WYSOKOSC - MIN_WYSOKOSC)),
        wGore: zmiana(z).kierunek !== "spadek",
      };
    });
}

function opis(w: Wiersz): string {
  const z = w.zmiana === null ? "brak danych o zmianie" : zmiana(w.zmiana).czytnik;
  const r = w.ocena ? `ryzyko ${w.ocena.ryzyko}` : "brak aktualnej oceny";
  return `${w.symbol}, ${w.nazwa}: ${z}, ${r}`;
}

/** „Grań rynku”: trójwymiarowy wykres słupkowy zmian 24 h. Koza stoi na liderze dnia
 * i przeskakuje na słupek wskazany myszą albo klawiaturą; pełne dane są w tabeli niżej. */
export function GranRynku({ wiersze }: { wiersze: Wiersz[] }) {
  const lista = useMemo(() => szczyty(wiersze), [wiersze]);
  const [wybrany, setWybrany] = useState<string | null>(null);
  const swiat = useRef<HTMLDivElement>(null);
  const bezZmiany = wiersze.length - lista.length;
  const aktywny = lista.find((s) => s.w.id === wybrany) ?? lista[0];
  if (!aktywny) return null;
  const indeks = lista.indexOf(aktywny);
  const lider = lista[0] === aktywny;

  function obroc(e: PointerEvent<HTMLDivElement>) {
    if (document.documentElement.dataset.animacje === "wyl") return;
    const r = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width - 0.5;
    swiat.current?.style.setProperty("--obrot", `${(-x * 2 * MAKS_OBROT).toFixed(2)}deg`);
  }

  const maksGora = Math.max(0, ...lista.filter((s) => s.wGore).map((s) => s.wysokosc));
  const maksDol = Math.max(0, ...lista.filter((s) => !s.wGore).map((s) => s.wysokosc));
  // linia zera: nad nią najwyższy wzrost (albo podpisy spadków) i koza
  const linia = Math.max(maksGora, 40) + 48;
  const wysokosc = linia + Math.max(maksDol, 40) + 16;
  const a = aktywny.w;
  // kierunek po zaokrągleniu, jak w kolumnie „Zmiana 24 h”; zero to nie „spadek”
  // (drugi audyt E12b, U17)
  const kierunekLidera = a.zmiana === null ? null : zmiana(a.zmiana).kierunek;
  const liderOpis =
    kierunekLidera === "wzrost"
      ? "największy wzrost dnia"
      : kierunekLidera === "neutralny"
        ? "bez zmiany, żadna para nie wzrosła"
        : "najmniejszy spadek dnia";
  return (
    <figure className="gran" data-testid="gran-rynku">
      <figcaption className="gran__naglowek">
        <div>
          <p className="gran__tytul">Grań rynku: zmiana ceny w 24 h</p>
          <p className="gran__opis">
            Wysokość słupka to wielkość zmiany; słupki w górę od linii to wzrosty (▲), w dół spadki
            (▼). Obrys przerywany: ryzyko podwyższone, podwójny: wysokie.
          </p>
        </div>
        <div className="gran__szczegoly" data-testid="gran-szczegoly">
          <p className="gran__wybrany">
            <strong>{a.symbol}</strong> {a.nazwa}
            {lider ? <span className="gran__lider"> · {liderOpis}</span> : null}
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
      <div
        className="gran__scena"
        style={{ ["--wysokosc" as string]: `${wysokosc}px`, ["--linia" as string]: `${linia}px` }}
        onPointerMove={obroc}
        onPointerLeave={() => swiat.current?.style.setProperty("--obrot", "0deg")}
      >
        <div className="gran__swiat" ref={swiat} style={{ ["--n" as string]: lista.length }}>
          <div className="gran__linia" aria-hidden="true" />
          <div
            className="gran__koza"
            style={{
              ["--i" as string]: indeks,
              ["--h" as string]: `${aktywny.wGore ? aktywny.wysokosc : 40}px`,
            }}
            key={a.id}
          >
            <Koza ruch="skacze" rozmiar={34} />
          </div>
          {lista.map((s, i) => {
            const z = zmiana(s.w.zmiana as number, 1);
            const ryzyko = s.w.ocena?.ryzyko ?? "brak";
            return (
              <Link
                key={s.w.id}
                href={`/aktywa/${s.w.id}`}
                className={`szczyt szczyt--${s.wGore ? "gora" : "dol"} szczyt--ryzyko-${ryzyko === "podwyższone" ? "podwyzszone" : ryzyko}${s.w.id === a.id ? " szczyt--wybrany" : ""}`}
                style={{ ["--i" as string]: i, ["--h" as string]: `${s.wysokosc}px` }}
                onPointerEnter={() => setWybrany(s.w.id)}
                onFocus={() => setWybrany(s.w.id)}
              >
                <span className="szczyt__bryla" aria-hidden="true">
                  <span className="szczyt__przod" />
                  <span className="szczyt__bok" />
                  <span className="szczyt__gora" />
                </span>
                <span className="szczyt__podpis">
                  <span className="szczyt__symbol" aria-hidden="true">
                    {s.w.symbol}
                  </span>
                  <span className="tylko-czytnik">{opis(s.w)}</span>
                  <span className="szczyt__zmiana liczby" aria-hidden="true">
                    {z.tekst}
                  </span>
                </span>
              </Link>
            );
          })}
        </div>
      </div>
      {bezZmiany > 0 ? (
        <p className="gran__opis gran__stopka">
          Pary bez danych o zmianie 24 h (poza wykresem): {bezZmiany}.
        </p>
      ) : null}
    </figure>
  );
}
