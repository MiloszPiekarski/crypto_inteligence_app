"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { CIASTECZKO_JEZYKA, type Jezyk, WAZNOSC_JEZYKA_S } from "@/lib/jezyk";
import type { Napisy } from "@/lib/napisy";

/** Przełącznik PL/EN w nagłówku sceny (E12-5): zapisuje ciasteczko `jezyk` i odświeża widok
 * z serwera (te same adresy). Wspólne klasy przycisku, bez własnego wyglądu (spojnosc.md). */
export function PrzelacznikJezyka({ jezyk, napisy }: { jezyk: Jezyk; napisy: Napisy["jezyk"] }) {
  const router = useRouter();
  const [trwa, start] = useTransition();
  const nowy = jezyk === "en" ? "pl" : "en";
  const przelacz = () => {
    const bezpieczne = window.location.protocol === "https:" ? "; Secure" : "";
    // biome-ignore lint/suspicious/noDocumentCookie: Cookie Store API nie ma w Safari (jak BanerPorady)
    document.cookie = `${CIASTECZKO_JEZYKA}=${nowy}; Path=/; Max-Age=${WAZNOSC_JEZYKA_S}; SameSite=Lax${bezpieczne}`;
    start(() => router.refresh());
  };
  return (
    <button
      type="button"
      className="przycisk przycisk--maly"
      onClick={przelacz}
      disabled={trwa}
      lang={nowy}
      aria-label={napisy.opis}
      title={napisy.opis}
      data-testid="przelacznik-jezyka"
    >
      {napisy.przelacz}
    </button>
  );
}
