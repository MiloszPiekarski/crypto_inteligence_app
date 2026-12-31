"use client";
import { useScena } from "@/components/kino/kontekst";

// granica błędu jest w segmencie głównym, więc zawsze w scenie (app/layout.tsx): napisy
// w języku interfejsu bierze z kontekstu sceny (E12, EN część 4)
export default function BladWidoku({ reset }: { error: Error; reset: () => void }) {
  const t = useScena().stany;
  return (
    <div className="stan stan--blad" role="alert" data-stan="blad">
      <span className="stan__ikona" aria-hidden="true">
        ⚠
      </span>
      <div className="stos-maly">
        <h1 className="stan__tytul">{t.widokTytul}</h1>
        <p>{t.widokOpis}</p>
        <div>
          <button type="button" className="przycisk przycisk--maly" onClick={reset}>
            {t.ponow}
          </button>
        </div>
      </div>
    </div>
  );
}
