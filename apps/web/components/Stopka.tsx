import { BRAND } from "@/lib/brand";

/** Stopka ze źródłami danych. Atrybucji CoinGecko nie ma, bo żaden widok nie pokazuje danych
 * CoinGecko (świece i wolumen pochodzą z OKX i Bybit); pilnuje tego test w `komponenty.test.tsx`. */
export const ZRODLA_DANYCH = ["OKX", "Bybit"] as const;

export function Stopka() {
  return (
    <footer className="stopka">
      <div className="ramka stopka__tresc drugorzedny">
        <p>
          Źródła danych rynkowych: {ZRODLA_DANYCH.join(" i ")} (publiczne API giełd). Czasy w UTC.
        </p>
        <p>
          Wykres ceny: Lightweight Charts™,{" "}
          <a href="https://www.tradingview.com/" rel="noreferrer">
            TradingView
          </a>
          .
        </p>
        <p>{BRAND.name}: praca inżynierska, Politechnika Krakowska. Kod na licencji AGPL-3.0.</p>
      </div>
    </footer>
  );
}
