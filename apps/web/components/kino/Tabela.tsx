"use client";
import { type ComponentPropsWithoutRef, useEffect, useRef } from "react";

// Na wąskim ekranie rozkładamy szerokie wiersze w pionie. Etykiety pochodzą
// z tych samych nagłówków co na komputerze, również po zmianie sortowania.
export function Tabela(props: ComponentPropsWithoutRef<"table">) {
  const ref = useRef<HTMLTableElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof matchMedia !== "function") return;
    const media = matchMedia("(max-width: 860px)");
    const uloz = () => {
      if (!media.matches || !el.tHead?.rows[0]) {
        delete el.dataset.pion;
        return;
      }
      const labels = Array.from(el.tHead.rows[0].cells, (th) => {
        // W podpisie wartości nie powielamy strzałek sortowania ani podpowiedzi.
        const copy = th.cloneNode(true) as HTMLTableCellElement;
        for (const child of copy.querySelectorAll('.podpowiedz, [aria-hidden="true"]'))
          child.remove();
        return copy.textContent?.trim() ?? "";
      });
      for (const body of el.tBodies) {
        for (const row of body.rows) {
          for (const cell of row.cells) {
            cell.dataset.kolumna = cell.colSpan === 1 ? (labels[cell.cellIndex] ?? "") : "";
          }
        }
      }
      el.dataset.pion = "";
    };
    const observer = new MutationObserver(uloz);
    observer.observe(el, { childList: true, subtree: true, characterData: true });
    media.addEventListener("change", uloz);
    uloz();
    return () => {
      observer.disconnect();
      media.removeEventListener("change", uloz);
    };
  }, []);
  // `data-pion` już w HTML z serwera: style układu pionowego działają tylko na wąskim ekranie
  // (app/atlas.css, @media max-width 860 px), a bez nich szeroka tabela poszerzała stronę na
  // telefonie do czasu hydratacji i przesuwała cały układ (CLS 0,29 Przeglądu rynku, E12-10).
  // Skrypt wyżej zdejmuje znacznik na szerokim ekranie i dopisuje etykiety kolumn.
  return <table ref={ref} data-pion="" {...props} />;
}
