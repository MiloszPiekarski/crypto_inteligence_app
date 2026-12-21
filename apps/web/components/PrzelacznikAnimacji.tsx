"use client";
import { useEffect, useState } from "react";
import type { Napisy } from "@/lib/napisy";

const KLUCZ = "goatcash-animacje";
type Tryb = "wl" | "wyl";

/** Włącza i wyłącza ruch na stronie; wybór zapisany w przeglądarce. Domyślnie obowiązuje
 * ustawienie systemu („ogranicz ruch”). */
export function PrzelacznikAnimacji({ napisy }: { napisy: Napisy["animacje"] }) {
  const [tryb, setTryb] = useState<Tryb | null>(null);

  useEffect(() => {
    const zapisany = window.localStorage.getItem(KLUCZ);
    const start: Tryb =
      zapisany === "wl" || zapisany === "wyl"
        ? zapisany
        : window.matchMedia("(prefers-reduced-motion: reduce)").matches
          ? "wyl"
          : "wl";
    document.documentElement.dataset.animacje = start;
    setTryb(start);
  }, []);

  function przelacz() {
    const nowy: Tryb = tryb === "wyl" ? "wl" : "wyl";
    document.documentElement.dataset.animacje = nowy;
    window.localStorage.setItem(KLUCZ, nowy);
    setTryb(nowy);
  }

  return (
    <button
      type="button"
      className="przycisk przycisk--maly"
      aria-pressed={tryb === "wl"}
      onClick={przelacz}
    >
      {tryb === "wyl" ? napisy.wylaczone : napisy.wlaczone}
    </button>
  );
}
