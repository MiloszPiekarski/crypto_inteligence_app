"use client";
import { useRouter } from "next/navigation";
import { createContext, type ReactNode, useContext, useEffect } from "react";
import { type JezykFormatu, STREFA_DOMYSLNA } from "@/lib/format";
import { CIASTECZKO_STREFY, poprawnaStrefa } from "@/lib/strefa";

// strefa i język formatu w jednym kontekście (jeden dostawca, mniej JS na każdej stronie)
const Kontekst = createContext<[string, JezykFormatu]>([STREFA_DOMYSLNA, "pl"]);
// jedna próba zapisu na wczytanie strony: przy zablokowanych ciasteczkach odświeżenie nie
// zmieni strefy, więc bez tej blokady widok odświeżałby się w kółko
let zapisano = false;

/** Strefa czasu dla komponentów klienta (wykresy, wyniki testu): ta sama, którą serwer
 * odczytał z ciasteczka, więc tekst po hydratacji się nie zmienia. */
export function useStrefa(): string {
  return useContext(Kontekst)[0];
}

/** Język formatu liczb i dat dla komponentów klienta (E12, EN część 6): ten, który serwer
 * odczytał z ciasteczka `jezyk`, więc tekst po hydratacji się nie zmienia. */
export function useJezykFormatu(): JezykFormatu {
  return useContext(Kontekst)[1];
}

/** Podaje strefę żądania komponentom klienta i, gdy strefa przeglądarki jest inna niż
 * w ciasteczku (pierwsza wizyta, podróż, zmiana czasu systemu), zapisuje ją i odświeża
 * widok, żeby serwer pokazał czasy w strefie użytkownika. */
export function StrefaCzasu({
  strefa,
  jezyk = "pl",
  children,
}: {
  strefa: string;
  jezyk?: JezykFormatu;
  children: ReactNode;
}) {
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
  // nowa para tylko przy renderze układu (nawigacja, odświeżenie), więc bez `useMemo`
  return <Kontekst.Provider value={[strefa, jezyk]}>{children}</Kontekst.Provider>;
}
