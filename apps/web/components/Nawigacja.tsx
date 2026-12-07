"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const POZYCJE = [
  { href: "/", nazwa: "Przegląd rynku" },
  { href: "/laboratorium", nazwa: "Laboratorium" },
  { href: "/metody", nazwa: "Metody i wiarygodność" },
  { href: "/zapytaj", nazwa: "Zapytaj rynek" },
  { href: "/konto", nazwa: "Konto" },
];

export function Nawigacja() {
  const sciezka = usePathname();
  return (
    <nav aria-label="Główna">
      <ul className="nawigacja">
        {POZYCJE.map((p) => {
          const aktywna =
            p.href === "/" ? sciezka === "/" || sciezka.startsWith("/aktywa") : sciezka === p.href;
          return (
            <li key={p.href}>
              <Link href={p.href} aria-current={aktywna ? "page" : undefined}>
                {p.nazwa}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
