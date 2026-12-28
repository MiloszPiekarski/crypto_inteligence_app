"use client";
import { type RefObject, useEffect, useState } from "react";

/** Margines, w jakim element „zbliża się” do widoku: wykres zdąży się narysować przed
 *  przewinięciem do niego. */
export const MARGINES_BLISKO = "400px 0px";

/**
 * `true` od chwili, gdy element pierwszy raz znajdzie się w widoku albo w odległości
 * `MARGINES_BLISKO` od niego (potem już zawsze `true`). Wykresy poniżej pierwszego ekranu
 * startują dopiero wtedy, a nie przy wczytaniu strony: na telefonie ich rysowanie było
 * głównym składnikiem TBT strony aktywa (Lighthouse, E12-10, docs/gates/G12.md). Element
 * w ukrytym panelu (`display: none`) nie przecina widoku, więc wykres czeka na pokazanie.
 */
export function useBlisko(ref: RefObject<Element | null>): boolean {
  const [blisko, ustaw] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (blisko || !el) return;
    if (!("IntersectionObserver" in window)) {
      ustaw(true);
      return;
    }
    const obserwator = new IntersectionObserver(
      (wpisy) => {
        if (wpisy.some((w) => w.isIntersecting)) {
          obserwator.disconnect();
          ustaw(true);
        }
      },
      { rootMargin: MARGINES_BLISKO },
    );
    obserwator.observe(el);
    return () => obserwator.disconnect();
  }, [ref, blisko]);
  return blisko;
}
