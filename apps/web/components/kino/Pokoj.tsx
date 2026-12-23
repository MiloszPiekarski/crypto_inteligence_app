"use client";
import { kadrPokoju, numerPokoju, pokoje } from "@/lib/kino/pokoje";
export function Pokoj({ typ }: { typ: string }) {
  const i = numerPokoju("/" + typ);
  return (
    <div className="sala">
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
      <span className="sala-podpis">
        <b>
          {String(i + 1).padStart(2, "0")} / {pokoje[i]?.[1]}
        </b>{" "}
        Ilustracja pracy agentów
      </span>
    </div>
  );
}
