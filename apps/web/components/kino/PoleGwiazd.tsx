"use client";

import { useEffect, useRef } from "react";
import { uruchom } from "@/lib/kino/teatr";

/** `napis`: etykieta przycisku w języku interfejsu (z serwera). */
export function PoleGwiazd({ napis = "Powtórz wejście" }: { napis?: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const scena = useRef<ReturnType<typeof uruchom>>(undefined);
  useEffect(() => {
    const canvas = ref.current;
    const hero = canvas?.closest("header");
    if (!canvas || !hero) return;
    scena.current = uruchom(canvas);
    const rozdzialy = new IntersectionObserver(
      (entries) => {
        for (const e of entries)
          if (e.isIntersecting) {
            e.target.setAttribute("data-wejscie", "");
            rozdzialy.unobserve(e.target);
          }
      },
      { rootMargin: "0px 0px -4%" },
    );
    for (const el of hero.parentElement?.querySelectorAll(
      ".kino-start__produkt, .kino-start__krok, .pokaz, .kino-start__para, .kino-start__fakty, .kino-start__biuro",
    ) ?? [])
      rozdzialy.observe(el);
    return () => {
      scena.current?.koniec();
      rozdzialy.disconnect();
    };
  }, []);
  return (
    <>
      <div className="gwiazdy" aria-hidden="true">
        <div className="dysk" />
        <canvas ref={ref} className="horyzont" />
        <canvas className="iskry" />
      </div>
      <button
        className="ponow-lot"
        type="button"
        onClick={(e) => {
          scena.current?.powtorz();
          const hero = e.currentTarget.closest("header");
          if (hero) {
            hero.setAttribute("data-powtorka", "");
            hero.getBoundingClientRect();
            hero.removeAttribute("data-powtorka");
          }
        }}
      >
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.8"
          aria-hidden="true"
        >
          <path d="M3 4v6h6M3 10a9 9 0 1 1 2 8" />
        </svg>{" "}
        {napis}
      </button>
    </>
  );
}
