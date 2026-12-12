"use client";

import { useLayoutEffect } from "react";

/**
 * Szkielet ładowania zakładki od góry strony. Scena przechodzi z `router.push(…, { scroll:
 * false })`, więc Next nie przewija; szkielet (wstawiany już w odlocie) stałby na starej
 * pozycji przewinięcia, z banerem porady poza ekranem. `useLayoutEffect` przewija przed
 * pierwszym narysowaniem szkieletu (wcześniej robiła to klatka sceny, co dawało wyścig
 * z testem na wolniejszym runnerze). Adres z kotwicą `#…` zostaje bez zmian.
 */
export function NaGoreStrony() {
  useLayoutEffect(() => {
    if (window.scrollY !== 0 && !window.location.hash)
      window.scrollTo({ top: 0, behavior: "instant" });
  }, []);
  return null;
}
