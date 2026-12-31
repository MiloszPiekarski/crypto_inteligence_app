"use client";
import { useRef } from "react";
import { kadrPokoju, numerPokoju, pokoje } from "@/lib/kino/pokoje";
import type { Napisy } from "@/lib/napisy";

export function Plan({
  adres,
  aktywo,
  idz,
  napisy: t,
}: {
  adres: string;
  aktywo?: string;
  idz: (href: string) => void;
  /** napisy ramy w języku interfejsu (z serwera, lib/napisy.ts) */
  napisy: Napisy["rama"];
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const tutaj = numerPokoju(adres);
  return (
    <dialog id="plan-biura" ref={ref} aria-labelledby="plan-biura-tytul">
      <div className="plan-belka">
        <h2 id="plan-biura-tytul">{t.planBiura}</h2>
        <button type="button" onClick={() => ref.current?.close()} aria-label={t.zamknijPlan}>
          ✕
        </button>
      </div>
      <div className="plan-siatka">
        <div data-plan="" />
        {pokoje.map(([url, nazwa], i) => {
          const href = url === "aktywa" ? (aktywo ? "/aktywa/" + aktywo : null) : "/" + url;
          return (
            <button
              type="button"
              key={url}
              aria-current={i === tutaj ? "location" : undefined}
              disabled={!href && i !== tutaj}
              onClick={() => {
                ref.current?.close();
                if (i !== tutaj && href) idz(href);
              }}
            >
              <span className="plan-tlo" style={kadrPokoju(i)} />
              <span className="plan-opis">
                {t.sale[i] ?? nazwa}
                {i === tutaj ? ` · ${t.tuJestes}` : ""}
              </span>
            </button>
          );
        })}
      </div>
      <p>{t.planOpis}</p>
    </dialog>
  );
}
