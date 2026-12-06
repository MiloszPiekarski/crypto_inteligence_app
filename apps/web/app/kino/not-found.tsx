import type { Metadata } from "next";
import Link from "next/link";
import { TYTUL_404 } from "@/app/not-found";
import { pageTitle } from "@/lib/brand";

// 404 w scenie kinowej (np. aktywo, którego API nie zna); treść jak w app/not-found.tsx
export const metadata: Metadata = { title: { absolute: pageTitle(TYTUL_404) } };

export default function BrakStronyKino() {
  return (
    <div className="kino-tresc">
      <header className="kino-tytul">
        <p className="kino-kicker">Poza mapą grani</p>
        <h1 className="kino-h1">{TYTUL_404}</h1>
        <p className="kino-lead">
          Pod tym adresem nic nie ma. Lista wszystkich par jest w przeglądzie rynku.
        </p>
        <p className="kino-dalej">
          <Link href="/kino">Przegląd rynku</Link>
        </p>
      </header>
    </div>
  );
}
