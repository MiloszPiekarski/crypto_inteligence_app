"use client";
import { useRouter } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect } from "react";
import { STREFA_DOMYSLNA } from "@/lib/format";
import { CIASTECZKO_STREFY, poprawnaStrefa } from "@/lib/strefa";

const Kontekst = createContext<string>(STREFA_DOMYSLNA);
// jedna próba zapisu na wczytanie strony: przy zablokowanych ciasteczkach odświeżenie nie
// zmieni strefy, więc bez tej blokady widok odświeżałby się w kółko
let zapisano = false;

/** Strefa czasu dla komponentów klienta (wykresy, wyniki testu): ta sama, którą serwer
 * odczytał z ciasteczka, więc tekst po hydratacji się nie zmienia. */
export function useStrefa(): string {
  return useContext(Kontekst);
}

/** Podaje strefę żądania komponentom klienta i, gdy strefa przeglądarki jest inna niż
 * w ciasteczku (pierwsza wizyta, podróż, zmiana czasu systemu), zapisuje ją i odświeża
 * widok, żeby serwer pokazał czasy w strefie użytkownika. */
export function StrefaCzasu({ strefa, children }: { strefa: string; children: ReactNode }) {
  const router = useRouter();
  useEffect(() => {
    const przegladarki = poprawnaStrefa(Intl.DateTimeFormat().resolvedOptions().timeZone);
    if (przegladarki === strefa || zapisano) return;
    zapisano = true;
    // nazwa strefy IANA (sprawdzona `poprawnaStrefa`) ma tylko znaki dozwolone w ciasteczku
    const bezpieczne = window.location.protocol === "https:" ? "; Secure" : "";
    // biome-ignore lint/suspicious/noDocumentCookie: jedno ciasteczko bez danych osobowych; Cookie Store API nie działa w Safari
    document.cookie = `${CIASTECZKO_STREFY}=${przegladarki}; Path=/; Max-Age=31536000; SameSite=Lax${bezpieczne}`;
    router.refresh();
  }, [strefa, router]);
  return <Kontekst.Provider value={strefa}>{children}</Kontekst.Provider>;
}
