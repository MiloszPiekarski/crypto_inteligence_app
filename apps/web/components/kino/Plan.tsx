"use client";
import { useRef } from "react";
import { kadrPokoju, numerPokoju, pokoje } from "@/lib/kino/pokoje";

export function Plan({
  adres,
  aktywo,
  idz,
}: {
  adres: string;
  aktywo?: string;
  idz: (href: string) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const tutaj = numerPokoju(adres);
  return (
    <>
      <div className="przelot" hidden aria-hidden="true">
        <div data-lot="" />
        <i className="szlak" />
        <div className="trasa">
          <span />
          <strong />
        </div>
      </div>
      <dialog id="plan-biura" ref={ref} aria-labelledby="plan-biura-tytul">
        <div className="plan-belka">
          <h2 id="plan-biura-tytul">Plan biura</h2>
          <button
            type="button"
            onClick={() => ref.current?.close()}
            aria-label="Zamknij plan biura"
          >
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
                  {nazwa}
                  {i === tutaj ? " · tu jesteś" : ""}
                </span>
              </button>
            );
          })}
        </div>
        <p>Wybierz pokój, żeby przejść do zakładki. Ekrany i postacie są ilustracją.</p>
      </dialog>
    </>
  );
}
