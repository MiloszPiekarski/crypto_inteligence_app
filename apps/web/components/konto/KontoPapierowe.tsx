"use client";
import { useActionState } from "react";
import { type StanKontaPapierowego, stanKontaPapierowego } from "@/app/konto/strategie-akcje";
import { KomunikatOstrzegawczy } from "@/components/KomunikatOstrzegawczy";
import { Tabela } from "@/components/kino/Tabela";
import { StanBledu } from "@/components/Stany";
import { powodWyjscia } from "@/lib/etykiety";
import { cenaZLiczby, czas, liczba, procent } from "@/lib/format";
import type { PaperAccount } from "@/lib/typy";

const NA_LISCIE = 10;
type Zlecenie = PaperAccount["orders"][number];

export function nazwaZlecenia(z: Zlecenie): string {
  const co = z.action === "buy" ? "Kupno" : "Sprzedaż";
  return z.opens ? `${co}: otwarcie pozycji` : `${co}: ${powodWyjscia(z.reason)}`;
}

/** Wynik konta jednym zdaniem; liczby z API, zwrot to iloraz dwóch liczb z API. */
export function podsumowanieKonta(k: PaperAccount): string {
  const zwrot = (x: number) => {
    const r = x / k.initial_capital - 1;
    return `${r > 0 ? "+" : ""}${procent(r, 1)}`;
  };
  return (
    `Z ${cenaZLiczby(k.initial_capital)} ${k.quote} jest ${cenaZLiczby(k.equity)} ${k.quote} ` +
    `(${zwrot(k.equity)}); przy podwojonych kosztach ${cenaZLiczby(k.equity_double_costs)} ` +
    `${k.quote} (${zwrot(k.equity_double_costs)}).`
  );
}

export function pozycjaKonta(k: PaperAccount): string {
  if (k.position === 0) return "Pozycja: brak, cały kapitał w gotówce.";
  const strona = k.position > 0 ? "na wzrost" : "na spadek";
  return `Pozycja: ${liczba(Math.abs(k.position), 6)} ${k.asset.symbol}, ${strona}.`;
}

/** Konto papierowe zapisanej strategii (Mózg AI BA7): stan liczy API na żądanie. */
export function KontoPapierowe({
  id,
  nazwa,
  od,
  strefa,
}: {
  id: string;
  nazwa: string;
  od: string;
  strefa: string;
}) {
  const [stan, wyslij, wTrakcie] = useActionState<StanKontaPapierowego, FormData>(
    stanKontaPapierowego,
    { rodzaj: "pusty" },
  );
  return (
    <div className="stos-maly" data-testid="stan-konta-papierowego">
      <p className="drugorzedny">
        Na koncie papierowym od {czas(od, strefa)}: wirtualne pieniądze, bez dowodu przewagi.
      </p>
      <form action={wyslij} aria-label={`Stan konta papierowego ${nazwa}`}>
        <input type="hidden" name="strategia" value={id} />
        <button type="submit" className="przycisk" disabled={wTrakcie}>
          {wTrakcie
            ? "Liczenie stanu konta…"
            : stan.rodzaj === "konto"
              ? "Odśwież stan konta"
              : "Pokaż stan konta"}
        </button>
      </form>
      {stan.rodzaj === "blad" ? (
        <StanBledu blad={stan.blad} sekcja="Konto papierowe" />
      ) : stan.rodzaj === "konto" ? (
        <WidokKonta konto={stan.konto} strefa={strefa} />
      ) : null}
    </div>
  );
}

export function WidokKonta({ konto: k, strefa }: { konto: PaperAccount; strefa: string }) {
  const ostatnie = k.orders.slice(-NA_LISCIE).reverse();
  return (
    <div className="stos-maly" data-stan="konto-papierowe">
      <p>{podsumowanieKonta(k)}</p>
      <p>{pozycjaKonta(k)}</p>
      <p className="drugorzedny">
        Stan na {czas(k.until, strefa)}. Zleceń od początku: {k.orders_total}.
        {k.ended ? " Konto zakończone: minął najdłuższy okres, jaki liczy test." : ""}
      </p>
      {k.notes.map((n) => (
        <KomunikatOstrzegawczy key={n} rodzaj="ostrzeżenie" tekst={n} />
      ))}
      {k.pending.map((z) => (
        <p key={`${z.ts}-${z.action}-${z.opens}`}>
          Teraz: {nazwaZlecenia(z)}. Cena pojawi się po zamknięciu godziny.
        </p>
      ))}
      {ostatnie.length > 0 ? (
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być osiągalny z klawiatury (WCAG 2.1.1)
        <section className="przewijanie" tabIndex={0} aria-label="Zlecenia konta, przewijane">
          <Tabela>
            <caption className="tylko-czytnik">Ostatnie zlecenia konta papierowego</caption>
            <thead>
              <tr>
                <th scope="col">Godzina</th>
                <th scope="col">Zlecenie</th>
                <th scope="col" className="do-prawej">
                  Cena z poślizgiem ({k.quote})
                </th>
              </tr>
            </thead>
            <tbody>
              {ostatnie.map((z) => (
                <tr key={`${z.ts}-${z.action}-${z.opens}`}>
                  <td>{czas(z.ts, strefa)}</td>
                  <td>{nazwaZlecenia(z)}</td>
                  <td className="do-prawej liczby">{z.fill === null ? "" : cenaZLiczby(z.fill)}</td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        </section>
      ) : null}
    </div>
  );
}
