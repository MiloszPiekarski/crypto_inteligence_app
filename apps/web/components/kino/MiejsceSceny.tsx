"use client";
/**
 * Zgłoszenie zakładki do sceny: strona mówi, którym miejscem jest i jakie dane niesie ruch.
 * Zgłoszenie idzie w `useLayoutEffect`, czyli zanim przeglądarka narysuje nową treść, więc
 * scena zdąży ją ukryć do złożenia cząstek (bez błysku treści przed przejściem).
 *
 * Na stronie startowej renderuje też warstwę intro (koza z cząstek, napis marki, „Pomiń intro”):
 * już w HTML z serwera, żeby treść nie mignęła przed intro.
 */
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useLayoutEffect } from "react";
import { type DaneSceny, useScena, type Zakladka } from "@/components/kino/kontekst";

export function MiejsceSceny({
  miejsce,
  dane,
  podpis,
  intro = false,
  przebudowa,
}: {
  miejsce: Zakladka;
  dane: DaneSceny;
  podpis?: string;
  intro?: boolean;
  przebudowa?: "cicha" | "lot";
}) {
  const scena = useScena();
  const sciezka = usePathname();
  const { rejestruj } = scena;

  useLayoutEffect(() => {
    rejestruj({ klucz: sciezka, miejsce, dane, podpis, intro, przebudowa });
  }, [rejestruj, sciezka, miejsce, dane, podpis, intro, przebudowa]);

  // znacznik miejsca: kino.css pokazuje po nim tło zakładki już w HTML z serwera
  const znacznik = <span data-kino-miejsce={miejsce} hidden />;
  if (!intro || scena.poIntro) return znacznik;
  return (
    // biome-ignore lint/a11y/noStaticElementInteractions: klik w intro pomija animację; klawiatura: przycisk „Pomiń intro”, Escape, Enter, spacja
    <div
      className="kino-intro"
      ref={scena.intro}
      onClick={() => scena.pomin()}
      onKeyDown={(e) => {
        if (e.key === "Escape" || e.key === "Enter" || e.key === " ") scena.pomin();
      }}
    >
      {scena.webgl === false ? (
        <Image
          src="/logo.png"
          alt=""
          width={512}
          height={341}
          className="kino-intro__logo"
          priority
        />
      ) : null}
      <div className="kino-intro__napis" ref={scena.napis}>
        <p className="kino-intro__marka">GoatCash</p>
        <p className="kino-intro__haslo">Analiza rynku kryptowalut z przejrzystymi dowodami</p>
      </div>
      <button type="button" className="kino-pomin" onClick={() => scena.pomin()}>
        Pomiń intro
      </button>
      {znacznik}
    </div>
  );
}
