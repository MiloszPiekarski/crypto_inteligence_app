import type { Metadata } from "next";
import Link from "next/link";
import { pageTitle } from "@/lib/brand";

export const TYTUL_404 = "Nie ma takiej strony";
// strona 404 jest w segmencie głównym, więc szablon tytułu z layout.tsx jej nie dotyczy
export const metadata: Metadata = { title: { absolute: pageTitle(TYTUL_404) } };

export default function BrakStrony() {
  return (
    <>
      <h1>{TYTUL_404}</h1>
      <p>Pod tym adresem nic nie ma. Lista wszystkich par jest w przeglądzie rynku.</p>
      <p>
        <Link href="/">Przegląd rynku</Link>
      </p>
    </>
  );
}
