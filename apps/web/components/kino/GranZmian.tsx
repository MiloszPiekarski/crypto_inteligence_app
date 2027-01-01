"use client";
/**
 * Zmiana ceny w ostatnich 24 h na Przeglądzie rynku: słupek na parę. Słupki rysują cząstki
 * sceny (`slupyGrani` w `lib/kino/uklad.ts`) w torach tej listy; bez WebGL te same słupki
 * rysuje CSS. Pod słupkiem symbol i zmiana w procentach (zawsze widoczne, także na
 * telefonie); wybrana para (mysz albo klawiatura) dostaje złoty akcent i szczegóły obok;
 * kliknięcie prowadzi do strony aktywa. Nazwy bez metafor (poprawki interfejsu 10.12.2026).
 */
import Link from "next/link";
import { useState } from "react";
import { cena, type JezykFormatu, zmiana } from "@/lib/format";
import { pozycjeGrani } from "@/lib/kino/uklad";
import { type NapisyGrani, rezimN, ryzykoN, werdyktN, wstaw } from "@/lib/napisy";
import type { Wiersz } from "@/lib/przeglad";

function opis(w: Wiersz, n: NapisyGrani, jf: JezykFormatu): string {
  const z = w.zmiana === null ? n.brakDanychZmiany : zmiana(w.zmiana, 2, jf).czytnik;
  const r = w.ocena
    ? wstaw(n.ryzykoCzytnik, { ryzyko: ryzykoN(n.etykiety, w.ocena.ryzyko) })
    : n.brakAktualnejOceny;
  return `${w.symbol}, ${w.nazwa}: ${z}, ${r}`;
}

/** `pary`: już w kolejności grani (`kolejnoscGrani`), tylko z danymi o zmianie; `napisy`:
 * gotowe teksty w języku interfejsu z serwera (bez next-intl w przeglądarce). */
export function GranZmian({
  pary,
  bezDanych,
  napisy: n,
  jezyk: jf = "pl",
}: {
  pary: Wiersz[];
  bezDanych: number;
  napisy: NapisyGrani;
  jezyk?: JezykFormatu;
}) {
  const [wybrany, setWybrany] = useState<string | null>(null);
  const aktywny = pary.find((p) => p.id === wybrany) ?? pary[0];
  if (!aktywny) return null;
  const { zero, slupy } = pozycjeGrani(pary.map((p) => p.zmiana as number));
  const lider = pary[0] === aktywny;
  // kierunek po zaokrągleniu, jak w kolumnie „Zmiana 24 h” (zero to nie „spadek”)
  const kierunekLidera = aktywny.zmiana === null ? null : zmiana(aktywny.zmiana, 2, jf).kierunek;
  const liderOpis =
    kierunekLidera === "wzrost"
      ? n.liderWzrost
      : kierunekLidera === "neutralny"
        ? n.liderZero
        : n.liderSpadek;
  const a = aktywny;
  return (
    <figure className="kgran" data-testid="gran-zmian">
      <figcaption className="kgran__naglowek">
        <div>
          <h2 className="kino-h3">{n.tytul}</h2>
          <p className="kgran__opis">{n.opis}</p>
          <ul className="kgran__legenda" aria-label={n.legenda}>
            <li>
              <span className="kgran__probka">BTC</span> {n.legendaNiskie}
            </li>
            <li>
              <span className="kgran__probka kgran__probka--podwyzszone">BTC</span>{" "}
              {n.legendaPodwyzszone}
            </li>
            <li>
              <span className="kgran__probka kgran__probka--wysokie">BTC</span> {n.legendaWysokie}
            </li>
          </ul>
        </div>
        <div className="kgran__szczegoly" data-testid="gran-szczegoly">
          <p className="kgran__wybrany">
            <strong>{a.symbol}</strong> {a.nazwa}
            {lider ? <span className="kgran__lider"> · {liderOpis}</span> : null}
          </p>
          <p className="liczby">
            {cena(a.cena, jf)} USDT ·{" "}
            {a.zmiana === null ? n.brakDanych : zmiana(a.zmiana, 2, jf).tekst}
            {a.ocena?.pUp != null
              ? ` · ${wstaw(n.kierunek, { werdykt: werdyktN(n.etykiety, a.ocena.kierunek) })}`
              : ""}
          </p>
          <p>
            {a.ocena
              ? wstaw(n.ocena, {
                  ryzyko: ryzykoN(n.etykiety, a.ocena.ryzyko),
                  rezim: rezimN(n.etykiety, a.ocena.rezim),
                })
              : n.brakAktualnejOceny}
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
          const z = zmiana(p.zmiana as number, 1, jf);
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
                <span className="tylko-czytnik">{opis(p, n, jf)}</span>
              </Link>
            </li>
          );
        })}
      </ol>
      {bezDanych > 0 ? (
        <p className="kgran__opis">{wstaw(n.bezDanych, { n: String(bezDanych) })}</p>
      ) : null}
    </figure>
  );
}
