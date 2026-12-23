"use client";

import { useEffect, useRef, useState } from "react";
import { AGENCI, agent, KOLEJNOSC_AGENTOW } from "@/lib/etykiety";
import { uruchom } from "@/lib/kino/teatr";

export function WirtualneBiuro({ aktywo }: { aktywo?: { id: string; symbol: string } }) {
  const ekran = useRef<HTMLCanvasElement>(null);
  const scena = useRef<ReturnType<typeof uruchom>>(undefined);
  const [wybor, ustaw] = useState(-1);
  const nazwa = KOLEJNOSC_AGENTOW[wybor];
  useEffect(() => {
    const el = ekran.current;
    if (!el) return;
    let aktywne = true;
    const klik = (e: MouseEvent) => {
      const nr = scena.current?.trafienie(e);
      if (nr !== undefined) {
        ustaw(nr);
        scena.current?.zaznacz(nr);
      }
    };
    el.addEventListener("click", klik);
    const blisko = new IntersectionObserver(
      ([e]) => {
        if (!e?.isIntersecting) return;
        blisko.disconnect();
        void import("@/lib/kino/parkiet")
          .then(({ parkiet }) => {
            if (aktywne) {
              scena.current = uruchom(el, parkiet);
              const wybrane = el
                .closest(".biuro")
                ?.querySelector<HTMLButtonElement>('[aria-pressed="true"]');
              scena.current?.zaznacz(Number(wybrane?.value ?? -1));
            }
          })
          .catch(() => {
            /* W razie błędu pobrania pozostaje opis i wybór modeli. */
          });
      },
      { rootMargin: "240px" },
    );
    blisko.observe(el.parentElement ?? el);
    return () => {
      el.removeEventListener("click", klik);
      aktywne = false;
      blisko.disconnect();
      scena.current?.koniec();
    };
  }, []);
  function wybierz(i: number) {
    ustaw(i);
    scena.current?.zaznacz(i);
  }
  return (
    <div className="biuro">
      <div className="biuro-kadr" aria-hidden="true">
        <canvas ref={ekran} />
      </div>
      <fieldset className="biuro-wybor" aria-label="Wybierz stanowisko">
        <button type="button" value="-1" aria-pressed={wybor === -1} onClick={() => wybierz(-1)}>
          Całe biuro
        </button>
        {KOLEJNOSC_AGENTOW.map((a, i) => (
          <button
            key={a}
            value={i}
            type="button"
            aria-pressed={wybor === i}
            onClick={() => wybierz(i)}
          >
            <i aria-hidden="true" />
            {agent(a)}
          </button>
        ))}
      </fieldset>
      <div className="biuro-opis" aria-live="polite">
        <p>
          {nazwa
            ? AGENCI[nazwa]?.poLudzku
            : "Wybierz stanowisko, żeby sprawdzić, co analizuje dany model."}
        </p>
        {aktywo ? (
          <a
            className="przycisk"
            href={`/aktywa/${aktywo.id}#${nazwa ? "agent-" + nazwa : "agenci-tytul"}`}
          >
            Zobacz analizę {aktywo.symbol} ↗
          </a>
        ) : null}
      </div>
      <small>Ilustracja pracy modeli. Wykresy na monitorach są poglądowe.</small>
    </div>
  );
}
