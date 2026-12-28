"use client";
import { useEffect, useRef, useState } from "react";
import type { Napisy } from "@/lib/napisy";

const KLUCZ = "goatcash-animacje";
type Tryb = "wl" | "wyl";

/** Włącza i wyłącza ruch na stronie; wybór zapisany w przeglądarce. Domyślnie obowiązuje
 * ustawienie systemu („ogranicz ruch”). */
export function PrzelacznikAnimacji({ napisy }: { napisy: Napisy["animacje"] }) {
  const wybor = useRef<string | null>(null);
  const [tryb, setTryb] = useState<Tryb | null>(null);

  useEffect(() => {
    const system = window.matchMedia("(prefers-reduced-motion: reduce)");

    try {
      wybor.current = window.localStorage.getItem(KLUCZ);
    } catch {
      /* tryb prywatny */
    }
    const synchronizuj = () => {
      const zapisany = wybor.current;
      const start: Tryb =
        zapisany === "wl" || zapisany === "wyl" ? zapisany : system.matches ? "wyl" : "wl";
      document.documentElement.dataset.animacje = start;
      setTryb(start);
    };
    synchronizuj();
    system.addEventListener("change", synchronizuj);
    return () => system.removeEventListener("change", synchronizuj);
  }, []);

  function przelacz() {
    const nowy: Tryb = tryb === "wyl" ? "wl" : "wyl";
    document.documentElement.dataset.animacje = nowy;
    wybor.current = nowy;
    try {
      window.localStorage.setItem(KLUCZ, nowy);
    } catch {
      /* ustawienie tylko dla tej karty */
    }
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
