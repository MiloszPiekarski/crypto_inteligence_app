"use client";
import { useEffect, useRef } from "react";
import { kadrPokoju, numerPokoju, pokoje } from "@/lib/kino/pokoje";
export function Pokoj({ typ }: { typ: string }) {
  const i = numerPokoju("/" + typ);
  const pas = useRef<HTMLDivElement>(null);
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
          style={kadrPokoju(i)}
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
          Plan biura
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
          Do treści <span aria-hidden="true">↓</span>
        </button>
      )}
      <span className="sala-podpis">
        <b>
          {String(i + 1).padStart(2, "0")} / {pokoje[i]?.[1]}
        </b>{" "}
        Ilustracja pracy agentów
      </span>
    </div>
  );
}
