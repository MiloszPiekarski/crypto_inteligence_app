"use client";
import { wlaczNaKoncie } from "@/app/laboratorium/actions";
import { FormularzKonta, Pole } from "@/components/FormularzKonta";
import { NAZWA_STRATEGII } from "@/lib/laboratorium";
import type { Backtest, BacktestRequest } from "@/lib/typy";

/** Zapytanie, które dało ten wynik (te same bloki strategii i koszty). */
export function zadanieTestu(w: Backtest): BacktestRequest {
  const { start, end, strategy, costs, initial_capital, exits, sizing, limits } = w;
  return {
    asset_id: w.asset.id,
    start,
    end,
    strategy,
    costs,
    initial_capital,
    exits,
    sizing,
    limits,
  };
}

/** Przycisk pod wynikiem testu (Laboratorium i generator): strategia z tego testu na konto
 * papierowe (Mózg AI BA7). Czy wejdzie, rozstrzyga API. */
export function NaKontoPapierowe({
  wynik,
  miejsce = "test",
}: {
  wynik: Backtest;
  /** na jednej stronie są dwa takie formularze: z testu i z generatora */
  miejsce?: "test" | "generator";
}) {
  const zadanie = JSON.stringify(zadanieTestu(wynik));
  return (
    <FormularzKonta
      // nowy wynik = nowy formularz (bez komunikatu po poprzednim)
      key={zadanie}
      akcja={wlaczNaKoncie}
      etykieta="Strategia na koncie papierowym"
      przycisk="Włącz na koncie papierowym"
      testId={`konto-papierowe-${miejsce}`}
    >
      <p className="drugorzedny">
        Konto papierowe prowadzi strategię dalej na nowych cenach, wirtualnymi pieniędzmi. Przyjmuje
        tylko strategię, która w tym teście zarobiła także przy podwojonych kosztach. Zysk w teście
        nie jest dowodem przewagi.
      </p>
      <Pole
        formularz={`konto-papierowe-${miejsce}`}
        nazwa="nazwa"
        etykieta="Nazwa konta papierowego"
        autouzupelnianie="off"
        wartosc={`${wynik.asset.symbol}: ${NAZWA_STRATEGII[wynik.strategy.type]}`}
        min={1}
        maks={80}
      />
      <input type="hidden" name="konfiguracja" value={zadanie} />
    </FormularzKonta>
  );
}
