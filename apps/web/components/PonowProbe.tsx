"use client";
import { useRouter } from "next/navigation";
import { useContext, useTransition } from "react";
import { Kontekst } from "@/components/kino/kontekst";

/** Napisy w języku interfejsu z kontekstu sceny (E12, EN część 4); poza sceną (testy
 * komponentów) po polsku. */
export function PonowProbe() {
  const t = useContext(Kontekst)?.stany;
  const router = useRouter();
  const [trwa, start] = useTransition();
  return (
    <button
      type="button"
      className="przycisk przycisk--maly"
      disabled={trwa}
      onClick={() => start(() => router.refresh())}
    >
      {trwa ? (t?.pobieram ?? "Pobieram…") : (t?.ponow ?? "Spróbuj ponownie")}
    </button>
  );
}
