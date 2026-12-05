import Image from "next/image";
import Link from "next/link";
import { Nawigacja } from "@/components/Nawigacja";
import { PrzelacznikAnimacji } from "@/components/PrzelacznikAnimacji";
import { pobierzPrzeglad } from "@/lib/api";
import { godzinaUTC, koniecSwiecy } from "@/lib/format";

/** Czas ostatniej świecy z przeglądu rynku; przy braku danych napisany wprost. */
async function CzasDanych() {
  const przeglad = await pobierzPrzeglad();
  const ostatnia = przeglad.ok
    ? przeglad.data.items
        .map((i) => i.ts)
        .sort()
        .at(-1)
    : undefined;
  return (
    <p className="naglowek__czas liczby" data-testid="czas-danych">
      {ostatnia ? `Dane do ${godzinaUTC(koniecSwiecy(ostatnia))}` : "Dane: brak"}
    </p>
  );
}

export function Naglowek() {
  return (
    <header className="naglowek">
      <div className="ramka naglowek__tresc">
        <Link href="/" className="naglowek__logo">
          <Image src="/logo-maly.png" alt="" width={54} height={36} priority />
          <span>GoatCash</span>
        </Link>
        <Nawigacja />
        <search className="naglowek__szukaj-ramka">
          <form action="/" className="naglowek__szukaj">
            <label htmlFor="szukaj" className="tylko-czytnik">
              Szukaj aktywa
            </label>
            <input id="szukaj" name="szukaj" type="search" placeholder="Szukaj aktywa, np. ETH" />
            <button type="submit" className="przycisk przycisk--maly">
              Szukaj
            </button>
          </form>
        </search>
        <PrzelacznikAnimacji />
        <CzasDanych />
      </div>
    </header>
  );
}
