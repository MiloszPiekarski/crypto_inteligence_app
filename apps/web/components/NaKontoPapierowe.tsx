"use client";
import { wlaczNaKoncie } from "@/app/laboratorium/actions";
import { FormularzKonta, Pole } from "@/components/FormularzKonta";
import type { NapisyLaboratorium } from "@/lib/napisy";
import { nazwaStrategiiN } from "@/lib/nazwa-strategii";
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
  napisy,
}: {
  wynik: Backtest;
  napisy: Pick<NapisyLaboratorium, "papierowe" | "nazwyStrategii">;
  /** na jednej stronie są dwa takie formularze: z testu i z generatora */
  miejsce?: "test" | "generator";
}) {
  const zadanie = JSON.stringify(zadanieTestu(wynik));
  const t = napisy.papierowe;
  return (
    <FormularzKonta
      // nowy wynik = nowy formularz (bez komunikatu po poprzednim)
      key={zadanie}
      akcja={wlaczNaKoncie}
      etykieta={t.etykieta}
      przycisk={t.przycisk}
      testId={`konto-papierowe-${miejsce}`}
    >
      <p className="drugorzedny">{t.opis}</p>
      <Pole
        formularz={`konto-papierowe-${miejsce}`}
        nazwa="nazwa"
        etykieta={t.nazwa}
        autouzupelnianie="off"
        wartosc={`${wynik.asset.symbol}: ${nazwaStrategiiN(napisy.nazwyStrategii, wynik.strategy.type)}`}
        min={1}
        maks={80}
      />
      <input type="hidden" name="konfiguracja" value={zadanie} />
    </FormularzKonta>
  );
}
