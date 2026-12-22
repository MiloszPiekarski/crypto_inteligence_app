"use client";

import { useEffect } from "react";

/** Rejestruje service worker PWA (`public/sw.js`, E12-7) w wersji produkcyjnej. Bez widoku;
 * błąd rejestracji nie zmienia działania panelu (strony i tak idą z sieci). */
export function RejestracjaSW() {
  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => undefined);
  }, []);
  return null;
}
