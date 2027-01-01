"use client";
import { useEffect, useRef } from "react";
import { kadrPokoju, numerPokoju, pokoje } from "@/lib/kino/pokoje";
import type { NapisySali } from "@/lib/napisy";

/** Polskie napisy sali: zakładki, które jeszcze nie przekazują słownika (tłumaczenie EN idzie
 * zakładka po zakładce), wyglądają jak dotąd. */
const SALA_PL: NapisySali = {
  planBiura: "Plan biura",
  doTresci: "Do treści",
  ilustracja: "Ilustracja pracy agentów",
  sale: pokoje.map((p) => p[1]),
};

// Nazwy trzech starszych zasobów są używane także przez przejścia sceny.
const sale = [
  "start",
  "rynek",
  "sygnaly",
  "aktywa",
  "laboratorium",
  "stacja",
  "mozg",
  "rozmowa",
  "skaner",
  "alerty",
  "konto",
  "prywatnosc",
] as const;

export function Pokoj({ typ, napisy: n = SALA_PL }: { typ: string; napisy?: NapisySali }) {
  const i = numerPokoju("/" + typ);
  const pas = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const sala = pas.current;
    const rodzic = sala?.parentElement;
    if (!sala || !rodzic || i <= 0) return;
    const dopasuj = () => {
      const szer = document.documentElement.clientWidth;
      const x =
        rodzic.getBoundingClientRect().left +
        Number.parseFloat(getComputedStyle(rodzic).paddingLeft);
      sala.style.setProperty("--ekran", szer + "px");
      sala.style.setProperty("--poczatek", -x + "px");
    };
    const obserwator = new ResizeObserver(dopasuj);
    obserwator.observe(rodzic);
    obserwator.observe(document.documentElement);
    dopasuj();
    return () => obserwator.disconnect();
  }, [i]);
  useEffect(() => {
    const strona = pas.current?.closest("[data-widok]");
    if (!strona || !("IntersectionObserver" in window)) return;
    const wejscie = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        e.target.setAttribute("data-odslona", "");
        wejscie.unobserve(e.target);
      }
    });
    for (const panel of strona.querySelectorAll(":scope > .kino-panel")) wejscie.observe(panel);
    return () => wejscie.disconnect();
  }, []);
  return (
    <div
      className="sala"
      ref={pas}
      style={{ "--barwa-sali": pokoje[i]?.[2] } as React.CSSProperties}
    >
      <button
        type="button"
        className="sala-okno"
        onClick={() => document.querySelector<HTMLDialogElement>("#plan-biura")?.showModal()}
        aria-haspopup="dialog"
        aria-controls="plan-biura"
      >
        <span
          data-sala={i}
          aria-hidden="true"
          style={
            i > 0
              ? {
                  backgroundImage: `url(/kino/${sale[i]}.webp)`,
                  backgroundPosition: "center",
                  backgroundSize: "cover",
                }
              : kadrPokoju(i)
          }
          ref={(el) => {
            if (el) el.dataset.gotowa = "";
          }}
        />
        <span className="sala-etykieta">
          <svg
            aria-hidden="true"
            width="17"
            height="17"
            viewBox="0 0 24 24"
            stroke="currentColor"
            fill="none"
            strokeWidth="1.7"
          >
            <path d="M3 3h18v18H3zM12 3v18M3 12h9m0-3h9" />
          </svg>
          {n.planBiura}
        </span>
      </button>
      {i > 0 && (
        <button
          type="button"
          className="do-tresci"
          onClick={(e) => {
            const h = e.currentTarget.closest("header")?.querySelector("h1");
            if (!h) return;
            h.tabIndex = -1;
            h.focus({ preventScroll: true });
            h.scrollIntoView({
              block: "start",
              behavior:
                document.documentElement.dataset.animacje === "wyl" ||
                matchMedia("(prefers-reduced-motion: reduce)").matches
                  ? "instant"
                  : "smooth",
            });
          }}
        >
          {n.doTresci} <span aria-hidden="true">↓</span>
        </button>
      )}
      <span className="sala-podpis">
        <b>
          {String(i + 1).padStart(2, "0")} / {n.sale[i] ?? pokoje[i]?.[1]}
        </b>{" "}
        {n.ilustracja}
      </span>
    </div>
  );
}
