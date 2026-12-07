import type { ReactNode } from "react";
import { Scena } from "@/components/kino/Scena";
import { Stopka } from "@/components/Stopka";
import "./kino.css";

// Kinowy frontend (wizja „Grań”, docs/frontend-kinowy/wizja.md): scena wspólna dla wszystkich
// zakładek pod /kino, więc płótno cząstek i nawigacja trwają przy przejściu między stronami.
// Dane z tych samych punktów API co dotychczasowy panel; strony zgłaszają scenie, czym są
// (MiejsceSceny).
export default function UkladKina({ children }: { children: ReactNode }) {
  return (
    // baner porady: ten z głównego układu (nad <main>), jeden na stronie
    <Scena stopka={<Stopka />}>{children}</Scena>
  );
}
